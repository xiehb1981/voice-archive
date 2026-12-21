#!/usr/bin/env python3
"""voice-archive 本地服务：PWA 静态页 + 数据 API + 原始音频流

启动: python bin/serve.py [port]
访问: http://127.0.0.1:8090
"""
import json, os, re, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import ROOT, PWA, OUT, REC, audio_kind
from fix_engine import learn, add, active_for
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("VA_PORT", "8090"))

LLM_DATA = {}
_LLM_MTIME = None
def load_llm():
    global LLM_DATA, _LLM_MTIME
    fp = f"{OUT}/llm_all.jsonl"
    mtime = os.path.getmtime(fp) if os.path.exists(fp) else 0
    if LLM_DATA and _LLM_MTIME == mtime:
        return LLM_DATA
    data = {}
    if os.path.exists(fp):
        for line in open(fp, encoding="utf-8"):
            try:
                r = json.loads(line)
                data[r["file"]] = r
            except Exception:
                pass
    LLM_DATA.clear()
    LLM_DATA.update(data)
    _LLM_MTIME = mtime
    return LLM_DATA

TODO_STATE = {}

def load_todo_state():
    global TODO_STATE
    fp = f"{OUT}/todo_state.json"
    if os.path.exists(fp):
        try:
            return json.load(open(fp, encoding="utf-8"))
        except Exception:
            return {}
    return {}

def todo_id(file, i):
    import hashlib
    return hashlib.sha1(f"{file}#{i}".encode()).hexdigest()[:12]

def filtered_todos(file, todos):
    """按状态过滤：删除的不返回，完成标记 done"""
    st = load_todo_state()
    out = []
    for i, t in enumerate(todos or []):
        tid = todo_id(file, i)
        s_ = st.get(tid, "pending")
        if s_ == "deleted":
            continue
        item = dict(t)
        item["id"] = tid
        item["status"] = s_
        out.append(item)
    return out

VOIP_NAMES = {}
def load_voip_names():
    global VOIP_NAMES
    if VOIP_NAMES: return VOIP_NAMES
    fp = f"{OUT}/voip_names.json"
    if os.path.exists(fp):
        try: VOIP_NAMES = json.load(open(fp, encoding="utf-8"))
        except Exception: pass
    return VOIP_NAMES

CONTACTS = {}
def load_contacts():
    global CONTACTS
    if CONTACTS: return CONTACTS
    fp = f"{OUT}/contacts_map.json"
    if os.path.exists(fp):
        try: CONTACTS = json.load(open(fp, encoding="utf-8"))
        except Exception: pass
    return CONTACTS

STOP_WORDS = set("那个 这个 一下 好好 不是 就是 然后 我们 你们 他们 什么 怎么 知道 时候 这样 那样 这里 那里 没有 可以 应该 现在 一个 对呀 是的 好吧 行吧 我知道了 没问题 怎么办 有没有 是不是".split())

MIME = {".html": "text/html; charset=utf-8", ".js": "application/javascript",
        ".json": "application/json; charset=utf-8", ".webmanifest": "application/manifest+json",
        ".svg": "image/svg+xml", ".png": "image/png", ".css": "text/css; charset=utf-8",
        ".m4a": "audio/mp4"}


OVR_FILE = f"{OUT}/overrides.json"

def load_overrides():
    if os.path.exists(OVR_FILE):
        try:
            return json.load(open(OVR_FILE, encoding="utf-8"))
        except Exception:
            return {}
    return {}

MENTIONS = {}
CUSTOMERS = {}

def load_mentions():
    global MENTIONS, CUSTOMERS
    if MENTIONS:
        return MENTIONS
    fp = f"{OUT}/customer_mentions.json"
    if os.path.exists(fp):
        for h in json.load(open(fp, encoding="utf-8")):
            MENTIONS[h["file"]] = [m.split("|")[0] for m in h.get("matches", [])]
    cp = f"{OUT}/customers.json"
    if os.path.exists(cp):
        for c in json.load(open(cp, encoding="utf-8")):
            CUSTOMERS[c["name"]] = c.get("code", "")
    return MENTIONS

