#!/usr/bin/env python3
"""重新抽取待办：基于已有转写文本（含网页修改），不重新转写。

结果写入：
  - out/fixed.jsonl 的 l1.todos
  - 已存在的 out/llm_v2.jsonl / out/llm_all.jsonl 记录（更新 todos，保留摘要/纠错）
  - 最后调用 todos_build.build() 重建 out/todos.json
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import OUT, audio_kind, load_llm_key


def _load_json(path, default):
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            pass
    return default


def _write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def load_fixed():
    p = f"{OUT}/fixed.jsonl"
    if not os.path.exists(p):
        raise FileNotFoundError(f"缺少 {p}，请先运行 rules.py / apply_fixes.py")
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def effective_text(row, overrides):
    """取该录音当前最准的文本：优先应用网页分段修改，其次 text_fixed / text。"""
    f = row["file"]
    ov = (overrides.get(f) or {}).get("seg_text") or {}
    if ov:
        base = os.path.basename(f)
        kind = row.get("meta", {}).get("kind") or audio_kind(f)
        tf = f"{OUT}/transcripts/{kind}_{base}.json"
        if os.path.exists(tf):
            try:
                segs = json.load(open(tf, encoding="utf-8")).get("segments", [])
                for k, v in ov.items():
                    i = int(k)
                    if i < len(segs):
                        segs[i]["text"] = v
                return "".join(s.get("text", "") for s in segs)
            except Exception:
                pass
    return row.get("text_fixed") or row.get("text") or ""


def _update_llm_entries(f, who, date, todos, source, fixes=None, summary=None):
    """更新已存在的 llm_v2 / llm_all 记录；不存在则只更新存在的文件，不新建。"""
    for name in ("llm_v2.jsonl", "llm_all.jsonl"):
        p = f"{OUT}/{name}"
        if not os.path.exists(p):
            continue
        rows = []
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
        found = False
        for r in rows:
            if r.get("file") == f:
                found = True
                r["who"] = r.get("who") or who
                r["date"] = r.get("date") or date
                r["todos"] = todos
                r["todos_source"] = source
                if fixes is not None:
                    r["fixes"] = fixes
                if summary is not None:
                    r["summary"] = summary
        if not found and source == "llm":
            rows.append({"file": f, "who": who, "date": date,
                         "fixes": fixes or [], "todos": todos,
                         "summary": summary or "", "todos_source": "llm"})
        _write_jsonl(p, rows)


def reextract_one(file, mode="auto", dry_run=False, rebuild=True):
    """重新抽取单条录音的待办。

    mode: auto（有 LLM_KEY 用 LLM，否则规则）/ llm / rule
    返回: {"ok": True, "file","source","count","todos"}
    """
    from rules import extract as rule_extract
    fixed = load_fixed()
    target = None
    for r in fixed:
        if r.get("file") == file or os.path.basename(r.get("file", "")) == file:
            target = r
            break
    if target is None:
        raise ValueError("未找到该录音（fixed.jsonl 中不存在）")
    f = target["file"]
    overrides = _load_json(f"{OUT}/overrides.json", {})
    text = effective_text(target, overrides)
    who = target.get("meta", {}).get("who", "")
    if not who:
        vn = _load_json(f"{OUT}/voip_names.json", {})
        who = vn.get(f, "")
    date = target.get("meta", {}).get("date", "")

    use_llm = mode == "llm" or (mode == "auto" and bool(load_llm_key()))
    fixes = summary = None
    if use_llm:
        if mode == "llm" and not load_llm_key():
            raise RuntimeError("缺少 LLM_KEY，无法使用 llm 模式")
        from llm_build2 import extract as llm_extract
        res, _usage = llm_extract(text, who)
        todos = res.get("todos", []) or []
        fixes = res.get("fixes", [])
        summary = res.get("summary", "")
        source = "llm"
    else:
        known = {r.get("meta", {}).get("who", "") for r in fixed}
        known = {n for n in known if n and len(n) >= 2 and not n.isdigit()}
        ex = rule_extract(text, known)
        todos = ex.get("todos", []) or []
        source = "rule"

    if not dry_run:
        target.setdefault("l1", {})["todos"] = todos
        target["l1"]["todos_count"] = len(todos)
        _write_jsonl(f"{OUT}/fixed.jsonl", fixed)
        _update_llm_entries(f, who, date, todos, source, fixes=fixes, summary=summary)
        if rebuild:
            from todos_build import build as build_todos
            build_todos()
    return {"ok": True, "file": f, "source": source, "count": len(todos), "todos": todos}


def matching_files(filters=None, who=None, since=None):
    rows = load_fixed()
    vn = _load_json(f"{OUT}/voip_names.json", {})
    files = []
    for r in rows:
        f = r["file"]
        m = r.get("meta", {})
        w = m.get("who") or vn.get(f, "")
        if filters and not any(f == x or os.path.basename(f) == x for x in filters):
            continue
        if who and w != who:
            continue
        if since and (m.get("date") or "") < since:
            continue
        files.append(f)
    return files
