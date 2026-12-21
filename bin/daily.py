#!/usr/bin/env python3
"""每日维护：增量转写 -> 声纹 -> 术语 -> LLM 精炼 -> 统计
只处理新增，已有结果跳过，控制 token 消耗。
"""
import json, os, sys, subprocess, time
from config import ROOT, LOGS, PYTHON, load_llm_key
BIN=f"{ROOT}/bin"
PY=PYTHON
LOG=f"{LOGS}/daily.log"

def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    line=f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG,"a",encoding="utf-8") as f: f.write(line+"\n")

def run(name, cmd, env=None, timeout=3600):
    t=time.time()
    e=os.environ.copy()
    if env: e.update(env)
    try:
        p=subprocess.run(cmd, shell=True, capture_output=True, text=True, env=e, timeout=timeout)
    except subprocess.TimeoutExpired:
        log(f"{name} TIMEOUT {timeout}s ({time.time()-t:.0f}s) 跳过继续")
        return False
    tail=(p.stdout or "").strip().split("\n")[-1] if p.stdout else ""
    log(f"{name}: {tail[:120]} ({time.time()-t:.0f}s)")
    if p.returncode!=0:
        log(f"{name} FAILED rc={p.returncode} { (p.stderr or '')[-200:] }")
    return p.returncode==0

def _other_daily_running():
    """部分文件系统（如 FUSE）不支持 fcntl.flock，改用 pidfile + /proc 存活校验。"""
    p = "/tmp/va_daily.pid"
    try:
        pid = int(open(p).read().strip())
    except Exception:
        return False
    if pid == os.getpid():
        return False
    try:
        cl = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode()
    except Exception:
        return False
    return "daily.py" in cl


def main():
    # 单实例锁：守护进程被重启时不会再起第二份 daily（否则 bulk/声纹重复跑、抢同一份产出）
    # 2026-11-26 加；回滚 cp -a bin/daily.py.bak-* bin/daily.py
    if _other_daily_running():
        log("=== 另一份 daily 正在运行，本次跳过 ===")
        return
    try:
        with open("/tmp/va_daily.pid", "w") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass
    log("=== 每日维护开始 ===")
    # 1. 新录音转写（bulk 自动跳过已完成）
    run("转写", f"{PY} -u {BIN}/bulk.py --threads 2")
    # 2. 规则层
    run("规则层", f"{PY} -u {BIN}/rules.py")
    # 3. 术语替换
    run("术语", f"{PY} -u {BIN}/apply_fixes.py")
    # 4. 声纹标注（增量）
    run("声纹", f"{PY} -u {BIN}/speaker_label.py", timeout=7200)
    # 5. 客户统计
    run("客户统计", f"{PY} -u {BIN}/speaker_customers.py")
    # 5.5 处理改名学习的声纹队列
    run("声纹学习", f"{PY} -u {BIN}/voice_learn.py")
    # 6. LLM 精炼（只处理尚无 llm 结果的）
    key=load_llm_key()
    if key:
        run("LLM精炼", f"{PY} -u {BIN}/llm_build2.py", env={"LLM_KEY":key})
    else:
        log("LLM精炼: 跳过（无 LLM_KEY）")
    # 7. 待办重建
    run("待办", f"{PY} -u {BIN}/todos_build.py")
    # 8. 重启服务（让新数据生效）
    run("重启服务", f"bash {BIN}/restart.sh")
    log("=== 每日维护完成 ===")

if __name__=="__main__":
    main()