LABELS = {}

def load_labels():
    global LABELS
    if LABELS:
        return LABELS
    fp = f"{OUT}/labels.jsonl"
    if os.path.exists(fp):
        for line in open(fp, encoding="utf-8"):
            try:
                r = json.loads(line)
                LABELS[r["file"]] = r.get("segments", [])
            except Exception:
                pass
    return LABELS

def load_index():
    rows = []
    p = f"{OUT}/fixed.jsonl"
    if not os.path.exists(p):
        p = f"{OUT}/enriched.jsonl"
    if not os.path.exists(p):
        p = f"{OUT}/index.jsonl"
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    ovr = load_overrides()
    for r in rows:
        if r.get("text_fixed"):
            r["text"] = r["text_fixed"]
        # 有分段修改时，重新拼接 text（列表预览同步）
        seg_ov = ovr.get(r["file"], {}).get("seg_text", {})
        if seg_ov:
            base = os.path.basename(r["file"])
            kind = audio_kind(r["file"])
            tf = f"{OUT}/transcripts/{kind}_{base}.json"
            if os.path.exists(tf):
                try:
                    segs = json.load(open(tf, encoding="utf-8")).get("segments", [])
                    for k, v in seg_ov.items():
                        i = int(k)
                        if i < len(segs): segs[i]["text"] = v
                    r["text"] = "".join(x["text"] for x in segs)
                except Exception:
                    pass
        vn = load_voip_names()
        if not r["meta"].get("who") and r["file"] in vn:
            r["meta"]["who"] = vn[r["file"]]
            r["meta"]["who_from"] = "声纹"
        cm = load_contacts()
        w = r["meta"].get("who", "")
        if w in cm:
            r["meta"]["who_raw"] = w
            r["meta"]["who"] = cm[w]
        if r.get("l1", {}).get("todos"):
            r["l1"]["todos"] = filtered_todos(r["file"], r["l1"]["todos"])
    ovr = load_overrides()
    for r in rows:
        o = ovr.get(r["file"])
        if o:
            for k, v in o.items():
                if k in ("todos", "keywords", "amounts", "dates"):
                    r.setdefault("l1", {})[k] = v
                else:
                    r[k] = v
    return rows


