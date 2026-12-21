#!/usr/bin/env python3
"""重新抽取待办事项（不重新转写）。

用法：
  python bin/reextract_todos.py --all
  python bin/reextract_todos.py --file "通话 张三_260101_100000.m4a"
  python bin/reextract_todos.py --who 张三 --since 2026-01-01
  python bin/reextract_todos.py --all --mode rule     # 只用规则层，零成本
  python bin/reextract_todos.py --all --mode llm      # 强制用 LLM（需要 LLM_KEY）
  python bin/reextract_todos.py --all --dry-run       # 只看结果不写文件
"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from todo_extract import reextract_one, matching_files
from todos_build import build as build_todos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", default=[], help="录音文件名或完整路径，可重复")
    ap.add_argument("--all", action="store_true", help="处理全部录音（未指定过滤条件时默认）")
    ap.add_argument("--who", default="", help="按联系人过滤")
    ap.add_argument("--since", default="", help="只处理该日期及之后的录音（YYYY-MM-DD）")
    ap.add_argument("--mode", choices=("auto", "rule", "llm"), default="auto")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    files = matching_files(a.file or None, a.who or None, a.since or None)
    if not files:
        print("没有匹配的录音")
        raise SystemExit(1)
    ok = fail = 0
    for i, f in enumerate(files, 1):
        try:
            r = reextract_one(f, mode=a.mode, dry_run=a.dry_run, rebuild=False)
            ok += 1
            print(f"[{i}/{len(files)}] {os.path.basename(f)} | {r['source']} | {r['count']} 条")
        except Exception as e:
            fail += 1
            print(f"[{i}/{len(files)}] FAIL {os.path.basename(f)}: {e}")
    if not a.dry_run:
        items, srcs = build_todos()
        print(f"重新抽取完成：成功 {ok} / 失败 {fail} | 待办总数 {len(items)}（LLM {srcs['llm']} / 规则 {srcs['rule']}）")
    else:
        print(f"dry-run：成功 {ok} / 失败 {fail}（未写入任何文件）")
    raise SystemExit(0 if fail == 0 else 1)


if __name__ == "__main__":
    main()
