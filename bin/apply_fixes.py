#!/usr/bin/env python3
"""应用同音替换表（支持字母边界，避免 ABC 被二次替换）"""
import json, re
from config import ROOT, OUT
fixes={}
if os.path.exists(f"{OUT}/term_fixes.json"):
    fixes=json.load(open(f"{OUT}/term_fixes.json",encoding="utf-8"))
codes={}
import os
if os.path.exists(f"{OUT}/term_fixes_codes.json"):
    codes=json.load(open(f"{OUT}/term_fixes_codes.json",encoding="utf-8"))
fixes.update(codes)

def is_ascii_word(s): return bool(re.fullmatch(r"[A-Za-z]+", s))

# 长词优先
rules=sorted(fixes.items(), key=lambda kv: -len(kv[0]))
pat_cache={}
for k,_ in rules:
    if is_ascii_word(k):
        pat_cache[k]=re.compile(r"(?<![A-Za-z])"+re.escape(k)+r"(?![A-Za-z])")
    else:
        pat_cache[k]=re.compile(re.escape(k))

rows=[json.loads(l) for l in open(f"{OUT}/enriched.jsonl",encoding="utf-8")]
cnt={}
for r in rows:
    t=r.get("text","")
    for k,v in rules:
        if k in t:
            new, n = pat_cache[k].subn(v, t)
            if n:
                cnt[k]=cnt.get(k,0)+n
                t=new
    r["text_fixed"]=t
json.dump(cnt, open(f"{OUT}/fix_counts.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
with open(f"{OUT}/fixed.jsonl","w",encoding="utf-8") as f:
    for r in rows: f.write(json.dumps(r,ensure_ascii=False)+"\n")
print("命中:", sum(cnt.values()), "处 | 文件:", len(rows))