def people_stats(rows):
    agg = {}
    for r in rows:
        m = r["meta"]
        w = m.get("who") or "未知"
        k = (m["kind"], w)
        a = agg.setdefault(k, {"kind": m["kind"], "who": w, "count": 0, "seconds": 0,
                               "last": "", "files": []})
        a["count"] += 1
        a["seconds"] += r.get("dur", 0)
        ts = f"{m['date']} {m['time']}"
        if ts > a["last"]:
            a["last"] = ts
        a["files"].append(r["file"])
    out = list(agg.values())
    for a in out:
        a["minutes"] = round(a["seconds"] / 60, 1)
        del a["seconds"]
    out.sort(key=lambda x: -x["count"])
    return out


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        ln = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(ln) or b"{}")
        except Exception:
            return self._send(400, '{"error":"bad json"}')
        if u.path == "/api/rename":
            f = body.get("file"); name = (body.get("name") or "").strip()
            if not f or not name:
                return self._send(400, '{"error":"missing file or name"}')
            is_voip = audio_kind(f) == "voip"
            if is_voip:
                vn = load_voip_names()
                vn[f] = name
                json.dump(vn, open(f"{OUT}/voip_names.json", "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
                VOIP_NAMES.clear()
            else:
                cm = load_contacts()
                base = os.path.basename(f)
                num = base.replace("通话 ", "").split("_")[0]
                cm[num] = name
                json.dump(cm, open(f"{OUT}/contacts_map.json", "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
                CONTACTS.clear()
            # 记录待学习（后台由 daily 处理，不阻塞请求）
            learn_f = f"{OUT}/voice_learn_queue.jsonl"
            if is_voip:
                with open(learn_f, "a", encoding="utf-8") as fp:
                    fp.write(json.dumps({"file": f, "name": name}, ensure_ascii=False) + "\n")
            return self._send(200, json.dumps({"ok": True, "name": name}, ensure_ascii=False))

        if u.path == "/api/fix":
            f = body.get("file"); idx = body.get("index"); newt = body.get("text","")
            who = body.get("who","")
            base = os.path.basename(f or "")
            kind = audio_kind(f or "")
            tf = f"{OUT}/transcripts/{kind}_{base}.json"
            if not os.path.exists(tf):
                return self._send(404, '{"error":"transcript not found"}')
            full = json.load(open(tf, encoding="utf-8"))
            segs = full.get("segments", [])
            if idx is None or idx >= len(segs):
                return self._send(400, '{"error":"bad index"}')
            old = segs[idx]["text"]
            rules = learn(old, newt, who)
            added = add(rules, who)
            # 记住修改后的文本（overrides）—— 修复：确保写回
            ovr = load_overrides()
            entry = ovr.setdefault(f, {})
            fixed = entry.setdefault("seg_text", {})
            fixed[str(idx)] = newt
            json.dump(ovr, open(OVR_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            # 所有修改都记一条流水（含未成规则的低置信修改，供人工核对）
            with open(f"{OUT}/fixes_log.jsonl", "a", encoding="utf-8") as fp:
                fp.write(json.dumps({"file": f, "index": idx, "old": old, "new": newt,
                                     "who": who, "rules": rules,
                                     "ts": time.strftime("%Y-%m-%d %H:%M:%S")},
                                    ensure_ascii=False) + "\n")
            return self._send(200, json.dumps({"ok": True, "rules": added, "who": who},
                                             ensure_ascii=False))

        if u.path == "/api/todos/batch":
            ids = body.get("ids") or []
            action = body.get("action")
            if action not in ("done", "deleted", "pending"):
                return self._send(400, '{"error":"bad action"}')
            stf = f"{OUT}/todo_state.json"
            state = json.load(open(stf, encoding="utf-8")) if os.path.exists(stf) else {}
            for i in ids:
                state[i] = action
            json.dump(state, open(stf, "w", encoding="utf-8"), ensure_ascii=False)
            items = json.load(open(f"{OUT}/todos.json", encoding="utf-8"))
            for x in items:
                if x["id"] in state:
                    x["status"] = state[x["id"]]
            json.dump(items, open(f"{OUT}/todos.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            return self._send(200, json.dumps({"ok": True, "updated": len(ids)}))

        if u.path == "/api/todos/reextract":
            f = body.get("file"); mode = (body.get("mode") or "auto").lower()
            if not f:
                return self._send(400, '{"error":"missing file"}')
            if mode not in ("auto", "rule", "llm"):
                return self._send(400, '{"error":"bad mode"}')
            try:
                from todo_extract import reextract_one
                res = reextract_one(f, mode=mode, rebuild=True)
                LLM_DATA.clear()
                return self._send(200, json.dumps(res, ensure_ascii=False))
            except Exception as e:
                return self._send(500, json.dumps({"ok": False, "error": str(e)},
                                                 ensure_ascii=False))

        if u.path == "/api/override":
            f = body.get("file")
            if not f:
                return self._send(400, '{"error":"missing file"}')
            ovr = load_overrides()
            rec = ovr.setdefault(f, {})
            for k in ("todos", "keywords", "amounts", "dates"):
                if k in body:
                    rec[k] = body[k]
            json.dump(ovr, open(OVR_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            return self._send(200, '{"ok":true}')
        return self._send(404, '{"error":"not found"}')

    def do_HEAD(self):
        """支持 HEAD 探测（部分播放器先发 HEAD）"""
        u = urllib.parse.urlparse(self.path)
        path = u.path
        if path.startswith("/audio/"):
            rel = urllib.parse.unquote(path[len("/audio/"):])
            full = os.path.realpath(os.path.join(REC, rel))
            if not full.startswith(os.path.realpath(REC)) or not os.path.isfile(full):
                self.send_response(404); self.end_headers(); return
            size = os.path.getsize(full)
            self.send_response(200)
            self.send_header("Content-Type", "audio/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        path, q = u.path, urllib.parse.parse_qs(u.query)

        if path == "/api/data":
            rows = load_index()
            payload = {
                "count": len(rows),
                "total_sec": round(sum(r.get("dur", 0) for r in rows)),
                "people": people_stats(rows),
                "calls": [{
                    "file": r["file"], "kind": r["meta"]["kind"], "who": r["meta"]["who"],
                    "date": r["meta"]["date"], "time": r["meta"]["time"],
                    "dur": r.get("dur", 0), "text": r.get("text", ""),
                    "l1": r.get("l1", {}),
                    "customers": load_mentions().get(r["file"], []),
                    "summary": (load_llm().get(r["file"], {}) or {}).get("summary", ""),
                } for r in rows],
            }
            return self._send(200, json.dumps(payload, ensure_ascii=False))

        if path == "/api/transcript":
            f = (q.get("file") or [""])[0]
            meta = None
            for r in load_index():
                if r["file"] == f:
                    meta = r
                    break
            if not meta:
                return self._send(404, '{"error":"not found"}')
            # 从 transcripts 目录读完整的 segments
            base = os.path.basename(f)
            kind = audio_kind(f)
            tf = f"{OUT}/transcripts/{kind}_{base}.json"
            if os.path.exists(tf):
                try:
                    full = json.load(open(tf, encoding="utf-8"))
                    meta["segments"] = full.get("segments", [])
                except Exception:
                    pass
            labs = load_labels().get(f, [])
            for seg in meta.get("segments", []):
                best, best_ov = None, 0
                for lb in labs:
                    a0, a1 = seg["start"], seg["end"]
                    b0, b1 = lb["start"], lb["start"] + lb["dur"]
                    ov = min(a1, b1) - max(a0, b0)
                    if ov > best_ov:
                        best_ov, best = ov, lb
                if best:
                    seg["speaker"] = best["label"]
                    seg["score"] = best["score"]
            ov = load_overrides().get(f, {}).get("seg_text", {})
            for k, v in ov.items():
                try: meta["segments"][int(k)]["text"] = v
                except Exception: pass
            lm = load_llm().get(f, {})
            if lm:
                meta["summary"] = lm.get("summary", "")
                meta["llm_fixes"] = lm.get("fixes", [])
                meta["llm_todos"] = lm.get("todos", [])
            return self._send(200, json.dumps(meta, ensure_ascii=False))

        if path == "/api/customer":
            k = (q.get("k") or [""])[0]
            rows = load_index()
            hits = [{
                "file": r["file"], "kind": r["meta"]["kind"], "who": r["meta"]["who"],
                "date": r["meta"]["date"], "time": r["meta"]["time"],
                "dur": r.get("dur", 0), "text": r.get("text", ""),
            } for r in rows if k and k in load_mentions().get(r["file"], [])]
            hits.sort(key=lambda x: (x["date"] + x["time"]), reverse=True)
            return self._send(200, json.dumps({"keyword": k, "count": len(hits), "items": hits},
                                             ensure_ascii=False))

        if path == "/api/todos":
            items = json.load(open(f"{OUT}/todos.json", encoding="utf-8")) if os.path.exists(f"{OUT}/todos.json") else []
            who = (q.get("who") or [""])[0]
            st = (q.get("status") or [""])[0]
            if who:
                items = [x for x in items if x["who"] == who]
            if st:
                items = [x for x in items if x["status"] == st]
            people = sorted({x["who"] for x in items})
            return self._send(200, json.dumps({"count": len(items), "items": items, "people": people},
                                             ensure_ascii=False))

        if path == "/api/person":
            name = (q.get("name") or [""])[0]
            rows = [r for r in load_index() if r["meta"]["who"] == name]
            rows.sort(key=lambda r: (r["meta"]["date"] + r["meta"]["time"]), reverse=True)
            labs = load_labels()
            todos, kw = [], {}
            for r in rows:
                for t in r.get("l1", {}).get("todos", []):
                    if t.get("status") == "deleted":
                        continue
                    todos.append({"text": t["text"], "file": r["file"],
                                  "date": r["meta"]["date"], "time": r["meta"]["time"]})
                for k in r.get("l1", {}).get("keywords", []):
                    if k not in STOP_WORDS:
                        kw[k] = kw.get(k, 0) + 1
            me_sec = sum(labs.get(r["file"], {}).get("", []) and sum(
                x["dur"] for x in labs.get(r["file"], []) if x["label"] == "me") or 0 for r in rows)                 if False else sum(sum(x["dur"] for x in labs.get(r["file"], []) if x["label"] == "me") for r in rows)
            payload = {
                "name": name, "count": len(rows),
                "total_sec": round(sum(r.get("dur", 0) for r in rows)),
                "me_sec": round(me_sec),
                "first": (rows[-1]["meta"]["date"] if rows else ""),
                "last": (rows[0]["meta"]["date"] if rows else ""),
                "todos": todos[:30], "todo_count": len(todos),
                "keywords": sorted(kw.items(), key=lambda x: -x[1])[:20],
                "calls": [{"file": r["file"], "kind": r["meta"]["kind"],
                           "date": r["meta"]["date"], "time": r["meta"]["time"],
                           "dur": r.get("dur", 0), "text": r.get("text", "")[:200]} for r in rows[:20]],
            }
            return self._send(200, json.dumps(payload, ensure_ascii=False))

        if path == "/api/keyword":
            k = (q.get("k") or [""])[0]
            rows = load_index()
            hits = [{
                "file": r["file"], "kind": r["meta"]["kind"], "who": r["meta"]["who"],
                "date": r["meta"]["date"], "time": r["meta"]["time"],
                "dur": r.get("dur", 0), "text": r.get("text", ""),
            } for r in rows if k and k in r.get("l1", {}).get("keywords", [])]
            hits.sort(key=lambda x: (x["date"] + x["time"]), reverse=True)
            return self._send(200, json.dumps({"keyword": k, "count": len(hits), "items": hits},
                                             ensure_ascii=False))

        if path.startswith("/audio/"):
            rel = urllib.parse.unquote(path[len("/audio/"):])
            full = os.path.realpath(os.path.join(REC, rel))
            if not full.startswith(os.path.realpath(REC)) or not os.path.isfile(full):
                return self._send(404, "not found", "text/plain")
            size = os.path.getsize(full)
            rng = self.headers.get("Range")
            start, end = 0, size - 1
            code = 200
            if rng:
                m = re.match(r"bytes=(\d*)-(\d*)", rng)
                if m:
                    if m.group(1):
                        start = int(m.group(1))
                    if m.group(2):
                        end = int(m.group(2))
                    code = 206
            end = min(end, size - 1)
            self.send_response(code)
            self.send_header("Content-Type", "audio/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            if code == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            with open(full, "rb") as f:
                f.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = f.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            return

        # 静态
        rel = path.lstrip("/") or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        full = os.path.realpath(os.path.join(PWA, rel))
        if not full.startswith(os.path.realpath(PWA)) or not os.path.isfile(full):
            return self._send(404, "not found", "text/plain")
        ext = os.path.splitext(full)[1]
        with open(full, "rb") as f:
            data = f.read()
        self._send(200, data, MIME.get(ext, "application/octet-stream"),
                   {"Service-Worker-Allowed": "/"})


if __name__ == "__main__":
    os.makedirs(PWA, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"voice-archive serving on http://127.0.0.1:{PORT}", flush=True)
    srv.serve_forever()
