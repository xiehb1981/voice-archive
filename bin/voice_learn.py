#!/usr/bin/env python3
"""处理改名队列：把用户手动命名的录音声纹加入微信声纹库"""
import sys, json, os, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import decode16k, SpeakerEncoder
from config import ROOT, OUT, PYTHON
Q=f"{OUT}/voice_learn_queue.jsonl"
L=f"{OUT}/wx_labeled.json"
if not os.path.exists(Q):
    print("无待学习队列"); sys.exit(0)
items=[]
for line in open(Q,encoding="utf-8"):
    try: items.append(json.loads(line))
    except Exception: pass
if not items:
    print("队列为空"); sys.exit(0)
labs={json.loads(l)["file"]:json.loads(l) for l in open(f"{OUT}/labels.jsonl",encoding="utf-8")}
labeled=json.load(open(L,encoding="utf-8")) if os.path.exists(L) else []
enc=SpeakerEncoder(2)
added=0
for it in items:
    f,name=it.get("file"),it.get("name")
    if not f or not name: continue
    L2=labs.get(f)
    if not L2: continue
    segs=[s for s in L2["segments"] if s["label"]=="other" and s["dur"]>=2.0][:2]
    if not segs: continue
    a=decode16k(f)
    for s in segs:
        v=enc.emb(a[int(s["start"]*16000):int((s["start"]+s["dur"])*16000)])
        if v is None: continue
        p=f"{OUT}/learned/{name}_{os.path.basename(f)}_{int(s['start'])}.npy"
        os.makedirs(f"{OUT}/learned",exist_ok=True)
        np.save(p,v)
        labeled.append({"name":name,"wav":p,"src":"learned"})
        added+=1
json.dump(labeled, open(L,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
os.remove(Q)
print(f"学习 {added} 段，声纹库重建中")
import subprocess
subprocess.run([PYTHON, os.path.join(os.path.dirname(os.path.abspath(__file__)), "wx_vp_build.py")])
