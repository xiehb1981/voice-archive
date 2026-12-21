#!/usr/bin/env python3
"""标定：10 通样本的三值声纹标注 + 全局说话人聚类（找“我”）"""
import sys, os, json, glob, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import squareform
from common import decode16k, vad_segments, SpeakerEncoder, energy_db, parse_name

MIN_SEG = 0.6          # 最短语音段
LINK_TH = 0.28         # 层次聚类距离阈值（余弦距离），越小越严
LOWCONF = 0.55         # 段-簇中心相似度低于此 → unknown

def pick_samples():
    from config import ROOT, OUT, CALL_DIR, VOIP_DIR
    call = sorted(glob.glob(f"{CALL_DIR}/*.m4a"))
    voip = sorted(glob.glob(f"{VOIP_DIR}/*.m4a"))
    short = [f for f in call if os.path.getsize(f) < 260_000][:3]   # ~<60s
    long_ = [f for f in call if os.path.getsize(f) > 900_000][:5]   # ~>3min
    wx = voip[-2:]
    return short + long_ + wx

def main():
    files = pick_samples()
    enc = SpeakerEncoder(2)
    segs = []
    t0 = time.time()
    for p in files:
        a = decode16k(p)
        vs = vad_segments(a)
        n = 0
        for start, s in vs:
            if len(s) / 16000 < MIN_SEG:
                continue
            v = enc.emb(s)
            if v is None:
                continue
            segs.append({"file": p, "start": float(start), "dur": len(s) / 16000,
                         "emb": v, "db": energy_db(s)})
            n += 1
        print(f"[{os.path.basename(p)[:30]:32s}] {len(a)/16000:5.0f}s -> {len(vs):3d} 段, 用 {n}", flush=True)
    print(f"总段数 {len(segs)}，耗时 {time.time()-t0:.1f}s", flush=True)

    X = np.stack([s["emb"] for s in segs])
    sim = X @ X.T
    D = np.clip(1 - sim, 0, 2)
    np.fill_diagonal(D, 0)
    Z = linkage(squareform(D, checks=False), method="average")
    lab = fcluster(Z, t=LINK_TH, criterion="distance")

    # 簇中心
    clusters = {}
    for i, l in enumerate(lab):
        clusters.setdefault(l, []).append(i)
    centers = {l: X[idx].mean(0) for l, idx in clusters.items()}
    for l in centers:
        centers[l] /= np.linalg.norm(centers[l])

    # 覆盖录音数最多的簇 = 我
    cover = {l: len({segs[i]["file"] for i in idx}) for l, idx in clusters.items()}
    me = max(cover, key=cover.get)
    print(f"\n簇数 {len(clusters)}；覆盖录音数 Top5: " +
          ", ".join(f"c{l}:{c}通/{len(clusters[l])}段" for l, c in sorted(cover.items(), key=lambda x: -x[1])[:5]), flush=True)
    print(f"判定『我』= 簇 {me}（覆盖 {cover[me]}/{len(files)} 通）\n", flush=True)

    # 三值标注
    out = []
    for s in segs:
        best_l, best_sim = None, -1
        for l, c in centers.items():
            sim_v = float(s["emb"] @ c)
            if sim_v > best_sim:
                best_l, best_sim = l, sim_v
        if s["file"] and best_l == me and best_sim >= LOWCONF:
            label = "me"
        elif best_l != me and best_sim >= LOWCONF:
            label = "other"
        else:
            label = "unknown"
        out.append({"file": s["file"], "start": round(s["start"], 1),
                    "dur": round(s["dur"], 1), "db": round(s["db"]),
                    "cluster": int(best_l), "sim": round(best_sim, 2), "label": label})

    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/calib_segments.jsonl", "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 每通汇总
    print("每通录音的标注分布：")
    by_file = {}
    for r in out:
        by_file.setdefault(r["file"], []).append(r)
    for p, rows in by_file.items():
        m = parse_name(p)
        cnt = {k: sum(1 for r in rows if r["label"] == k) for k in ("me", "other", "unknown")}
        sims = [r["sim"] for r in rows]
        print(f"  {m['kind']:4s} {m['who'][:10]:12s} 段={len(rows):3d} me={cnt['me']:2d} other={cnt['other']:2d} ?={cnt['unknown']:2d} sim均{np.mean(sims):.2f} min{min(sims):.2f}", flush=True)

    np.save(f"{OUT}/calib_emb.npy", X)
    with open(f"{OUT}/calib_meta.json", "w") as f:
        json.dump({"files": files, "me_cluster": int(me), "cover": {str(k): v for k, v in cover.items()},
                   "link_th": LINK_TH, "lowconf": LOWCONF}, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
