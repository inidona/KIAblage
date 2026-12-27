"""Nimmt Bibliotheken den Merker "ausfuehrbarer Stack". Aufruf: noexecstack.py <Ordner>

onnxruntime 1.16 traegt ihn versehentlich und braucht ihn nicht. Neuere Systeme (glibc ab 2.41) laden solche
Bibliotheken nicht mehr. Geaendert wird nur dieses eine Bit im Programmkopf (PT_GNU_STACK, PF_X)."""
import os
import struct
import sys

for folder, _, names in os.walk(sys.argv[1]):
    for name in names:
        path = os.path.join(folder, name)
        if ".so" not in name or os.path.islink(path):
            continue
        with open(path, "r+b") as f:
            head = f.read(64)
            if head[:6] != b"\x7fELF\x02\x01":  # nur 64 Bit, Little Endian
                continue
            start, = struct.unpack_from("<Q", head, 32)
            size, count = struct.unpack_from("<HH", head, 54)
            for at in range(start, start + size * count, size):
                f.seek(at)
                kind, flags = struct.unpack("<II", f.read(8))
                if kind == 0x6474E551 and flags & 1:
                    f.seek(at + 4)
                    f.write(struct.pack("<I", flags & ~1))
                    print("Ausführbarer Stack abgeschaltet:", name)
