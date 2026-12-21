#!/usr/bin/env python3
"""单文件即时处理：转写 + 追加索引（供 probe 触发）"""
import sys, os, json, time, subprocess, shlex
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import decode16k, vad_segments, Asr, parse_name, file_meta
from rebuild_blocks import smooth_labels
from config import ROOT, OUT, BIN, PYTHON, load_llm_key

TRANSCRIPTS = f"{OUT}/transcripts"
IDX = f"{OUT}/index.jsonl"
DONE = f"{OUT}/done.tsv"


def merge(segs, max_len=25.0, gap=0.6):
    blocks = []
    cur = None
    cl = 0.0
    for st, s in segs:
        d = len(s) / 16000
        if cur and (cl + d > max_len or st - (cur["start"] + cl) > gap * 3):
            blocks.append(cur)
            cur = None
        if cur is None:
            cur = {"start": st, "samples": [], "len": 0.0}
        cur["samples"].append(s)
        cur["len"] += d
        cl = cur["len"]
    if cur:
        blocks.append(cur)
    return blocks


def main(f):
    if not os.path.exists(f):
        print("file missing")
        return
    done = set()
    if os.path.exists(DONE):
        done = {l.split("\t")[0].strip() for l in open(DONE, encoding="utf-8") if l.strip()}
    if f in done:
        print("already done")
        return
    m = parse_name(f)
    asr = Asr(2)
    a = decode16k(f)
    vs = vad_segments(a)
    blocks = merge(vs)
    segs = []
    for b in blocks:
        audio = np.concatenate(b["samples"])
        txt = asr.text(audio) if len(audio) / 16000 >= 0.5 else ""
        if txt:
            segs.append({"start": round(b["start"], 1),
                         "end": round(b["start"] + b["len"], 1), "text": txt})
    rec = {"file": f, "meta": m, "dur": round(len(a) / 16000, 1), "segments": segs,
           "text": "".join(s["text"] for s in segs)}
    fm = file_meta(f)
    rec.update({"sha1": fm["sha1"], "size": fm["size"]})
    os.makedirs(TRANSCRIPTS, exist_ok=True)
    with open(f"{TRANSCRIPTS}/{m['kind']}_{os.path.basename(f)}.json", "w", encoding="utf-8") as fp:
        json.dump(rec, fp, ensure_ascii=False, indent=1)
    # 去重：已在索引里就不追加
    exists = False
    if os.path.exists(IDX):
        for line in open(IDX, encoding="utf-8"):
            try:
                if json.loads(line)["file"] == f:
                    exists = True
                    break
            except Exception:
                pass
    if not exists:
        with open(IDX, "a", encoding="utf-8") as fp:
            fp.write(json.dumps({k: rec[k] for k in ("file", "meta", "dur", "text", "sha1", "size")},
                                ensure_ascii=False) + "\n")
    with open(DONE, "a", encoding="utf-8") as fp:
        fp.write(f"{f}\t{fm['sha1']}\t{fm['size']}\n")
    # 标记待后续 enrich
    with open(f"{OUT}/enrich_queue.txt", "a", encoding="utf-8") as fp:
        fp.write(f + "\n")
    # 触发增量处理（规则/术语/待办），不阻塞
    key = load_llm_key()
    env_prefix = f"LLM_KEY={shlex.quote(key)} " if key else ""
    run = f"nice -n 19 {shlex.quote(PYTHON)} -u"
    llm = (f"{env_prefix}{run} {shlex.quote(BIN + '/llm_build2.py')}; "
           if key else "echo 'no llm key'; ")
    subprocess.Popen(
        ["sh", "-c",
         f"sleep 2; {run} {shlex.quote(BIN + '/rules.py')} >/dev/null 2>&1; "
         f"{run} {shlex.quote(BIN + '/apply_fixes.py')} >/dev/null 2>&1; "
         f"{llm}"
         f"{run} {shlex.quote(BIN + '/todos_build.py')} >/dev/null 2>&1"],
        start_new_session=True, stdout=open(os.devnull, "w"), stderr=subprocess.STDOUT)
    print(f"done {m['kind']} {m['who'][:10]} {rec['dur']:.0f}s {len(rec['text'])}字")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
