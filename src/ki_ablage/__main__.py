import os
import signal
import sys

from .hub import Hub
from .web import App, serve


def main():
    var = sys.argv[1]
    os.umask(0o077)
    srv = serve(App(Hub(var)), os.path.join(var, "app.sock"))
    signal.signal(signal.SIGTERM, lambda *a: os._exit(0))  # jeder Schritt ist gespeichert, SQLite haelt das aus
    print("Gestartet", flush=True)
    srv.serve_forever()


main()
