#!/usr/bin/env python3
"""错词学习引擎：文本 diff -> 替换规则 -> 按声纹/联系人分组存储"""
import json, os, difflib, re
from config import ROOT, OUT
TERMS=f"{OUT}/terms_v2.json"

def load():
    if os.path.exists(TERMS):
        return json.load(open(TERMS,encoding="utf-8"))
    return {"global": {}, "by_speaker": {}}

def save(d):
    json.dump(d, open(TERMS,"w",encoding="utf-8"), ensure_ascii=False, indent=1)

def learn(old, new, speaker):
    """从修改前后文本抽取替换规则（首尾对齐取中间差异）"""
    if not old or not new or old == new: return []
    n1, n2 = len(old), len(new)
    i = 0
    while i < n1 and i < n2 and old[i] == new[i]:
        i += 1
    j = 0
    while j < n1 - i and j < n2 - i and old[n1 - 1 - j] == new[n2 - 1 - j]:
        j += 1
    a = old[i:n1 - j].strip()
    b = new[i:n2 - j].strip()
    if not a or not b or a == b: return []
    if len(a) > 10 or len(b) > 12: return []
    if len(a) < 2 or len(b) < 2: return []   # 单字符不学（避免 5→6 这类泛化误伤）
    if re.fullmatch(r"[\s，。,.!?！？、；;：:…\-—]+", a): return []
    return [(a, b)]

def add(rules, speaker):
    d=load()
    key=speaker or "_unknown"
    bucket=d.setdefault("by_speaker",{}).setdefault(key,{})
    added=[]
    for a,b in rules:
        if not a or not b: continue
        # 全局已有同规则则跳过
        if d.get("global",{}).get(a)==b: continue
        bucket[a]=b
        added.append((a,b))
    save(d)
    return added

def active_for(speaker):
    """返回该说话人可用的规则（全局 + 个人）"""
    d=load()
    out=dict(d.get("global",{}))
    out.update(d.get("by_speaker",{}).get(speaker or "_unknown",{}))
    return out

if __name__=="__main__":
    import sys
    print(json.dumps(load(), ensure_ascii=False)[:300])
