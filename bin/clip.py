#!/usr/bin/env python3
"""按文本片段定位并导出音频片段。

用法: python bin/clip.py <录音文件> <片段文本> [输出名]
"""
import sys, os, json, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import decode16k
from config import OUT, audio_kind

OUT_CLIPS = f"{OUT}/clips"


def save_wav(path, x):
    x = np.clip(x, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def find(file, needle):
    base = os.path.basename(file)
    kind = audio_kind(file)
    tf = f"{OUT}/transcripts/{kind}_{base}.json"
    if not os.path.exists(tf):
        return None
    full = json.load(open(tf, encoding="utf-8"))
    for s in full.get("segments", []):
        if needle in s["text"]:
            return s
    return None


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        raise SystemExit(1)
    file, needle = sys.argv[1], sys.argv[2]
    name = sys.argv[3] if len(sys.argv) > 3 else "clip"
    os.makedirs(OUT_CLIPS, exist_ok=True)
    s = find(file, needle)
    if not s:
        print("未找到匹配片段")
        raise SystemExit(1)
    a = decode16k(file)
    st = max(0, int((s["start"] - 0.5) * 16000))
    en = min(len(a), int((s["end"] + 0.5) * 16000))
    clip = a[st:en]
    fn = f"{OUT_CLIPS}/{name}.wav"
    save_wav(fn, clip)
    print(f"{name}: {s['start']}-{s['end']}s -> {fn} ({len(clip) / 16000:.1f}s)")
    print(f"   文本: {s['text'][:60]}")


if __name__ == "__main__":
    main()
