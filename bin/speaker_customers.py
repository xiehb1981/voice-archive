#!/usr/bin/env python3
"""统计每个说话人提过的客户（用于精简 prompt）"""
import json, collections
from config import ROOT, OUT
rows={json.loads(l)["file"]:json.loads(l) for l in open(f"{OUT}/fixed.jsonl",encoding="utf-8")}
mentions={}
mp=f"{OUT}/customer_mentions.json"
if __import__("os").path.exists(mp):
    for h in json.load(open(mp,encoding="utf-8")):
        mentions[h["file"]]=h.get("customers",[]) or [m.split("|")[0] for m in h.get("matches",[])]
agg=collections.defaultdict(collections.Counter)
for f,r in rows.items():
    who=r["meta"]["who"] or "微信"
    for c in mentions.get(f,[]):
        agg[who][c]+=1
out={w:dict(cnt.most_common(30)) for w,cnt in agg.items()}
json.dump(out, open(f"{OUT}/speaker_customers.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"说话人 {len(out)} 个，平均客户 {sum(len(v) for v in out.values())/max(len(out),1):.1f} 个")
for w,v in list(out.items())[:5]:
    print(f"  {w}: {list(v.items())[:4]}")
