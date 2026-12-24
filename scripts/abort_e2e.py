"""A browser that drops connections abruptly must not stop the server from accepting new ones
(Python 3.11 Proactor loop on Windows: WinError 64 in accept() silently ended the listener).
Usage: abort_e2e.py <isolated server url>"""
import socket
import struct
import sys
import threading
import time
import urllib.request

url = sys.argv[1].rstrip("/")
assert not url.endswith(":3910"), "use an isolated server"
port = int(url.rsplit(":", 1)[1])


def alive() -> bool:
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=5) as r:
            return r.status == 200
    except OSError:
        return False


def hammer(n: int) -> None:
    for _ in range(n):
        s = socket.socket()
        s.settimeout(1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))  # close() sends RST
        try:
            s.connect(("127.0.0.1", port))
        except OSError:
            s.close()
            return  # not accepting any more; alive() reports it
        s.close()


assert alive(), "server is not running"
t0, total = time.time(), 0
while time.time() - t0 < 20:
    ts = [threading.Thread(target=hammer, args=(150,)) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    total += 1200
    if not alive():
        print(f"FAIL server stopped answering after about {total} aborted connections")
        sys.exit(1)
print(f"PASS server still answers after {total} aborted connections")
print("all passed")
