#!/usr/bin/env python3
"""录音目录监听：检测新录音并在写完后触发单文件处理。

可选：设置 VA_UI_DUMP_URL（以及 VA_UI_TOKEN 或 VA_UI_TOKEN_FILE）时，
在录音写入瞬间抓取一次前台界面文字，用于辅助判断来电人身份；
默认关闭（不读取任何界面信息）。
"""
import ctypes, json, os, select, shlex, struct, subprocess, sys, time, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import BIN, OUT, LOGS, CALL_DIR, VOIP_DIR, PYTHON

PROBE_OUT = f"{OUT}/probe.jsonl"
DIRS = [CALL_DIR, VOIP_DIR]
UI_DUMP_URL = os.environ.get("VA_UI_DUMP_URL", "")
UI_TOKEN = os.environ.get("VA_UI_TOKEN", "")
if not UI_TOKEN:
    token_file = os.environ.get("VA_UI_TOKEN_FILE", "")
    if token_file and os.path.exists(token_file):
        UI_TOKEN = open(token_file, encoding="utf-8").read().strip()

IN_CREATE, IN_CLOSE_WRITE, IN_MOVED_TO = 0x100, 0x8, 0x80
EVT = {IN_CREATE: "CREATE", IN_CLOSE_WRITE: "CLOSE_WRITE", IN_MOVED_TO: "MOVED_TO"}

libc = ctypes.CDLL("libc.so.6", use_errno=True)


def ui_snapshot():
    """抓取当前前台界面文字（可选功能，未配置时直接跳过）。"""
    if os.environ.get("VA_UI_OFF", "1") != "0" or not UI_DUMP_URL:
        return {"ui_off": True}
    try:
        t0 = time.time()
        url = UI_DUMP_URL
        if UI_TOKEN:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}token={UI_TOKEN}"
        with urllib.request.urlopen(url, timeout=8) as r:
            body = json.loads(r.read().decode())
        txt = body.get("result", "")
        lines = [l for l in txt.split("\n") if l.strip()][:40]
        dur = round(time.time() - t0, 2)
        keep = [l for l in lines if any(k in l for k in ("通话", "联系人", "语音", "视频"))]
        return {"ui_ms": int(dur * 1000), "ui_total_lines": len(lines),
                "ui_key_lines": keep[:12], "ui_head": lines[:8]}
    except Exception as e:
        return {"ui_error": str(e)}


def main():
    for d in DIRS:
        os.makedirs(d, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    fd = libc.inotify_init()
    if fd < 0:
        print("inotify init failed", file=sys.stderr)
        sys.exit(1)
    wds = {}
    for d in DIRS:
        wd = libc.inotify_add_watch(fd, d.encode(), IN_CREATE | IN_CLOSE_WRITE | IN_MOVED_TO)
        wds[wd] = d
        print(f"watch {d} -> {wd}", flush=True)
    print("probe running", flush=True)
    while True:
        r, _, _ = select.select([fd], [], [], 30)
        if not r:
            continue
        data = os.read(fd, 65536)
        i = 0
        while i < len(data):
            wd, mask, cookie, ln = struct.unpack_from("iIII", data, i)
            i += 16
            name = data[i:i + ln].split(b"\0")[0].decode(errors="ignore")
            i += ln
            if not name.endswith(".m4a"):
                continue
            masks = [EVT[m] for m in EVT if mask & m]
            full = os.path.join(wds.get(wd, ""), name)
            rec = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "epoch": round(time.time(), 2),
                   "dir": wds.get(wd, "?"), "file": name, "path": full, "events": masks}
            # 录音写完 -> 延迟 8 秒后启动单文件处理（短驻，nice 19，不抢前台）
            if "CLOSE_WRITE" in masks and os.path.exists(full):
                logf = open(f"{LOGS}/process_one.log", "a")
                subprocess.Popen(
                    ["sh", "-c",
                     f"sleep 8; nice -n 19 {shlex.quote(PYTHON)} -u "
                     f"{shlex.quote(BIN + '/process_one.py')} {shlex.quote(full)}"],
                    stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
                logf.close()
            rec.update(ui_snapshot())
            with open(PROBE_OUT, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"{rec['ts']} {masks} {name} ui={rec.get('ui_ms')}ms keys={len(rec.get('ui_key_lines', []))}",
                  flush=True)


if __name__ == "__main__":
    main()
