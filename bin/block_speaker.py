#!/usr/bin/env python3
"""给现有转写块打 speaker 标签（不重跑 ASR）"""
import json, glob, os
from config import ROOT, OUT
labs={json.loads(l)["file"]:json.loads(l) for l in open(f"{OUT}/labels.jsonl",encoding="utf-8")}
n=0
for f in glob.glob(f"{OUT}/transcripts/*.json"):
    d=json.load(open(f,encoding="utf-8"))
    L=labs.get(d.get("file",""))
    if not L: continue
    segs=L.get("segments",[])
    for s in d.get("segments",[]):
        tot={}
        for x in segs:
            a0,a1=s["start"],s["end"]; b0,b1=x["start"],x["start"]+x["dur"]
            ov=min(a1,b1)-max(a0,b0)
            if ov>0: tot[x["label"]]=tot.get(x["label"],0)+ov
        # unknown 先归入其它
        unk=tot.pop("unknown",0)
        if tot:
            best=max(tot,key=tot.get)
            share=tot[best]/max(sum(tot.values()),1)
            s["speaker"]=best if share>=0.7 else "mixed"
        elif unk>0:
            s["speaker"]="other"
        else:
            s["speaker"]="unknown"
    json.dump(d, open(f,"w",encoding="utf-8"), ensure_ascii=False, indent=1)
    n+=1
print("已标注", n, "条")
