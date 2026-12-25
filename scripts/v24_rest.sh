#!/usr/bin/env bash
# The GPU work of V2.4, strictly one after another and safe to start again: every step keeps what it finished. Usage: v24_rest.sh <python> <V2.3.1 folder>
cd "$(dirname "$0")/.."; export PYTHONUTF8=1; PY="$1"; OLD="$2"; W="$(cygpath -m ~/.cache/mvs-v24)"; L=~/.cache/mvs-v24/rest.lock; N="$W/data_v24"
mkdir "$L" 2>/dev/null || { echo "already running ($L)"; exit 1; }; trap 'rmdir "$L"' EXIT
step() { while :; do echo "== $(date +%H:%M:%S) $*"; "$@" 2>&1 | grep -v "Warn\|warn(\|clean_up\|Loading weights\|MISSING"; [ "${PIPESTATUS[0]}" = 75 ] || break; sleep 20; done; }  # 75: the user needed the card; wait_gpu waits until the studio rests
export BENCH_PORT=3932 BENCH_DATA="$N"
long() { [ -f "$W/long/$4_made.json" ] || step "$PY" scripts/v24_long.py "$1" "$2" "$3" vd_8fefa495 "$4"; [ -f "$W/long/$4.json" ] || step "$PY" scripts/v24_long.py measure "$4"; }
long . "$N" 3932 omni_new
long "$OLD" "$W/data" 3931 omni_old
step "$PY" scripts/v24_cards.py speak "$N" 3932
step "$PY" scripts/v24_cards.py judge
step "$PY" scripts/v24_cards.py write "$N"
step "$PY" scripts/v24_demo.py speak 3932
echo REST COMPLETE
