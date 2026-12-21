#!/usr/bin/env python3
"""按说话人重建转写块：相邻同 speaker 才合并"""
import sys, json, os, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import decode16k, vad_segments, Asr, parse_name

from config import ROOT, OUT, CALL_DIR, VOIP_DIR
OUTD=f"{OUT}/transcripts2"
os.makedirs(OUTD,exist_ok=True)
MAXLEN=22.0   # 单块最长
GAP=2.5       # 同 speaker 断句容忍

def smooth_labels(lab_segs):
    """把 unknown 平滑成 me/other：先看邻居多数，再按相似度就近"""
    segs=[dict(x) for x in lab_segs]
    for i,x in enumerate(segs):
        if x.get("label")!="unknown": continue
        # 前后 3 段的多数
        win=[segs[j]["label"] for j in range(max(0,i-3),min(len(segs),i+4))
             if j!=i and segs[j].get("label") in ("me","other")]
        if win:
            x["label"]=max(set(win), key=win.count)
        else:
            # 按相似度就近（score 越高越像 me）
            sc=x.get("score",0.5)
            x["label"]="me" if sc>=0.535 else "other"
    return segs

def merge_by_speaker(vad_segs, lab_segs):
    """lab_segs: [{'start','dur','label'}]；返回 [(start, end, label, [samples])]"""
    items=[]
    for st,s in vad_segs:
        dur=len(s)/16000
        # 找覆盖该段起点的声纹标签
        best=None; bestov=0
        for L in lab_segs:
            a0,a1=st, st+dur
            b0,b1=L["start"], L["start"]+L["dur"]
            ov=min(a1,b1)-max(a0,b0)
            if ov>bestov: bestov,best=ov,L["label"]
        items.append({"start":st,"dur":dur,"lab":best or "unknown","samples":s})
    out=[]
    cur=None
    for it in items:
        if cur and cur["lab"]==it["lab"] and it["start"]-(cur["start"]+cur["dur"])<GAP and cur["dur"]+it["dur"]<=MAXLEN:
            cur["dur"]+=it["dur"]; cur["samples"].append(it["samples"])
        else:
            if cur: out.append(cur)
            cur={"start":it["start"],"dur":it["dur"],"lab":it["lab"],"samples":[it["samples"]]}
    if cur: out.append(cur)
    return out

def main():
    labels={json.loads(l)["file"]:json.loads(l) for l in open(f"{OUT}/labels.jsonl",encoding="utf-8")}
    files=sorted(glob.glob(f"{CALL_DIR}/*.m4a"))+sorted(glob.glob(f"{VOIP_DIR}/*.m4a"))
    asr=Asr(2)
    n=0
    import sys as _s
    start=int(_s.argv[1]) if len(_s.argv)>1 else 0
    limit=int(_s.argv[2]) if len(_s.argv)>2 else 0
    files=files[start:start+limit] if limit else files[start:]
    for f in files:
        L=labels.get(f)
        if not L: continue
        m=parse_name(f)
        a=decode16k(f)
        vs=vad_segments(a)
        blocks=merge_by_speaker(vs, smooth_labels(L.get("segments",[])))
        segs=[]
        for b in blocks:
            audio=np.concatenate(b["samples"])
            txt=asr.text(audio) if len(audio)/16000>=0.5 else ""
            if txt:
                segs.append({"start":round(b["start"],1),"end":round(b["start"]+b["dur"],1),
                             "speaker":b["lab"],"text":txt})
        rec={"file":f,"meta":m,"dur":round(len(a)/16000,1),"segments":segs,
             "text":"".join(s["text"] for s in segs)}
        with open(f"{OUTD}/{m['kind']}_{os.path.basename(f)}.json","w",encoding="utf-8") as fp:
            json.dump(rec, fp, ensure_ascii=False, indent=1)
        n+=1
        if n%20==0: print(f"[{n}/{len(files)}] {m['who'][:8]}", flush=True)
    print(f"完成 {n} 条 -> {OUTD}")

if __name__=="__main__":
    main()
