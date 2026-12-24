"""Emotional reference clips from Expresso (Meta, CC BY-NC 4.0): 4 voice actors recorded for expressive speech synthesis. Personal use only.
They let a tag such as [гунигтай] switch to a reference spoken in that emotion. Usage (server python): fetch_emotion_refs.py"""
import json
import os
import re
import sys
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="0", HF_HUB_DISABLE_TELEMETRY="1")
sys.path.insert(0, str(Path(__file__).parent))
from voice_bank import OUT, REPO, REV  # noqa: E402

from huggingface_hub import HfApi, snapshot_download  # noqa: E402

files = [f for f in HfApi().list_repo_files(REPO, revision=REV) if re.fullmatch(r"expresso/.*\.wav", f) and not f.endswith("_enhanced.wav")]
snapshot_download(REPO, revision=REV, allow_patterns=files, local_dir=OUT / "src")
(OUT / "expresso_files.json").write_text(json.dumps(files, indent=1), encoding="utf-8")
print(len(files))
print("\n".join(files))
