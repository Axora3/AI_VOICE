#!/usr/bin/env bash
# The GPU work of V2.4, strictly one after another and safe to start again: every step keeps what it finished. Usage: v24_rest.sh <python> <V2.3.1 folder>
cd "$(dirname "$0")/.."; export PYTHONUTF8=1; PY="$1"; OLD="$2"; W="$(cygpath -m ~/.cache/mvs-v24)"; L=~/.cache/mvs-v24/rest.lock; N="$W/data_v24"
mkdir "$L" 2>/dev/null || { echo "already running ($L)"; exit 1; }; trap 'rmdir "$L"' EXIT
step() { echo "== $(date +%H:%M:%S) $*"; "$@" 2>&1 | grep -v "Warn\|warn(\|clean_up\|Loading weights\|MISSING"; }
[ -f "$W/perf/omni_old.json" ] || step "$PY" scripts/v24_perf.py omni_old "$OLD" "$W/data" 3931 omnivoice vd_8fefa495
[ -f "$W/perf/omni_new.json" ] || step "$PY" scripts/v24_perf.py omni_new . "$N" 3932 omnivoice vd_8fefa495
[ -f "$W/perf/vits_old.json" ] || step "$PY" scripts/v24_perf.py vits_old "$OLD" "$W/data_vb" 3941 vits_mn mv_0105
[ -f "$W/perf/vits_new.json" ] || step "$PY" scripts/v24_perf.py vits_new . "$W/data_vn" 3942 vits_mn mv_0105
export BENCH_PORT=3932 BENCH_DATA="$N"
step "$PY" scripts/v24_bench.py speak v24_last . v24_heldout.tsv per=1 quality=off
step "$PY" scripts/v24_bench.py speak v24_story2 . v24_story.tsv voices=vd_8ab2dcfd,vd_6c3a2264,vd_b90a97f7,vd_8fefa495 seed=2400
step "$PY" scripts/v24_bench.py judge v24_last v24_story2
[ -f "$W/long/omni_new.json" ] || step "$PY" scripts/v24_long.py . "$N" 3932 vd_8fefa495 omni_new
[ -f "$W/long/omni_old.json" ] || step "$PY" scripts/v24_long.py "$OLD" "$W/data" 3931 vd_8fefa495 omni_old
step "$PY" scripts/v24_cards.py speak "$N" 3932
step "$PY" scripts/v24_cards.py judge
echo REST COMPLETE
