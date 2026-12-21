#!/bin/bash
# 补跑：把 done.tsv 之后积压的录音转写 + 规则/术语/待办，然后重启守护进程
set -u
R="${VA_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
PY="${VA_PYTHON:-$(command -v python3)}"
L="$R/logs/catchup.log"
mkdir -p "$R/logs" "$R/out"
exec 9>/tmp/va_catchup.lock
flock -n 9 || { echo "already running"; exit 0; }

echo "[$(date '+%F %T')] catchup start" >> "$L"
"$PY" -u "$R/bin/bulk.py" --threads 2 >> "$L" 2>&1
echo "[$(date '+%F %T')] bulk rc=$?" >> "$L"
"$PY" -u "$R/bin/rules.py" >> "$L" 2>&1
echo "[$(date '+%F %T')] rules rc=$?" >> "$L"
"$PY" -u "$R/bin/apply_fixes.py" >> "$L" 2>&1
echo "[$(date '+%F %T')] fixes rc=$?" >> "$L"
"$PY" -u "$R/bin/todos_build.py" >> "$L" 2>&1
echo "[$(date '+%F %T')] todos rc=$?" >> "$L"

# 用当前版本重启守护进程
for p in /proc/[0-9]*; do
  pid=${p#/proc/}
  [ "$pid" = "$$" ] && continue
  c=$(tr '\0' ' ' < "$p/cmdline" 2>/dev/null)
  case "$c" in *daily_daemon.sh*) kill -9 "$pid" 2>/dev/null ;; esac
done
ENV_FILE="${VA_LLM_ENV:-$R/.env}"
if [ -z "${LLM_KEY:-}" ] && [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090
  . "$ENV_FILE"
fi
cd "$R" || exit 1
if command -v setsid >/dev/null 2>&1; then
  LLM_KEY="${LLM_KEY:-}" setsid nohup bash bin/daily_daemon.sh > logs/daemon.log 2>&1 &
else
  LLM_KEY="${LLM_KEY:-}" nohup bash bin/daily_daemon.sh > logs/daemon.log 2>&1 &
fi
sleep 2
echo "[$(date '+%F %T')] daemon restarted pids=$(pgrep -f daily_daemon.sh | tr '\n' ' ')" >> "$L"
echo "[$(date '+%F %T')] catchup done" >> "$L"
