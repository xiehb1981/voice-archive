#!/bin/bash
# 重启本地 PWA 服务（VA_ROOT / VA_PYTHON / VA_PORT 可覆盖默认值）
set -u
R="${VA_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
PY="${VA_PYTHON:-$(command -v python3)}"
PORT="${VA_PORT:-8090}"
mkdir -p "$R/logs" "$R/out"

for p in /proc/[0-9]*/cmdline; do
  pid=${p#/proc/}; pid=${pid%/cmdline}
  [ "$pid" = "$$" ] && continue
  c=$(tr '\0' ' ' < "$p" 2>/dev/null) || continue
  case "$c" in
    *"serve.py $PORT"*) kill -9 "$pid" 2>/dev/null ;;
  esac
done
sleep 1
cd "$R" || exit 1
if command -v setsid >/dev/null 2>&1; then
  setsid "$PY" -u bin/serve.py "$PORT" < /dev/null > "$R/logs/serve.log" 2>&1 &
else
  nohup "$PY" -u bin/serve.py "$PORT" < /dev/null > "$R/logs/serve.log" 2>&1 &
fi
echo $! > "$R/out/serve.pid"
sleep 2
curl -s -m 5 -o /dev/null -w "serve:%{http_code}\n" "http://127.0.0.1:$PORT/"
