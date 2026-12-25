#!/usr/bin/env bash
# All of the V2.3.1 baseline, one step after another. Safe to start again: finished clips are kept, and a second copy refuses to start.
set -e; cd "$(dirname "$0")/.."; export PYTHONUTF8=1
PY="$1"; OLD="$2"; V=voices=vd_8ab2dcfd,vd_6c3a2264,vd_b90a97f7,vd_8fefa495; L=~/.cache/mvs-v24/baseline.lock
mkdir "$L" 2>/dev/null || { echo "already running ($L)"; exit 1; }; trap 'rmdir "$L"' EXIT
"$PY" scripts/v24_bench.py speak base_story "$OLD" v24_story.tsv $V seed=2400
"$PY" scripts/v24_bench.py speak base_dev "$OLD" v24_dev.tsv $V seed=2400
"$PY" scripts/v24_bench.py speak base "$OLD" v24_heldout.tsv per=1
echo BASELINE COMPLETE
