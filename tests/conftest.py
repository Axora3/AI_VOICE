"""pytest.ini keeps temporary files in cache/, which a fresh clone does not have yet."""
from pathlib import Path

(Path(__file__).resolve().parents[1] / "cache").mkdir(exist_ok=True)
