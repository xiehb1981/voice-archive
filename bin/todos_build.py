#!/usr/bin/env python3
"""待办构建：按录音合并 LLM 结果与规则结果（LLM 优先）。"""
import json, hashlib, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ROOT, OUT

STATE = f"{OUT}/todo_state.json"
TODOS_FILE = f"{OUT}/todos.json"


def _load_json(path, default):
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            pass
    return default


def _load_llm_map():
    """读取 LLM 结果：优先 llm_v2.jsonl，缺失的录音用 llm_all.jsonl 补齐。"""
    llm_map = {}
    for name in ("llm_v2.jsonl", "llm_all.jsonl"):
        fp = f"{OUT}/{name}"
        if not os.path.exists(fp):
            continue
        for line in open(fp, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            llm_map.setdefault(r.get("file"), r)
    return llm_map


def _merged_llm_todos(todos):
    todos = todos or []
    if len(todos) > 1:
        return [{"text": "；".join(x.get("text", "") for x in todos if x.get("text")),
                 "quote": " / ".join(x.get("quote", "") for x in todos if x.get("quote"))[:120]}]
    return todos


def build():
    """重建 out/todos.json 并返回条目列表。"""
    state = _load_json(STATE, {})
    rows = [json.loads(l) for l in open(f"{OUT}/fixed.jsonl", encoding="utf-8") if l.strip()]
    vn = _load_json(f"{OUT}/voip_names.json", {})
    llm_map = _load_llm_map()

    def who_of(f, w):
        return w or vn.get(f) or "微信"

    items = []
    srcs = {"llm": 0, "rule": 0}
    for r in rows:
        f = r["file"]
        m = r["meta"]
        date = m.get("date", "")
        time_ = m.get("time", "")
        if f in llm_map:
            lr = llm_map[f]
            todos = _merged_llm_todos(lr.get("todos", []))
            source = lr.get("todos_source", "llm")
            for i, t in enumerate(todos):
                tid = hashlib.sha1(f"{f}#L{i}".encode()).hexdigest()[:12]
                items.append({"id": tid, "file": f, "who": who_of(f, lr.get("who") or m.get("who")),
                              "date": lr.get("date") or date, "time": time_,
                              "text": t.get("text", ""), "quote": t.get("quote", ""),
                              "source": source, "status": state.get(tid, "pending")})
                srcs["llm" if source == "llm" else "rule"] += 1
        else:
            for i, t in enumerate(r.get("l1", {}).get("todos", []) or []):
                tid = hashlib.sha1(f"{f}#{i}".encode()).hexdigest()[:12]
                items.append({"id": tid, "file": f, "who": who_of(f, m.get("who")),
                              "date": date, "time": time_,
                              "text": t.get("text", ""), "quote": t.get("quote", ""),
                              "source": "rule", "status": state.get(tid, "pending")})
                srcs["rule"] += 1
    items.sort(key=lambda x: (x["date"], x.get("time", "")))
    json.dump(items, open(TODOS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return items, srcs


def main():
    items, srcs = build()
    print(f"来源=LLM {srcs['llm']} 条 / 规则 {srcs['rule']} 条 | 待办={len(items)} 条")


if __name__ == "__main__":
    main()
