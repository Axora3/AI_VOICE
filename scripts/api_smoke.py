"""API smoke test against the running server (no GPU work): import, dictionary,
prepare, projects, tags, security guards. Prints PASS/FAIL per check."""
import io
import json
import sys
import urllib.error
import urllib.request
import uuid
import zipfile

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 and sys.argv[1].startswith("http") else "http://127.0.0.1:3914"  # an isolated server, never the user's 3910
results = []


def req(method, path, body=None, headers=None, raw=None, timeout=30):
    h = {"Content-Type": "application/json"} if body is not None else {}
    h.update(headers or {})
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            b = resp.read()
            return resp.status, (json.loads(b) if "json" in resp.headers.get("content-type", "") else b)
    except urllib.error.HTTPError as e:
        b = e.read()
        try:
            return e.code, json.loads(b)
        except Exception:
            return e.code, b


def upload(path, name, content):
    bnd = uuid.uuid4().hex
    body = (f"--{bnd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
            f"Content-Type: application/octet-stream\r\n\r\n").encode() + content + f"\r\n--{bnd}--\r\n".encode()
    return req("POST", path, raw=body, headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


# imports
s, r = upload("/api/import/text", "a.txt", "Сайн байна уу? 2026 онд 15,000₮.".encode("utf-8"))
check("import TXT", s == 200 and "15,000₮" in r["text"], r)
srt = "1\n00:00:01,000 --> 00:00:02,000\nЭхний мөр\n\n2\n00:00:02,500 --> 00:00:04,000\nХоёр дахь мөр\n"
s, r = upload("/api/import/text", "a.srt", srt.encode("utf-8"))
check("import SRT strips timing", s == 200 and r["text"] == "Эхний мөр\nХоёр дахь мөр", r)
x = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
     '<w:body><w:p><w:r><w:t>Нэгдүгээр догол мөр.</w:t></w:r></w:p><w:p><w:r><w:t>Хоёрдугаар </w:t></w:r>'
     '<w:r><w:t>догол мөр.</w:t></w:r></w:p></w:body></w:document>')
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("word/document.xml", x)
s, r = upload("/api/import/text", "a.docx", buf.getvalue())
check("import DOCX paragraphs", s == 200 and r["text"] == "Нэгдүгээр догол мөр.\n\nХоёрдугаар догол мөр.", r)
s, r = upload("/api/import/text", "bad.exe", b"MZ")
check("import rejects .exe", s == 400)
s, r = upload("/api/import/text", "broken.docx", b"not a zip")
check("import rejects broken DOCX", s == 400)

# dictionary + prepare
s, _ = req("POST", "/api/dictionary", {"word": "Sung Jin-Woo", "say": "Сон Жин Ү"})
check("dictionary add", s == 200)
s, r = req("POST", "/api/text/prepare", {"text": "Sung Jin-Woo 3-р анги, 50%. [ууртай] Яв!"})
check("prepare applies dictionary+normalize", s == 200 and r["normalized"].startswith("Сон Жин Ү гуравдугаар анги, тавин хувь."), r.get("normalized"))
check("prepare warns unsupported tag", any("ууртай" in w for w in r["warnings"]))
s, r = req("GET", "/api/dictionary/export?fmt=csv")
check("dictionary CSV export", s == 200 and "Sung Jin-Woo" in r.decode("utf-8"))
s, r = req("DELETE", "/api/dictionary/Sung%20Jin-Woo")
check("dictionary delete", s == 200 and r["ok"])
s, r = req("POST", "/api/dictionary", {"word": "", "say": "x"})
check("dictionary rejects empty", s in (400, 422))

# projects
s, p = req("POST", "/api/projects", {"name": "Smoke тест төсөл"})
check("project create", s == 200 and p["id"])
s, _ = req("PATCH", f"/api/projects/{p['id']}", {"name": "Smoke 2", "archived": True})
s2, lst = req("GET", "/api/projects?include_archived=true")
check("project rename+archive", s == 200 and any(x["id"] == p["id"] and x["archived"] == 1 and x["name"] == "Smoke 2" for x in lst))
s, r = req("POST", f"/api/dictionary?project_id={p['id']}", {"word": "Solo Leveling", "say": "Соло Левелинг"})
s, r = req("POST", "/api/text/prepare", {"text": "Solo Leveling", "project_id": p["id"]})
check("project dictionary applied", r["normalized"] == "Соло Левелинг", r.get("normalized"))
s, r = req("POST", "/api/text/prepare", {"text": "Solo Leveling"})
check("project dictionary isolated from global", "Соло" not in r["normalized"])
s, r = req("DELETE", f"/api/projects/{p['id']}")
check("project delete keeps audio by default", s == 200 and r["audio_deleted"] is False)

# tags / engines / guards
s, t = req("GET", "/api/tags")
check("tag catalog >=120", s == 200 and len(t["tags"]) >= 120)
s, r = req("GET", "/api/dictionary?project_id=../../etc")
check("project id traversal rejected", s == 400)
s, r = req("POST", "/api/generate", {"text": "x", "voice_id": "nope"}, headers={"Origin": "https://evil.example"})
check("foreign origin blocked", s == 403)
s, r = req("GET", "/api/health", headers={"Host": "evil.example"})
check("foreign host blocked", s == 403)
s, r = req("GET", "/api/history/../../studio.db/audio")
check("history path traversal", s in (404, 400))
s, r = req("POST", "/api/voices/clone?consent=", raw=b"", headers={"Content-Type": "multipart/form-data; boundary=x"})
check("clone requires consent", s in (400, 422))

ok = sum(1 for _, c in results if c)
print(f"\n{ok}/{len(results)} passed")
if __name__ == "__main__":
    sys.exit(0 if ok == len(results) else 1)
