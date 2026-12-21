#!/bin/bash
# 分级维护：
#   - 每小时：增量转写 + 规则 + 术语 + 待办
#   - 每天 03 点：声纹 + LLM 精炼 + 客户统计
set -u
R="${VA_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
PY="${VA_PYTHON:-$(command -v python3)}"
HOUR=${FULL_HOUR:-03}
ENV_FILE="${VA_LLM_ENV:-$R/.env}"
mkdir -p "$R/logs" "$R/out"

if [ -z "${LLM_KEY:-}" ] && [ -f "$ENV_FILE" ]; then
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  export LLM_KEY
fi

while true; do
  NOW_H=$(date +%H)
  NOW_M=$(date +%M)
  DAY=$(date +%Y%m%d)

  # 每小时增量（整点过后 5 分钟）
  STAMP_H="/tmp/va_hourly_${DAY}_${NOW_H}"
  if [ "$NOW_M" -ge 5 ] && [ "$NOW_M" -lt 15 ] && [ ! -f "$STAMP_H" ]; then
    "$PY" -u "$R/bin/bulk.py" --threads 2 >> "$R/logs/hourly.log" 2>&1
    "$PY" -u "$R/bin/rules.py" >> "$R/logs/hourly.log" 2>&1
    "$PY" -u "$R/bin/apply_fixes.py" >> "$R/logs/hourly.log" 2>&1
    "$PY" -u "$R/bin/todos_build.py" >> "$R/logs/hourly.log" 2>&1
    touch "$STAMP_H"
    echo "[$(date '+%F %T')] hourly done" >> "$R/logs/hourly.log"
  fi

  # 每日完整维护
  STAMP_D="/tmp/va_daily_done_${DAY}"
  if [ "$NOW_H" = "$HOUR" ] && [ ! -f "$STAMP_D" ]; then
    export LLM_KEY="${LLM_KEY:-}"
    "$PY" -u "$R/bin/daily.py" >> "$R/logs/daemon.out" 2>&1
    touch "$STAMP_D"
  fi

  sleep 240
done
