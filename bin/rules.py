#!/usr/bin/env python3
"""L1 规则层：从转写文本抽取金额/日期/待办/人名/关键词（零 LLM）"""
import sys, os, json, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import ROOT, OUT as OUT_DIR
IDX = f"{ROOT}/out/index.jsonl"
OUT = f"{OUT_DIR}/enriched.jsonl"

MONEY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(万|千|百|元|块|毛|角)?")
DATE_WORDS = ["今天", "明天", "后天", "大后天", "昨天", "前天", "周一", "周二", "周三", "周四",
              "周五", "周六", "周日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六",
              "星期日", "下周", "上周", "这个月", "下个月", "月底", "月初", "下周一", "下周二",
              "下周三", "下周四", "下周五"]
TODO_TRIGGERS = ["记得", "要", "得", "必须", "安排", "回复", "确认", "联系", "催", "准备",
                 "报价", "送货", "对账", "开票", "补", "改", "换", "查", "问", "发"]
SPAM_WORDS = ["贷款", "保险", "理财", "房产", "中奖", "退款", "注销", "积分", "优惠", "推销"]

def seg_split(text):
    """按标点/语气词粗切句"""
    parts = re.split(r"[。！？!?；;\n]+|(?<=[嗯啊哦])\s+", text)
    return [p.strip() for p in parts if p.strip()]

def extract(text, known_names):
    out = {"amounts": [], "dates": [], "todos": [], "mentions": [], "keywords": []}
    # 金额
    for m in MONEY_RE.finditer(text):
        num, unit = m.group(1), m.group(2) or ""
        if len(num) <= 6:
            out["amounts"].append((num + unit).strip())
    out["amounts"] = list(dict.fromkeys(out["amounts"]))[:5]
    # 日期词
    for w in DATE_WORDS:
        if w in text:
            out["dates"].append(w)
    out["dates"] = list(dict.fromkeys(out["dates"]))[:5]
    # 待办（句级，收紧版）
    ACTION = ("发货", "发料", "送货", "装车", "报价", "对账", "开票", "发单", "下单",
              "备货", "入库", "出库", "过磅", "称重", "核对", "确认", "安排", "准备",
              "联系", "回复", "催", "补", "改", "换", "查", "问", "拿", "送", "发")
    TIME = ("明天", "后天", "大后天", "今天", "周一", "周二", "周三", "周四", "周五",
            "周六", "周日", "下周", "上周", "月底", "月初", "这个月", "下个月", "一会儿", "等下")
    NEG = ("不要", "不用", "没有", "不用了", "别")
    for s in seg_split(text):
        if len(s) < 6 or len(s) > 50:
            continue
        if s.endswith(("吗", "呢", "吧", "？", "?")):
            continue
        if any(n in s for n in NEG):
            continue
        if not any(k in s for k in TIME):
            continue
        if not any(a in s for a in ACTION):
            continue
        out["todos"].append({"text": s[:60], "trigger": "time+action"})
    out["todos"] = out["todos"][:3]
    # 人名提及（联系人名出现在文本中）
    for n in known_names:
        if len(n) >= 2 and n in text:
            out["mentions"].append(n)
    out["mentions"] = list(dict.fromkeys(out["mentions"]))[:5]
    return out

def keywords(text, topk=8):
    try:
        import jieba
        import jieba.analyse
        return jieba.analyse.extract_tags(text, topK=topk)
    except Exception:
        return []

def main():
    rows = [json.loads(l) for l in open(IDX, encoding="utf-8") if l.strip()]
    known = {r["meta"]["who"] for r in rows if len(r["meta"]["who"] or "") >= 2
             and not r["meta"]["who"].isdigit()}
    out = []
    stat = collections.Counter()
    for r in rows:
        text = r.get("text", "")
        who = r["meta"]["who"]
        is_num = who.isdigit()
        ex = extract(text, known)
        spam = is_num and any(w in text for w in SPAM_WORDS)
        rec = dict(r)
        rec["l1"] = ex
        rec["l1"]["spam"] = spam
        rec["l1"]["keywords"] = keywords(text)
        rec["l1"]["todos_count"] = len(ex["todos"])
        rec["l1"]["has_money"] = bool(ex["amounts"])
        if ex["todos"]:
            stat["有待办"] += 1
        if ex["amounts"]:
            stat["涉金额"] += 1
        if spam:
            stat["疑似骚扰"] += 1
        out.append(rec)
    with open(OUT, "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"输出 {len(out)} 条 -> {OUT}")
    print("统计:", dict(stat))
    # 样例
    for r in out[:3]:
        print(json.dumps({"who": r["meta"]["who"], "l1": r["l1"]}, ensure_ascii=False)[:300])

if __name__ == "__main__":
    main()
