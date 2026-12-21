#!/usr/bin/env python3
"""voice-archive 公共层：解码 / VAD / 声纹 / ASR / 幂等"""
import hashlib
import os
import numpy as np
import av
import sherpa_onnx

from config import MODEL_DIR
SR = 16000

# ---------- 解码 ----------
def decode16k(path, sr=SR):
    c = av.open(path)
    st = c.streams.audio[0]
    rs = av.AudioResampler(format="flt", layout="mono", rate=sr)
    out = []
    for fr in c.decode(st):
        for rf in rs.resample(fr):
            out.append(rf.to_ndarray().reshape(-1))
    for rf in rs.resample(None):
        out.append(rf.to_ndarray().reshape(-1))
    c.close()
    return np.concatenate(out).astype(np.float32) if out else np.zeros(0, np.float32)

# ---------- VAD ----------
def vad_segments(audio):
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = f"{MODEL_DIR}/silero_vad.onnx"
    cfg.silero_vad.min_silence_duration = 0.35
    cfg.silero_vad.min_speech_duration = 0.25
    cfg.sample_rate = SR
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=120)
    for i in range(0, len(audio), 1600):
        vad.accept_waveform(audio[i:i + 1600])
    vad.flush()
    segs = []
    while not vad.empty():
        s = vad.front
        segs.append((s.start / SR, np.array(s.samples, dtype=np.float32)))
        vad.pop()
    return segs

# ---------- 声纹 ----------
class SpeakerEncoder:
    def __init__(self, threads=2):
        cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=f"{MODEL_DIR}/campplus.onnx", num_threads=threads)
        self.ex = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)

    def emb(self, samples):
        st = self.ex.create_stream()
        st.accept_waveform(SR, samples)
        st.input_finished()
        if not self.ex.is_ready(st):
            return None
        v = np.asarray(self.ex.compute(st), dtype=np.float32)
        n = np.linalg.norm(v)
        return v / n if n > 1e-9 else None

# ---------- ASR ----------
class Asr:
    def __init__(self, threads=2):
        self.rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=f"{MODEL_DIR}/model_sv.onnx",
            tokens=f"{MODEL_DIR}/tokens.txt",
            num_threads=threads, language="zh", use_itn=True)

    def text(self, samples):
        s = self.rec.create_stream()
        s.accept_waveform(SR, samples)
        self.rec.decode_stream(s)
        import re
        return re.sub(r"<\|[^|]*\|>", "", s.result.text).strip()

# ---------- 工具 ----------
def energy_db(x):
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9))

def sha1(path, chunk=1 << 20):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()

def file_meta(path):
    st = os.stat(path)
    return {"path": path, "size": st.st_size, "sha1": sha1(path), "mtime": int(st.st_mtime)}

def parse_name(path):
    """通话 张三_261112_095805.m4a -> {kind,who,date,time}"""
    import re
    base = os.path.basename(path)
    m = re.match(r"^(通话|微信)\s*(.*?)_(\d{6})_(\d{6})\.m4a$", base)
    if not m:
        return {"kind": "unknown", "who": "", "date": "", "time": "", "file": base}
    kind, who, d, t = m.groups()
    return {
        "kind": "call" if kind == "通话" else "voip",
        "who": who.strip(),
        "date": f"20{d[:2]}-{d[2:4]}-{d[4:]}",
        "time": f"{t[:2]}:{t[2:4]}:{t[4:]}",
        "file": base,
    }
