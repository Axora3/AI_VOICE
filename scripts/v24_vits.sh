#!/usr/bin/env bash
# Mongolian VITS (CPU): V2.3.1 against V2.4, and what each way of checking adds. The effects are kept apart: rhythm and text rules, then retries.
cd "$(dirname "$0")/.."; export PYTHONUTF8=1 CUDA_VISIBLE_DEVICES=-1; PY="$1"; OLD="$2"; W="$3"
BENCH_PORT=3941 BENCH_DATA="$W/data_vb" "$PY" scripts/v24_bench.py speak base_vits "$OLD" v24_heldout.tsv engine=vits_mn &
( export BENCH_PORT=3942 BENCH_DATA="$W/data_vn"
"$PY" scripts/v24_bench.py speak v24_vits . v24_heldout.tsv engine=vits_mn quality=off
"$PY" scripts/v24_bench.py speak v24_vits_critical . v24_heldout.tsv engine=vits_mn quality=critical retakes=2
"$PY" scripts/v24_bench.py speak v24_vits_smart . v24_heldout.tsv engine=vits_mn quality=smart retakes=2
"$PY" scripts/v24_bench.py speak v24_vits_max . v24_heldout.tsv engine=vits_mn quality=max retakes=3 ) &
wait; echo VITS COMPLETE
