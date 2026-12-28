"""Erzeugt src/ki_ablage/search.onnx und search.json aus multilingual-e5-small (MIT-Lizenz, Microsoft).

Aufruf: python tools/suchmodell.py <leerer Arbeitsordner>. Braucht onnx, numpy, onnxruntime und pyarrow, nur zum Erzeugen,
nicht auf der NAS. Vier Fuenftel des Modells sind Wortstuecke fuer rund 100 Sprachen. Behalten werden die haeufigsten in
lateinischer Schrift und alle, die in einem deutschen Textkorpus vorkommen (GermanDPR, deepset, CC BY 4.0). Ohne den
Korpus fehlen Teile deutscher Woerter, und die Suche findet messbar schlechter.
"""
import hashlib
import json
import os
import sys
import unicodedata
import urllib.request

import onnx
import pyarrow.parquet
from onnx import numpy_helper

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
sys.path.insert(0, HERE)
from ki_ablage.search import Pieces

MODEL = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/"
CORPUS = "https://huggingface.co/datasets/mteb/GermanDPR/resolve/64a4860e55ba6d8fcb923d5306d08e08b1c72794/corpus/"
FILES = {MODEL + "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
         MODEL + "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
         CORPUS + "test-00000-of-00001.parquet": "dbc98a814b7f597b331a1452342947f8c0f8c039172aa1d40ecfe6144862b7d9"}
KEEP, TABLE = 40000, "embeddings.word_embeddings.weight_quantized"


def latin(piece):
    return all(c == "▁" or ord(c) < 0x180 or unicodedata.category(c)[0] in "PSN" and ord(c) < 0x2200 for c in piece)


def main(work):
    for name, want in FILES.items():
        path = os.path.join(work, os.path.basename(name))
        if not os.path.exists(path):
            urllib.request.urlretrieve(name, path)
        with open(path, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != want:
                sys.exit("Falsche Prüfsumme: " + path)
    with open(os.path.join(work, "tokenizer.json"), encoding="utf-8") as f:
        vocab = json.load(f)["model"]["vocab"]  # nach Haeufigkeit sortiert, 0 bis 3 sind Steuerzeichen
    fit = [i for i, (piece, _) in enumerate(vocab) if i > 3 and piece != "<mask>" and latin(piece)]
    cut, seen = Pieces(vocab), set()
    for row in pyarrow.parquet.read_table(os.path.join(work, "test-00000-of-00001.parquet")).to_pylist():
        seen.update(cut(row["text"]))
    keep = [0, 1, 2, 3] + sorted(set(fit[:KEEP]) | seen & set(fit) | {i for i in fit if len(vocab[i][0]) == 1})
    model = onnx.load(os.path.join(work, "model_quantized.onnx"))
    table = next(t for t in model.graph.initializer if t.name == TABLE)
    table.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(table)[keep], TABLE))
    onnx.save(model, os.path.join(HERE, "ki_ablage", "search.onnx"))
    with open(os.path.join(HERE, "ki_ablage", "search.json"), "w", encoding="utf-8") as f:
        json.dump([[vocab[i][0], round(vocab[i][1], 4)] for i in keep], f, ensure_ascii=False, separators=(",", ":"))
    print("%d Wortstücke behalten" % len(keep))


main(sys.argv[1])
