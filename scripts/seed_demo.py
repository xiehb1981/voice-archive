#!/usr/bin/env python3
"""生成可直接预览的「示例数据」（全部为虚构内容）。

用法: python scripts/seed_demo.py [--out OUT_DIR]
默认写入仓库根目录的 out/。演示数据不包含任何音频文件。
"""
import argparse, hashlib, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "bin"))
from config import REC

DEMO_CALLS = [
    {
        "file": os.path.join(REC, "Call", "通话 张三_260101_100000.m4a"),
        "kind": "call", "who": "张三", "date": "2026-01-01", "time": "10:00:00",
        "dur": 65.0,
        "segments": [
            {"start": 0.0, "end": 6.5, "speaker": "other", "text": "喂，明天下午三点把两箱货送到仓库。"},
            {"start": 6.8, "end": 12.0, "speaker": "me", "text": "好的，记得带发票，我这边再确认一下数量。"},
        ],
        "todos": [{"text": "明天下午三点送货到仓库，带发票", "quote": "明天下午三点把两箱货送到仓库"}],
        "keywords": ["送货", "仓库", "发票"], "amounts": ["两箱"], "dates": ["明天"],
        "summary": "约定明天下午三点送两箱货到仓库并带发票。",
        "labels": [
            {"start": 0.0, "dur": 6.5, "score": 0.90, "label": "other"},
            {"start": 6.8, "dur": 5.2, "score": 0.93, "label": "me"},
        ],
        "customers": [],
    },
    {
        "file": os.path.join(REC, "Call", "通话 李四_260102_093000.m4a"),
        "kind": "call", "who": "李四", "date": "2026-01-02", "time": "09:30:00",
        "dur": 42.3,
        "segments": [
            {"start": 0.0, "end": 5.0, "speaker": "other", "text": "示例客户A那边的报价单发了吗？"},
            {"start": 5.4, "end": 10.2, "speaker": "me", "text": "还没，我今天下午核对后发给你。"},
        ],
        "todos": [{"text": "今天下午核对后发送示例客户A报价单", "quote": "今天下午核对后发给你"}],
        "keywords": ["报价单", "示例客户A", "核对"], "amounts": [], "dates": ["今天"],
        "summary": "今天下午核对并发送示例客户A的报价单。",
        "labels": [
            {"start": 0.0, "dur": 5.0, "score": 0.89, "label": "other"},
            {"start": 5.4, "dur": 4.8, "score": 0.94, "label": "me"},
        ],
        "customers": ["示例客户A"],
    },
    {
        "file": os.path.join(REC, "VoIP Recorder", "微信_260102_110000.m4a"),
        "kind": "voip", "who": "", "who_from": "示例", "who_override": "王五",
        "date": "2026-01-02", "time": "11:00:00", "dur": 30.0,
        "segments": [
            {"start": 0.0, "end": 4.5, "speaker": "other", "text": "周五前回复报价单，示例客户A要两份。"},
            {"start": 4.8, "end": 8.5, "speaker": "me", "text": "收到，我记下来了。"},
        ],
        "todos": [{"text": "周五前回复示例客户A报价单（两份）", "quote": "周五前回复报价单"}],
        "keywords": ["报价单", "示例客户A", "回复"], "amounts": [], "dates": ["周五"],
        "summary": "周五前向示例客户A回复两份报价单。",
        "labels": [
            {"start": 0.0, "dur": 4.5, "score": 0.88, "label": "other"},
            {"start": 4.8, "dur": 3.7, "score": 0.95, "label": "me"},
        ],
        "customers": ["示例客户A"],
    },
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "out"))
    args = ap.parse_args()
    out = args.out
    tdir = os.path.join(out, "transcripts")
    os.makedirs(tdir, exist_ok=True)

    index = []
    fixed = []
    labels = []
    mentions = []
    llm = []
    todos = []
    voip_names = {}

    for i, c in enumerate(DEMO_CALLS):
        meta = {"kind": c["kind"], "who": c["who"], "date": c["date"], "time": c["time"],
                "file": os.path.basename(c["file"])}
        text = "".join(s["text"] for s in c["segments"])
        base = {"file": c["file"], "meta": meta, "dur": c["dur"], "text": text,
                "sha1": hashlib.sha1(f"demo-{i}".encode()).hexdigest(),
                "size": int(c["dur"] * 16000)}
        index.append(base)
        rec = dict(base)
        rec["segments"] = c["segments"]
        with open(os.path.join(tdir, f"{c['kind']}_{os.path.basename(c['file'])}.json"), "w",
                  encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
        l1 = {
            "amounts": c["amounts"], "dates": c["dates"],
            "todos": [dict(t, trigger="demo") for t in c["todos"]],
            "mentions": [], "keywords": c["keywords"], "spam": False,
            "todos_count": len(c["todos"]), "has_money": bool(c["amounts"]),
        }
        fr = dict(rec)
        fr.pop("segments", None)
        fr["l1"] = l1
        fr["text_fixed"] = text
        fixed.append(fr)
        labels.append({"file": c["file"], "meta": meta, "dur": c["dur"],
                       "segments": c["labels"],
                       "me_sec": sum(x["dur"] for x in c["labels"] if x["label"] == "me"),
                       "other_sec": sum(x["dur"] for x in c["labels"] if x["label"] == "other"),
                       "unk_sec": 0})
        if c["customers"]:
            mentions.append({"file": c["file"], "customers": c["customers"],
                             "matches": [f"{x}|{x}" for x in c["customers"]]})
        if c.get("who_override"):
            voip_names[c["file"]] = c["who_override"]
        llm.append({"file": c["file"], "who": c.get("who_override") or c["who"],
                    "date": c["date"], "fixes": [], "todos": c["todos"],
                    "summary": c["summary"]})
        for j, t in enumerate(c["todos"]):
            tid = hashlib.sha1(f"{c['file']}#L{j}".encode()).hexdigest()[:12]
            todos.append({"id": tid, "file": c["file"],
                          "who": c.get("who_override") or c["who"] or "网络通话",
                          "date": c["date"], "time": c["time"], "text": t["text"],
                          "quote": t["quote"], "status": "pending"})

    def dump_jsonl(name, rows):
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    dump_jsonl("index.jsonl", index)
    dump_jsonl("enriched.jsonl", fixed)
    dump_jsonl("fixed.jsonl", fixed)
    dump_jsonl("labels.jsonl", labels)
    dump_jsonl("llm_all.jsonl", llm)
    dump_jsonl("llm_v2.jsonl", llm)
    with open(os.path.join(out, "todos.json"), "w", encoding="utf-8") as f:
        json.dump(todos, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "customer_mentions.json"), "w", encoding="utf-8") as f:
        json.dump(mentions, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "customers.json"), "w", encoding="utf-8") as f:
        json.dump([
            {"code": "C001", "name": "示例客户A", "aliases": ["KH1", "示例客户A"]},
            {"code": "C002", "name": "示例客户B", "aliases": ["KH2", "示例客户B"]},
        ], f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "terms_v2.json"), "w", encoding="utf-8") as f:
        json.dump({"global": {"示例错字": "示例正字"}, "by_speaker": {}}, f,
                  ensure_ascii=False, indent=1)
    with open(os.path.join(out, "todo_state.json"), "w", encoding="utf-8") as f:
        json.dump({}, f)
    with open(os.path.join(out, "contacts_map.json"), "w", encoding="utf-8") as f:
        json.dump({}, f)
    with open(os.path.join(out, "voip_names.json"), "w", encoding="utf-8") as f:
        json.dump(voip_names, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out, "overrides.json"), "w", encoding="utf-8") as f:
        json.dump({}, f)
    print(f"已生成示例数据 -> {out}（{len(DEMO_CALLS)} 条虚构通话，无音频文件）")


if __name__ == "__main__":
    main()
