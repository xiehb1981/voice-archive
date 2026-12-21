#!/usr/bin/env python3
"""用 LLM 校正待办（试点）"""
import json, os, sys, urllib.request, time
from config import ROOT, OUT, LLM_BASE as BASE, LLM_MODEL as MODEL, load_llm_key
KEY=load_llm_key()
if not KEY:
    print("缺少 LLM_KEY"); sys.exit(1)

SYS="""你是通话记录校对助手。输入是一段电话转写（语音识别可能有同音字错误）。
严格输出 JSON：
{"fixes":[{"from":"原文错字","to":"正确写法"}],"todos":[{"text":"待办，简短","quote":"原文里的依据"}],"summary":"一句话"}
铁律：
1. 只列出【同音/近音错字】的替换对，绝不改写、补全、删除、润色任何内容
2. from 必须原样出现在原文里；to 必须与 from 读音相近（如 示例错词→示例正确词）
3. 拿不准的不要列，宁可漏掉
4. 待办只提取有明确时间/承诺/指令的事，闲聊不算；没有就空数组
5. 只输出 JSON"""

def call(text):
    body=json.dumps({"model":MODEL,"messages":[
        {"role":"system","content":SYS},
        {"role":"user","content":text}],
        "temperature":0.0,"max_tokens":1200}).encode()
    req=urllib.request.Request(f"{BASE}/chat/completions",data=body,
        headers={"Authorization":f"Bearer {KEY}","Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=60) as r:
        d=json.loads(r.read())
    return d["choices"][0]["message"]["content"], d.get("usage",{})

def main():
    rows=[json.loads(l) for l in open(f"{OUT}/fixed.jsonl",encoding="utf-8")]
    withtodo=[r for r in rows if r.get("l1",{}).get("todos")]
    print(f"含待办通话 {len(todo:=withtodo)} 条")
    n=int(sys.argv[1]) if len(sys.argv)>1 else 20
    tot_in=tot_out=0
    out=[]
    for r in withtodo[:n]:
        t=r["text"]
        try:
            res,usage=call(t)
            tot_in+=usage.get("prompt_tokens",0); tot_out+=usage.get("completion_tokens",0)
            print(f"\n=== {r['meta']['who']} {r['meta']['date']} {r['meta']['time']} ===")
            print("原文:", t[:120])
            try:
                j=json.loads(res.strip().strip("`").replace("json\n","",1))
                print("修正:", j.get("fixes"))
                print("待办:", [t["text"] for t in j.get("todos",[])])
                print("摘要:", j.get("summary"))
            except Exception:
                print("LLM(raw):", res[:400])
            out.append({"file":r["file"],"who":r["meta"]["who"],"raw":t,"llm":res})
        except Exception as e:
            print("FAIL", r["file"], e)
    print(f"\n合计 tokens: 输入 {tot_in} 输出 {tot_out}")
    json.dump(out, open(f"{OUT}/llm_test.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__=="__main__": main()
