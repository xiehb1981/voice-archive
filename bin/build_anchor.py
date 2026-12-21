#!/usr/bin/env python3
"""根据人工确认的声纹标定结果构建锚点。

输入（由 calibrate.py 生成）:
  out/calib_segments.jsonl  — 每段 {file,start,dur,cluster,sim,label}
  out/calib_emb.npy         — 与上面逐行对应的 192 维声纹向量
输出:
  out/voiceprint.npy        — 「我」的整体平均锚点
  out/anchor_multi.npy      — 按录音分组的多个「我」锚点（speaker_label 取最大相似度）
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from config import OUT

SEG_FILE = f"{OUT}/calib_segments.jsonl"
EMB_FILE = f"{OUT}/calib_emb.npy"
MAX_ANCHORS = 7


def norm(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v


def main():
    if not (os.path.exists(SEG_FILE) and os.path.exists(EMB_FILE)):
        print("缺少 calib_segments.jsonl 或 calib_emb.npy，请先运行 calibrate.py")
        raise SystemExit(1)
    rows = [json.loads(l) for l in open(SEG_FILE, encoding="utf-8") if l.strip()]
    X = np.load(EMB_FILE)
    if len(rows) != len(X):
        print(f"行数不一致：segments={len(rows)} emb={len(X)}")
        raise SystemExit(1)
    me = [i for i, r in enumerate(rows) if r.get("label") == "me"]
    if not me:
        print("没有 label=me 的片段；请检查标定结果或手动调整 calib_segments.jsonl")
        raise SystemExit(1)
    overall = norm(X[me].mean(0))
    np.save(f"{OUT}/voiceprint.npy", overall)
    by_file = {}
    for i in me:
        by_file.setdefault(rows[i]["file"], []).append(X[i])
    anchors = [norm(np.mean(vs, axis=0)) for vs in by_file.values()]
    anchors = anchors[:MAX_ANCHORS] if len(anchors) >= 2 else [overall]
    np.save(f"{OUT}/anchor_multi.npy", np.stack(anchors))
    print(f"已写入 voiceprint.npy 与 anchor_multi.npy（锚点 {len(anchors)} 个，来自 {len(by_file)} 条录音）")


if __name__ == "__main__":
    main()
