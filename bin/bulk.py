#!/usr/bin/env python3
"""批量转写：录音 -> 带时间戳的分段文本（幂等、可断点续跑）"""
import sys, os, json, glob, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import decode16k, vad_segments, Asr, parse_name, file_meta

from config import ROOT, OUT, CALL_DIR, VOIP_DIR
OUT = f"{OUT}/transcripts"
IDX = f"{ROOT}/out/index.jsonl"
DONE = f"{ROOT}/out/done.tsv"

def load_done():
    d = {}
    if os.path.exists(DONE):
        for line in open(DONE, encoding="utf-8"):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2:
                d[p[0]] = p[1]
    return d

def merge_to_blocks(segs, max_len=25.0, gap=0.6):
    """合并相邻语音段为 <=max_len 的块，保留起始时间"""
    blocks = []
    cur_s, cur = None, []
    cur_len = 0.0
    for st, s in segs:
        d = len(s) / 16000
        if cur and (cur_len + d > max_len or st - (cur_s + cur_len) > gap * 3):
            blocks.append((cur_s, np.concatenate(cur)))
            cur_s, cur, cur_len = st, [], 0.0
        if not cur:
            cur_s = st
        cur.append(s); cur_len += d
    if cur:
        blocks.append((cur_s, np.concatenate(cur)))
    return blocks

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--threads", type=int, default=2)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    files = sorted(glob.glob(f"{CALL_DIR}/*.m4a")) + \
            sorted(glob.glob(f"{VOIP_DIR}/*.m4a"))
    done = load_done()
    todo = [f for f in files if f not in done]
    if a.limit:
        todo = todo[:a.limit]
    print(f"总 {len(files)}，已完成 {len(done)}，本轮 {len(todo)}", flush=True)

    t_init = time.time()
    asr = Asr(a.threads)
    print(f"模型加载 {time.time()-t_init:.1f}s", flush=True)
    t0 = time.time()
    for i, p in enumerate(todo, 1):
        m = parse_name(p)
        ti = time.time()
        try:
            audio = decode16k(p)
            segs = vad_segments(audio)
            blocks = merge_to_blocks(segs)
            out_segs = []
            for st, b in blocks:
                txt = asr.text(b)
                if txt:
                    out_segs.append({"start": round(float(st), 1),
                                     "end": round(float(st + len(b) / 16000), 1),
                                     "text": txt})
            rec = {"file": p, "meta": m, "dur": round(len(audio) / 16000, 1),
                   "segments": out_segs,
                   "text": "".join(s["text"] for s in out_segs)}
            fm = file_meta(p)
            rec.update({"sha1": fm["sha1"], "size": fm["size"]})
            with open(f"{OUT}/{m['kind']}_{os.path.basename(p)}.json", "w", encoding="utf-8") as f:
                json.dump(rec, f, ensure_ascii=False, indent=1)
            with open(IDX, "a", encoding="utf-8") as f:
                f.write(json.dumps({k: rec[k] for k in ("file", "meta", "dur", "text", "sha1", "size")},
                                   ensure_ascii=False) + "\n")
            with open(DONE, "a", encoding="utf-8") as f:
                f.write(f"{p}\t{fm['sha1']}\t{fm['size']}\n")
            print(f"[{i}/{len(todo)}] {m['kind']:4s} {m['who'][:10]:12s} {rec['dur']:5.0f}s "
                  f"块={len(out_segs):2d} 字={len(rec['text']):4d} {time.time()-ti:4.1f}s", flush=True)
        except Exception as e:
            print(f"[{i}/{len(todo)}] FAIL {p}: {e}", flush=True)
    print(f"本轮总耗时 {time.time()-t0:.1f}s", flush=True)

if __name__ == "__main__":
    main()
