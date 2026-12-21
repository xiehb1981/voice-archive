#!/usr/bin/env python3
"""待办构建：优先 LLM 结果，回退规则结果"""
import json, hashlib, os
from config import ROOT, OUT
STATE=f"{OUT}/todo_state.json"
state=json.load(open(STATE,encoding="utf-8")) if os.path.exists(STATE) else {}
rows=[json.loads(l) for l in open(f"{OUT}/fixed.jsonl",encoding="utf-8")]
TIME={r["file"]: r["meta"].get("time","") for r in rows}
import os as _os
VN={}
if _os.path.exists(f"{OUT}/voip_names.json"):
    VN=json.load(open(f"{OUT}/voip_names.json",encoding="utf-8"))
def who_of(f, w):
    return (w or VN.get(f) or "微信")
items=[]
llm_f=f"{OUT}/llm_v2.jsonl"
if not os.path.exists(llm_f):
    llm_f=f"{OUT}/llm_all.jsonl"
if os.path.exists(llm_f):
    for line in open(llm_f,encoding="utf-8"):
        r=json.loads(line)
        todos=r.get("todos",[]) or []
        if len(todos)>1:
            todos=[{"text":"；".join(x.get("text","") for x in todos if x.get("text")),
                    "quote":" / ".join(x.get("quote","") for x in todos if x.get("quote"))[:120]}]
        for i,t in enumerate(todos):
            tid=hashlib.sha1(f"{r['file']}#L{i}".encode()).hexdigest()[:12]
            items.append({"id": tid, "file": r["file"], "who": who_of(r["file"], r["who"]),
                          "date": r["date"], "time": TIME.get(r["file"],""),
                          "text": t.get("text",""), "quote": t.get("quote",""),
                          "status": state.get(tid,"pending")})
    src="LLM"
else:
    for r in rows:
        m=r["meta"]
        for i,t in enumerate(r.get("l1",{}).get("todos",[]) or []):
            tid=hashlib.sha1(f"{r['file']}#{i}".encode()).hexdigest()[:12]
            items.append({"id": tid, "file": r["file"], "who": m["who"] or "微信",
                          "date": m["date"], "time": m.get("time",""),
                          "text": t.get("text",""), "quote":"",
                          "status": state.get(tid,"pending")})
    src="规则"
items.sort(key=lambda x:(x["date"], x.get("time","")))
json.dump(items, open(f"{OUT}/todos.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"来源={src} 待办={len(items)} 条")
