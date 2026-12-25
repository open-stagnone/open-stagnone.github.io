"""Apre Open Stagnone sul proprio computer. Non serve installare altro che Python."""

import functools
import http.server
import sys
import threading
import webbrowser
from pathlib import Path

RADICE = str(Path(__file__).resolve().parents[1])


class Servitore(http.server.SimpleHTTPRequestHandler):
    # Su qualche Windows i tipi dei file sono registrati male e il browser rifiuta i moduli JavaScript.
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".css": "text/css",
        ".svg": "image/svg+xml",
        ".webp": "image/webp",
        ".json": "application/json",
        ".geojson": "application/geo+json",
        ".webmanifest": "application/manifest+json",
    }

    def log_message(self, *_):
        pass


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128  # la pagina chiede decine di file insieme
    daemon_threads = True


def main():
    for porta in range(8080, 8110):
        try:
            servizio = functools.partial(Servitore, directory=RADICE)
            server = Server(("127.0.0.1", porta), servizio)
            break
        except OSError:
            continue
    else:
        sys.exit("Nessuna porta libera fra 8080 e 8109.")
    indirizzo = f"http://127.0.0.1:{porta}/"
    print("Open Stagnone si apre su", indirizzo)
    print("Per chiuderlo, chiudi questa finestra.")
    threading.Timer(0.4, webbrowser.open, [indirizzo]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
