"""Apre Open Stagnone sul proprio computer. Non serve installare altro che Python."""

import functools, http.server, sys, threading, webbrowser
from pathlib import Path

radice = str(Path(__file__).resolve().parents[1])
servi = functools.partial(http.server.SimpleHTTPRequestHandler, directory=radice)
s = None
for porta in range(8080, 8110):
    try:
        s = http.server.ThreadingHTTPServer(("127.0.0.1", porta), servi)
        break
    except OSError:
        continue
if s is None:
    sys.exit("Nessuna porta libera fra 8080 e 8109.")
url = f"http://127.0.0.1:{porta}/"
print("Open Stagnone si apre su", url)
print("Per chiuderlo, chiudi questa finestra.")
threading.Timer(0.4, webbrowser.open, [url]).start()
try:
    s.serve_forever()
except KeyboardInterrupt:
    pass
