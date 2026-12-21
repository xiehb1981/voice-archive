#!/usr/bin/env python3
"""导出 me/other 标注片段供人工校准"""
import sys, os, json, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import decode16k
from config import ROOT, OUT as OUT_DIR
OUT=f"{OUT_DIR}/calib_spk"
os.makedirs(OUT, exist_ok=True)
def save(p,x):
    x=np.clip(x,-1,1)
    with wave.open(p,"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((x*32767).astype("<i2").tobytes())
rows=[json.loads(l) for l in open(f"{OUT_DIR}/labels.jsonl",encoding="utf-8")]
def pick(label, n, seen):
    out=[]
    for r in rows:
        if r["meta"]["who"].isdigit(): continue
        segs=[s for s in r["segments"] if s["label"]==label and s["dur"]>=2.0]
        if not segs: continue
        if r["meta"]["who"] in seen: continue
        segs.sort(key=lambda s: -s["dur"])
        out.append((r["file"], segs[0]))
        seen.add(r["meta"]["who"])
        if len(out)>=n: break
    return out
seen=set(); items=[]
items+= [("me",)+x for x in pick("me",3,seen)]
items+= [("other",)+x for x in pick("other",3,seen)]
lines=["# 声纹标注校准（请听，告诉我每条是不是「你」说的）",""]
for i,(lab,file,seg) in enumerate(items,1):
    a=decode16k(file)
    st=int(seg["start"]*16000); en=min(len(a),int((seg["start"]+min(seg["dur"],6))*16000))
    fn=f"{OUT}/{i}_{lab}_{seg['start']:.0f}s.wav"; save(fn,a[st:en])
    print(f"{i}. {fn}  标注={lab} 相似度={seg['score']}  {os.path.basename(file)[:24]}")
    lines.append(f"{i}. `{os.path.basename(fn)}` 算法标注：{'我' if lab=='me' else '对方'}")
    print(f"   文本: ")
open(f"{OUT}/README.md","w",encoding="utf-8").write("\n".join(lines))
