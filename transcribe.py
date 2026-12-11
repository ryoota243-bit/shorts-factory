"""Word-timed transcript of a cut video, the input for deciding where diagrams go.

  pip install faster-whisper
  python transcribe.py 動画.mp4 transcript.json

Prints one line per sentence with its start/end seconds; the JSON also has every word's time.
(In a restricted network set HF_HUB_DISABLE_XET=1 so the model downloads over plain HTTPS.)
"""
import json
import subprocess
import sys

import numpy as np
from faster_whisper import WhisperModel


def main():
    video, out = sys.argv[1], sys.argv[2]
    # decode with ffmpeg ourselves: some PyAV versions do not match faster-whisper's decoder
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", video, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    model = WhisperModel("large-v3", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(audio, language="ja", word_timestamps=True, vad_filter=True)
    res = []
    for s in segs:
        res.append({"start": s.start, "end": s.end, "text": s.text,
                    "words": [{"s": w.start, "e": w.end, "w": w.word} for w in s.words]})
        print(f"{s.start:7.2f}-{s.end:7.2f} {s.text}", flush=True)
    json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
