"""Look inside a remote PyTorch checkpoint without downloading or unpickling it (HTTP range reads of a few hundred KB).
Lists every class or function the pickle would import, and how many bytes the inference weights take.
Usage: inspect_remote_pth.py <repo> <revision> <file>"""
import io
import json
import pickletools
import re
import sys
import urllib.request
import zipfile

SAFE = {"torch._utils _rebuild_tensor_v2", "torch._utils _rebuild_parameter", "collections OrderedDict", "torch FloatStorage", "torch LongStorage", "torch HalfStorage",
        "torch IntStorage", "torch BoolStorage", "torch DoubleStorage", "torch Size", "collections defaultdict", "builtins dict", "torch device"}


class Remote(io.RawIOBase):
    def __init__(self, url):
        self.url, self.pos, self.read_bytes = url, 0, 0
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-0"}), timeout=30) as r:
            self.size = int(r.headers["Content-Range"].split("/")[1])

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos

    def seek(self, o, w=0):
        self.pos = o if w == 0 else self.pos + o if w == 1 else self.size + o
        return self.pos

    def readinto(self, b):
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        with urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{self.pos + n - 1}"}), timeout=60) as r:
            d = r.read()
        b[: len(d)] = d
        self.pos += len(d)
        self.read_bytes += len(d)
        return len(d)


def open_remote(repo, rev, file):
    r = Remote(file if file.startswith("https://") else f"https://huggingface.co/{repo}/resolve/{rev}/{file}")
    return r, zipfile.ZipFile(io.BufferedReader(r, 1 << 16))


def imports(pkl: bytes) -> set[str]:
    out, strings = set(), []
    for op, arg, _ in pickletools.genops(pkl):
        if op.name == "GLOBAL":
            out.add(arg)
        elif op.name == "STACK_GLOBAL":
            out.add(" ".join(strings[-2:]))
        if isinstance(arg, str):
            strings.append(arg)
    return out


def main():
    r, z = open_remote(*sys.argv[1:4])
    name = next(n for n in z.namelist() if n.endswith("data.pkl"))
    pkl, sizes = z.read(name), {i.filename.rsplit("/", 1)[1]: i.file_size for i in z.infolist() if "/data/" in i.filename}
    # walk opcodes: remember the last text key and each storage id, grouped by the top-level section they appear in
    sec, keys, stores, last, prev = "", {}, {}, "", ""
    for op, arg, _ in pickletools.genops(pkl):
        if isinstance(arg, str):
            if arg in ("model", "optimizer", "optimizer_0", "scaler", "config", "step", "epoch", "date", "model_loss", "disc"):
                sec = arg
            if re.fullmatch(r"[a-z_0-9]+(\.[A-Za-z_0-9]+)+", arg):
                last = arg
            if arg in sizes and prev in ("cpu", "FloatStorage", "storage") or (arg in sizes and arg.isdigit()):
                stores.setdefault((sec, last.split(".")[0] if sec == "model" else ""), set()).add(arg)
            prev = arg
    keys = {f"{s}/{m}" if m else s: round(sum(sizes[i] for i in v) / 1e6, 1) for (s, m), v in stores.items()}
    imp = imports(pkl)
    print(json.dumps({"file_mb": round(r.size / 1e6), "read_kb": r.read_bytes // 1024, "imports": sorted(imp), "unexpected_imports": sorted(imp - SAFE),
                      "mb_by_section": keys}, indent=1))


if __name__ == "__main__":
    main()
