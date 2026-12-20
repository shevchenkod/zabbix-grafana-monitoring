#!/bin/bash
# Watches the monitoring stack from OUTSIDE (run it on the proxy host or any other box).
# When Zabbix itself is down nothing inside Zabbix can alert, so this script talks to Telegram directly.
# Install: /usr/local/bin/watchdog.sh, cron every 5 minutes, secrets in /etc/watchdog.env (chmod 600):
#   TG_TOKEN=<TELEGRAM_BOT_TOKEN>
#   TG_CHAT=<CHAT_ID>
set -u
source /etc/watchdog.env
STATE_DIR=/var/lib/watchdog; mkdir -p "$STATE_DIR"
REPEAT_MIN=60      # re-alert while still failing
FAILS_NEEDED=2     # consecutive failed runs before alerting (5-10 minutes)

ZBX_URL=https://zabbix.example.com/
GRAF_URL=https://grafana.example.com/api/health
ZBX_HOST=203.0.113.20; ZBX_TRAPPER=10051

problems=()
body=$(curl -s --max-time 20 -w '\n%{http_code}' "$ZBX_URL" 2>/dev/null); code=${body##*$'\n'}
if [ "$code" != "200" ]; then problems+=("Zabbix web: HTTP ${code:-no answer}")
elif grep -qi "database error" <<<"$body"; then problems+=("Zabbix web: database error (PostgreSQL down or disk full?)"); fi
timeout 10 bash -c "</dev/tcp/$ZBX_HOST/$ZBX_TRAPPER" 2>/dev/null || problems+=("Zabbix server: port $ZBX_TRAPPER closed")
g=$(curl -s --max-time 20 "$GRAF_URL" 2>/dev/null)
grep -q '"database": *"ok"' <<<"$g" || problems+=("Grafana: /api/health not ok")

send() {
  curl -s --max-time 20 -o /dev/null "https://api.telegram.org/bot${TG_TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${TG_CHAT}" --data-urlencode "text=$1" || true
}
now=$(date +%s); fails=$(cat "$STATE_DIR/fails" 2>/dev/null || echo 0)
last=$(cat "$STATE_DIR/last_alert" 2>/dev/null || echo 0); alerted=$(cat "$STATE_DIR/alerted" 2>/dev/null || echo 0)

if [ ${#problems[@]} -gt 0 ]; then
  fails=$((fails+1)); echo "$fails" > "$STATE_DIR/fails"
  if [ "$fails" -ge "$FAILS_NEEDED" ] && { [ "$alerted" = 0 ] || [ $((now-last)) -ge $((REPEAT_MIN*60)) ]; }; then
    send "🔴 WATCHDOG: monitoring stack is DOWN
$(printf '• %s\n' "${problems[@]}")
Zabbix alerts are NOT working until this is fixed.
Checked $(date -u '+%F %H:%M UTC')"
    echo "$now" > "$STATE_DIR/last_alert"; echo 1 > "$STATE_DIR/alerted"
  fi
else
  if [ "$alerted" = 1 ]; then
    send "🟢 WATCHDOG: monitoring stack is UP again - $(date -u '+%F %H:%M UTC')"
  fi
  echo 0 > "$STATE_DIR/fails"; echo 0 > "$STATE_DIR/alerted"
fi
