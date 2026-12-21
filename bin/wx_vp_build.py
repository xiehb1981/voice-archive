#!/usr/bin/env python3
"""微信声纹库：从「已确认清单」全量重建（不依赖旧平均值）"""
import sys, json, os, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import SpeakerEncoder
from config import ROOT, OUT
LABELED=f"{OUT}/wx_labeled.json"

def read_wav(p):
    with wave.open(p,"rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype(np.float32)/32768

def build():
    if not os.path.exists(LABELED):
        print("无已确认清单"); return
    items=json.load(open(LABELED,encoding="utf-8"))
    enc=SpeakerEncoder(2)
    by={}
    for it in items:
        p=it["wav"]
        if not os.path.exists(p): continue
        v=enc.emb(read_wav(p))
        if v is not None: by.setdefault(it["name"],[]).append(v)
    reps={}
    for n,vs in by.items():
        c=np.mean(vs,axis=0); c/=np.linalg.norm(c); reps[n]=c
    np.save(f"{OUT}/wx_voiceprints.npy", np.stack(list(reps.values())))
    json.dump(list(reps.keys()), open(f"{OUT}/wx_vp_names.json","w",encoding="utf-8"), ensure_ascii=False)
    print(f"声纹库 {len(reps)} 人")
    for n in sorted(by,key=lambda k:-len(by[k])): print(f"  {n}: {len(by[n])} 段")

if __name__=="__main__":
    build()
