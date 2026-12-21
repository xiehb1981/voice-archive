#!/usr/bin/env python3
"""导出“两簇候选片段”供人工确认哪簇是我

默认取录音目录中最新的 3 个电话录音；可通过环境变量 VA_CALIB_FILES
（冒号分隔的完整路径）指定样本。
"""
import sys, os, glob, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import decode16k, vad_segments, SpeakerEncoder, energy_db, parse_name
from config import OUT, CALL_DIR

OUT_DIR = f"{OUT}/calib_audio"
os.makedirs(OUT_DIR, exist_ok=True)


def save_wav(path, x):
    x = np.clip(x, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def two(X):
    rng = np.random.default_rng(0)
    C = X[rng.choice(len(X), 2, replace=False)].copy()
    for _ in range(60):
        lab = (X @ C.T).argmax(1)
        for j in range(2):
            if (lab == j).sum():
                C[j] = X[lab == j].mean(0)
        C = C / np.linalg.norm(C, axis=1, keepdims=True)
    return lab, C


def pick_files():
    env = os.environ.get("VA_CALIB_FILES")
    if env:
        return [p for p in env.split(":") if p]
    return sorted(glob.glob(f"{CALL_DIR}/*.m4a"))[-3:]


def main():
    enc = SpeakerEncoder(2)
    anchor_path = f"{OUT}/voiceprint.npy"
    anchor = np.load(anchor_path) if os.path.exists(anchor_path) else None
    picks = pick_files()
    lines = ["# 声纹标定样本（请听后确认哪些是「你」说的）", ""]
    idx = 0
    for p in picks:
        if not p or not os.path.exists(p):
            continue
        m = parse_name(p)
        a = decode16k(p)
        vs = vad_segments(a)
        rows = []
        for st, s in vs:
            if len(s) / 16000 < 1.2:
                continue
            v = enc.emb(s)
            if v is not None:
                rows.append((st, s, v, energy_db(s)))
        if len(rows) < 8:
            continue
        X = np.stack([r[2] for r in rows])
        lab, C = two(X)
        idx += 1
        lines.append(f"## {idx}. {m['who']} {m['date']} {m['time']}（{len(rows)} 段）")
        for j in range(2):
            members = [i for i in range(len(rows)) if lab[i] == j]
            if not members:
                continue
            # 取离簇心最近的 2 段，且互相不重叠
            order = sorted(members, key=lambda i: -float(rows[i][2] @ C[j]))
            taken = []
            for i in order:
                st = rows[i][0]
                if any(abs(st - t) < 8 for t in taken):
                    continue
                taken.append(st)
                seg = rows[i][1]
                if len(seg) > 8 * 16000:
                    seg = seg[:8 * 16000]
                fn = f"{idx}_{m['who']}_簇{'AB'[j]}_{len(taken)}.wav"
                save_wav(f"{OUT_DIR}/{fn}", seg)
                anchor_sim = f"（锚点相似度 {float(rows[i][2] @ anchor):.2f}）" if anchor is not None else ""
                lines.append(f"- `{fn}`  第 {rows[i][0]:.0f}s 起 {len(seg) / 16000:.1f} 秒{anchor_sim}")
                if len(taken) >= 2:
                    break
        if anchor is not None:
            simA = np.mean([float(rows[i][2] @ anchor) for i in range(len(rows)) if lab[i] == 0])
            simB = np.mean([float(rows[i][2] @ anchor) for i in range(len(rows)) if lab[i] == 1])
            lines.append(f"- 统计：簇A 平均锚点相似度 {simA:.2f}，簇B {simB:.2f}（差距 {abs(simA - simB):.2f}）")
        lines.append("")
    open(f"{OUT_DIR}/README.md", "w", encoding="utf-8").write("\n".join(lines))
    print("导出完成：", OUT_DIR)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
