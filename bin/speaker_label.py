#!/usr/bin/env python3
"""全量声纹标注：段 -> me / other / unknown（多锚点 + 三值）"""
import sys, os, json, glob, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import decode16k, vad_segments, SpeakerEncoder, energy_db, parse_name

from config import ROOT, OUT as OUT_DIR, CALL_DIR, VOIP_DIR
OUT = f"{OUT_DIR}/labels.jsonl"
DONE = f"{OUT_DIR}/label_done.tsv"
_anchor_path = f"{OUT_DIR}/anchor_multi.npy"
if not os.path.exists(_anchor_path):
    print("未找到声纹锚点。请先运行 calibrate.py 生成样本，再运行 build_anchor.py 生成 anchor_multi.npy")
    raise SystemExit(1)
M = np.load(_anchor_path)
HI, LO = 0.62, 0.45

def load_done():
    d = set()
    if os.path.exists(DONE):
        d = {l.split("\t")[0] for l in open(DONE, encoding="utf-8") if l.strip()}
    return d

def main():
    files = sorted(glob.glob(f"{CALL_DIR}/*.m4a")) + \
            sorted(glob.glob(f"{VOIP_DIR}/*.m4a"))
    done = load_done()
    todo = [f for f in files if f not in done]
    print(f"总 {len(files)}，待处理 {len(todo)}", flush=True)
    enc = SpeakerEncoder(2)
    t0 = time.time()
    for i, p in enumerate(todo, 1):
        m = parse_name(p)
        try:
            a = decode16k(p)
            vs = vad_segments(a)
            rows = []
            for st, s in vs:
                if len(s) / 16000 < 0.8:
                    continue
                v = enc.emb(s)
                if v is None:
                    continue
                sc = float(np.max(M @ v))
                lab = "me" if sc >= HI else ("other" if sc < LO else "unknown")
                rows.append({"start": round(float(st), 1), "dur": round(len(s) / 16000, 1),
                             "score": round(sc, 3), "label": lab, "db": round(energy_db(s))})
            rec = {"file": p, "meta": m, "dur": round(len(a) / 16000, 1), "segments": rows,
                   "me_sec": round(sum(r["dur"] for r in rows if r["label"] == "me"), 1),
                   "other_sec": round(sum(r["dur"] for r in rows if r["label"] == "other"), 1),
                   "unk_sec": round(sum(r["dur"] for r in rows if r["label"] == "unknown"), 1)}
            with open(OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            with open(DONE, "a", encoding="utf-8") as f:
                f.write(f"{p}\n")
            print(f"[{i}/{len(todo)}] {m['who'][:10]:12s} {rec['dur']:4.0f}s "
                  f"me={rec['me_sec']:5.0f}s other={rec['other_sec']:5.0f}s ?={rec['unk_sec']:4.0f}s", flush=True)
        except Exception as e:
            print(f"[{i}] FAIL {p}: {e}", flush=True)
    print(f"耗时 {time.time()-t0:.0f}s", flush=True)

if __name__ == "__main__":
    main()
