#!/usr/bin/env bash
# Waits for the baseline, then tries one lever of OmniVoice after another on the development text only.
cd "$(dirname "$0")/.."; export PYTHONUTF8=1; while [ -d ~/.cache/mvs-v24/baseline.lock ]; do sleep 5; done
"$1" scripts/v24_tune.py 'p0={}' 'class03={"class_temperature":0.3}' 'class08={"class_temperature":0.8}' 'guide3={"guidance_scale":3.0}' 'pos2={"position_temperature":2.0}' 'whisper={"instruct":"whisper"}' 2>&1 | grep -v "Warn\|clean_up\|Loading"
echo TUNE COMPLETE
