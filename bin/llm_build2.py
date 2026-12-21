#!/usr/bin/env python3
"""LLM 精炼 v2：术语按说话人分组加载（降 token）"""
import json, os, sys, urllib.request, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fix_engine import active_for
from config import ROOT, OUT, LLM_BASE as BASE, LLM_MODEL as MODEL, load_llm_key
KEY=load_llm_key()

BASE_SYS="""你是通话记录校对助手。输入是一段电话转写（语音识别可能有同音字错误）。
严格输出 JSON：
{"fixes":[{"from":"原文错字","to":"正确写法"}],"todos":[{"text":"待办，简短","quote":"原文依据"}],"summary":"一句话"}

【什么算待办】有明确对象+动作+结果，能直接照着做。例：周一上午送达三箱货 / 下午两点回电确认单号 / 找小王核对数量
【什么不算】重复表述只留最具体一条；太泛"核对数据"；过程描述"先装起来"；规则常识；状态"下周一来上班"；纯提问"来得及吗"
【要求】
- 每通电话**最多输出 1 条待办**：有多件事就合并成一句话（用「；」分隔要点）
- 没有明确待办就返回空数组
- 只输出 JSON"""

_CUST=None
def speaker_cust(who):
    global _CUST
    if _CUST is None:
        fp=f"{OUT}/speaker_customers.json"
        _CUST=json.load(open(fp,encoding="utf-8")) if os.path.exists(fp) else {}
    v=_CUST.get(who) or _CUST.get(who.replace("0","",1)) if who else {}
    return list((v or {}).keys())[:20]

def build_sys(who):
    t=active_for(who)
    terms='  '.join(f'{k}→{v}' for k,v in t.items())
    cs=speaker_cust(who)
    cs_line=f"\n【该联系人常提的客户】{', '.join(cs)}" if cs else ""
    return BASE_SYS + f"\n\n【可用术语】\n{terms[:1200]}" + cs_line

def call(text, who, retry=3):
    key = load_llm_key() or KEY
    if not key:
        raise RuntimeError("缺少 LLM_KEY（设置环境变量或写入 .env）")
    sysmsg=build_sys(who)
    for i in range(retry):
        try:
            body=json.dumps({"model":MODEL,"messages":[{"role":"system","content":sysmsg},
                {"role":"user","content":text}],"temperature":0.0,"max_tokens":700}).encode()
            req=urllib.request.Request(f"{BASE}/chat/completions",data=body,
                headers={"Authorization":f"Bearer {key}","Content-Type":"application/json"})
            with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read())
        except Exception:
            if i==retry-1: raise
            time.sleep(2)

def extract(text, who):
    """调用 LLM 抽取纠错/待办/摘要，返回 (结果字典, usage)。"""
    d = call(text, who)
    u = d.get("usage", {})
    j = json.loads(d["choices"][0]["message"]["content"].strip().strip("`").replace("json\n", "", 1))
    return {"fixes": j.get("fixes", []), "todos": j.get("todos", []),
            "summary": j.get("summary", "")}, u


def main():
    if not load_llm_key():
        print("缺少 LLM_KEY（设置环境变量或写入 .env）")
        raise SystemExit(1)
    rows=[json.loads(l) for l in open(f"{OUT}/fixed.jsonl",encoding="utf-8")]
    OUTF=f"{OUT}/llm_v2.jsonl"
    done=set()
    if os.path.exists(OUTF):
        for l in open(OUTF,encoding="utf-8"):
            try: done.add(json.loads(l)["file"])
            except Exception: pass
    limit=int(sys.argv[1]) if len(sys.argv)>1 else 0
    todo=[r for r in rows if len(r.get("text",""))>=25 and r["file"] not in done]
    if limit: todo=todo[:limit]
    print(f"待处理 {len(todo)}", flush=True)
    tin=tout=0
    for i,r in enumerate(todo,1):
        who=r["meta"]["who"]
        try:
            j, u = extract(r.get("text_fixed") or r.get("text", ""), who)
            tin+=u.get("prompt_tokens",0); tout+=u.get("completion_tokens",0)
            rec={"file":r["file"],"who":who,"date":r["meta"]["date"],
                 "fixes":j.get("fixes",[]),"todos":j.get("todos",[]),"summary":j.get("summary","")}
            with open(OUTF,"a",encoding="utf-8") as f: f.write(json.dumps(rec,ensure_ascii=False)+"\n")
            if i%10==0: print(f"[{i}/{len(todo)}] in={tin} out={tout}", flush=True)
        except Exception as e:
            print(f"[{i}] FAIL {type(e).__name__}", flush=True)
    print(f"DONE in={tin} out={tout}", flush=True)

if __name__=="__main__": main()
