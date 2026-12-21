#!/usr/bin/env python3
"""冒烟测试：生成示例数据 -> 启动临时服务 -> 检查核心 API -> 关闭服务。"""
import json, os, socket, subprocess, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def main():
    subprocess.run([PY, os.path.join(ROOT, "scripts", "seed_demo.py")], check=True)
    port = free_port()
    proc = subprocess.Popen([PY, os.path.join(ROOT, "bin", "serve.py"), str(port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(base + "/", timeout=1).read()
                break
            except Exception:
                if proc.poll() is not None:
                    raise SystemExit("服务启动失败")
                time.sleep(0.2)
        else:
            raise SystemExit("服务启动超时")

        status, data = get(base + "/api/data")
        assert status == 200 and data["count"] == 3, data
        assert len(data["people"]) >= 2
        f0 = data["calls"][0]["file"]

        status, tr = get(base + "/api/transcript?file=" + urllib.parse.quote(f0))
        assert status == 200 and len(tr["segments"]) == 2, tr

        status, todos = get(base + "/api/todos?status=pending")
        assert status == 200 and todos["count"] == 3, todos
        tid = todos["items"][0]["id"]
        status, res = post(base + "/api/todos/batch", {"ids": [tid], "action": "done"})
        assert status == 200 and res.get("ok"), res

        status, cust = get(base + "/api/customer?k=" + urllib.parse.quote("示例客户A"))
        assert status == 200 and cust["count"] == 2, cust

        status, person = get(base + "/api/person?name=" + urllib.parse.quote("李四"))
        assert status == 200 and person["count"] == 1, person

        # 修改分段文本后重新抽取待办（规则模式）
        status, fix = post(base + "/api/fix", {"file": f0, "index": 0,
                          "text": "明天上午九点把五箱货发到仓库", "who": "张三"})
        assert status == 200 and fix.get("ok"), fix
        status, rx = post(base + "/api/todos/reextract", {"file": f0, "mode": "rule"})
        assert status == 200 and rx.get("ok") and rx.get("source") == "rule", rx
        assert rx.get("count", 0) >= 1, rx
        assert any("五箱货" in t.get("text", "") for t in rx.get("todos", [])), rx
        status, tr2 = get(base + "/api/transcript?file=" + urllib.parse.quote(f0))
        assert any("五箱货" in t.get("text", "") for t in tr2.get("llm_todos", [])), tr2
        status, todos2 = get(base + "/api/todos?status=")
        assert any("五箱货" in x.get("text", "") for x in todos2["items"]), todos2

        status, page = urllib.request.urlopen(base + "/").status, None
        assert status == 200
        print("SMOKE OK: count=3, todos=3, customer=2, transcript=2 segments, reextract=OK")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
