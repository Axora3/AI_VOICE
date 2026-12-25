"""Unit tests with the server's own Python (it has the audio libraries but no pytest). pytest is borrowed from the project's .venv; nothing is installed.
Without arguments every test file runs, in five processes at once: some files replace the audio library with a stand-in, which would silently
skip the files that need the real one. A skipped test is named, never hidden.
Usage: <server python> scripts/run_tests.py [pytest arguments]"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
common = Path(subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or ROOT / ".git").parent
for r in (ROOT, common):
    sp = r / ".venv" / "Lib" / "site-packages"
    if (sp / "pytest").exists():
        sys.path.append(str(sp))  # last: numpy and the rest stay those of the server
        break
sys.path.insert(0, str(ROOT))
if sys.argv[1:]:
    import pytest
    sys.exit(pytest.main(sys.argv[1:]))
alone = ["test_v23.py", "test_recorder.py", "test_v24.py", "test_v25_film.py"]
rest = [p.name for p in sorted((ROOT / "tests").glob("test_*.py")) if p.name not in alone]
ps = [subprocess.Popen([sys.executable, __file__, "-q", "-rs", f"--basetemp=cache/pytest_{i}", *[f"tests/{n}" for n in g]], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for i, g in enumerate((*([x] for x in alone), rest))]
bad = 0
for p in ps:
    out = p.communicate()[0].decode("utf-8", "replace").strip().splitlines()
    bad |= p.returncode
    print("\n".join(out if p.returncode else [x for x in out if "SKIPPED" in x or " passed" in x]), flush=True)
sys.exit(bad)
