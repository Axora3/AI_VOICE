"""Optional: Demucs htdemucs weights (MIT, about 84 MB) for taking the voice out of a video with music. Runs only after the user agreed.
Demucs names the file after the start of its own SHA-256; anything else is refused."""
import hashlib
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server.separate_worker import HOME, NAME  # noqa: E402

HOME.mkdir(parents=True, exist_ok=True)
dst, part = HOME / NAME, HOME / (NAME + ".part")
if not dst.exists():
    with urllib.request.urlopen(urllib.request.Request("https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/" + NAME, headers={"User-Agent": "python"}), timeout=60) as r, part.open("wb") as f:
        while b := r.read(1 << 20):
            f.write(b)
    if not hashlib.sha256(part.read_bytes()).hexdigest().startswith(NAME.split("-")[1].split(".")[0]):
        part.unlink()
        sys.exit("Файл гэмтсэн байсан тул устгалаа. Дахин татна уу.")
    part.replace(dst)
print("ok", dst.name)
