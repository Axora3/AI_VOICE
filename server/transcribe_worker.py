"""CPU worker: faster-whisper transcription with segment times. argv: model_dir audio [language]. Last stdout line = JSON."""
import json
import os
import sys

from faster_whisper import WhisperModel

m = WhisperModel(sys.argv[1], device="cpu", compute_type="int8", cpu_threads=max(1, (os.cpu_count() or 8) // 2))
segs, info = m.transcribe(sys.argv[2], language=(sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None), vad_filter=True, beam_size=5)
print(json.dumps({"language": info.language, "segments": [
    {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segs]}, ensure_ascii=False))
