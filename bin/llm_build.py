#!/usr/bin/env python3
"""全量 LLM 精炼：修正 + 待办 + 摘要（断点续跑）"""
import json, os, sys, urllib.request
from config import ROOT, OUT, LLM_BASE as BASE, LLM_MODEL as MODEL, load_llm_key
KEY=load_llm_key()
if not KEY:
    print("缺少 LLM_KEY（设置环境变量或写入 .env）"); raise SystemExit(1)
terms=json.load(open(f"{OUT}/term_fixes.json",encoding="utf-8")) if os.path.exists(f"{OUT}/term_fixes.json") else {}
if os.path.exists(f"{OUT}/term_fixes_codes.json"):
    terms.update(json.load(open(f"{OUT}/term_fixes_codes.json",encoding="utf-8")))
cust=[c["name"] for c in json.load(open(f"{OUT}/customers.json",encoding="utf-8")) if len(c["name"])>=2] if os.path.exists(f"{OUT}/customers.json") else []
SYS=f"""你是通话记录校对助手。输入是一段电话转写（语音识别可能有同音字错误）。
严格输出 JSON：
{{"fixes":[{{"from":"原文错字","to":"正确写法"}}],"todos":[{{"text":"待办，简短","quote":"原文依据"}}],"summary":"一句话"}}

已知标准术语（原文里读音相近的请改成这些）：
{', '.join(cust[:120])}

已确认替换：
{'  '.join(f'{k}→{v}' for k,v in terms.items())}

铁律：
1. 只列同音/近音错字，from 必须原样出现在原文，to 读音相近
2. 拿不准不列；from==to 不列；同一词不矛盾修正
3. 不改写、不补全、不润色
4. 待办只提取有明确时间/承诺/指令的事；没有就空数组
5. 只输出 JSON"""
def call(text):
    body=json.dumps({"model":MODEL,"messages":[{"role":"system","content":SYS},
        {"role":"user","content":text}],"temperature":0.0,"max_tokens":900}).encode()
    req=urllib.request.Request(f"{BASE}/chat/completions",data=body,
        headers={"Authorization":f"Bearer {KEY}","Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read())
rows=[json.loads(l) for l in open(f"{OUT}/fixed.jsonl",encoding="utf-8")]
OUTF=f"{OUT}/llm_all.jsonl"
done=set()
if os.path.exists(OUTF):
    for l in open(OUTF,encoding="utf-8"):
        try: done.add(json.loads(l)["file"])
        except Exception: pass
todo=[r for r in rows if len(r.get("text",""))>=25 and r["file"] not in done]
print(f"总 {len(rows)}，已完成 {len(done)}，本轮 {len(todo)}", flush=True)
tin=tout=0; ok=0
for i,r in enumerate(todo,1):
    try:
        d=call(r["text"]); u=d.get("usage",{})
        tin+=u.get("prompt_tokens",0); tout+=u.get("completion_tokens",0)
        j=json.loads(d["choices"][0]["message"]["content"].strip().strip("`").replace("json\n","",1))
        rec={"file":r["file"],"who":r["meta"]["who"],"date":r["meta"]["date"],
             "fixes":j.get("fixes",[]),"todos":j.get("todos",[]),"summary":j.get("summary","")}
        with open(OUTF,"a",encoding="utf-8") as f: f.write(json.dumps(rec,ensure_ascii=False)+"\n")
        ok+=1
        if i%20==0: print(f"[{i}/{len(todo)}] {r['meta']['who']} | tokens in={tin} out={tout}", flush=True)
    except Exception as e:
        print(f"[{i}] FAIL {type(e).__name__}", flush=True)
print(f"DONE ok={ok} tokens in={tin} out={tout}", flush=True)
