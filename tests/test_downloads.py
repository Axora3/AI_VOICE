import hashlib
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from server.downloads import Downloads, fetch

DATA = bytes(range(256)) * 12000  # 3 MB
SHA = hashlib.sha256(DATA).hexdigest()


@pytest.fixture
def web():
    """A file server that supports ranges and can drop the connection once."""
    class H(BaseHTTPRequestHandler):
        drop, ranges = [], []

        def do_GET(self):
            a = int((self.headers.get("Range") or "bytes=0-").split("=")[1].split("-")[0])
            H.ranges.append(a)
            body = DATA[a:]
            self.send_response(206 if a else 200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if H.drop:
                H.drop.pop()
                self.wfile.write(body[: 1 << 20])
                self.wfile.flush()
                threading.Event().wait(0.5)  # let what was sent arrive: closing at once throws it away on Windows
                self.connection.close()
                return
            self.wfile.write(body)

        def log_message(self, *a): pass
    H.drop, H.ranges = [], []
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/f", H
    s.shutdown()


def test_lost_connection_continues_where_it_stopped(web, tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    url, h = web
    h.drop.append(1)
    fetch(url, tmp_path / "f", len(DATA), SHA)
    assert (tmp_path / "f").read_bytes() == DATA
    # it went on from the .part file. This small server also closes at once after its last answer, so there may be one more connection
    assert len(h.ranges) >= 2 and h.ranges[1] > 0 and h.ranges == sorted(h.ranges)


def test_pause_keeps_the_part_and_resume_finishes(web, tmp_path):
    url, h = web
    cat = {"x": {"name": "x", "use": "", "license": "", "gb": 0.001, "dir": "m", "need": "f", "files": [(url, len(DATA), SHA, tmp_path / "m" / "f")]}}
    d = Downloads(tmp_path, cat)
    d.tasks["x"] = {"state": "running", "stop": True}
    d.run("x")
    assert d.tasks["x"]["state"] == "paused" and d.list()[0]["partial"] and not d.installed("x")
    d.tasks["x"] = {"state": "running"}
    d.run("x")
    assert d.installed("x") and h.ranges[-1] > 0
    d.delete("x")
    assert not (tmp_path / "m").exists() and tmp_path.exists()


def test_wrong_checksum_is_never_installed(web, tmp_path):
    with pytest.raises(RuntimeError):
        fetch(web[0], tmp_path / "f", len(DATA), "0" * 64)
    assert not (tmp_path / "f").exists() and not (tmp_path / "f.part").exists()
