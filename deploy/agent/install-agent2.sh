#!/bin/bash
# Install Zabbix agent2 7.0 on Ubuntu/Debian as an ACTIVE-ONLY agent with PSK encryption.
# stdin, line 1 = Hostname (must match the host name in Zabbix), line 2 = PSK (hex).
# The PSK is read from stdin so it never appears in the process list or shell history.
#   printf '%s\n%s\n' "web-01" "$(cat web-01.psk)" | sudo ZBX_PROXY=203.0.113.10:10051 bash install-agent2.sh
set -euo pipefail
: "${ZBX_PROXY:?set ZBX_PROXY=<proxy-ip>:10051}"
read -r HN; read -r PSK
HN=${HN%$'\r'}; PSK=${PSK%$'\r'}                # strip CR if the input came from Windows
[ -n "$HN" ] && [ "${#PSK}" -ge 32 ] || { echo "need hostname and a PSK of at least 32 hex chars" >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive
. /etc/os-release

if ! dpkg -l zabbix-agent2 2>/dev/null | grep -q '^ii'; then
  for V in "$VERSION_ID" "24.04"; do
    U="https://repo.zabbix.com/zabbix/7.0/${ID}/pool/main/z/zabbix-release/zabbix-release_latest_7.0+${ID}${V}_all.deb"
    if curl -fsSL -o /tmp/zbx-release.deb "$U"; then echo "repo: ${ID} ${V}"; break; fi
  done
  dpkg -i /tmp/zbx-release.deb >/dev/null && rm -f /tmp/zbx-release.deb
  apt-get update -qq
  apt-get install -y -qq zabbix-agent2
fi

C=/etc/zabbix/zabbix_agent2.conf
cp -n "$C" "$C.orig"
# Server=127.0.0.1 disables passive checks; the agent only talks out to ServerActive
sed -i -E "s|^Server=.*|Server=127.0.0.1|; s|^ServerActive=.*|ServerActive=${ZBX_PROXY}|; s|^Hostname=.*|Hostname=${HN}|" "$C"

umask 077
printf '%s\n' "$PSK" > /etc/zabbix/agent.psk
unset PSK
chown zabbix:zabbix /etc/zabbix/agent.psk
chmod 600 /etc/zabbix/agent.psk
umask 022

cat > /etc/zabbix/zabbix_agent2.d/psk.conf <<EOF
TLSConnect=psk
TLSAccept=psk
TLSPSKIdentity=psk-${HN}
TLSPSKFile=/etc/zabbix/agent.psk
EOF

# Docker monitoring needs access to the socket
command -v docker >/dev/null && usermod -aG docker zabbix || true

systemctl enable zabbix-agent2 >/dev/null 2>&1
systemctl restart zabbix-agent2
sleep 3
echo "$(hostname): agent2 $(zabbix_agent2 -V | head -1 | awk '{print $NF}') $(systemctl is-active zabbix-agent2) | Hostname=${HN}"
journalctl -u zabbix-agent2 --since -1min --no-pager | grep -iE "error|cannot|failed" | tail -3 | cut -c1-160 || true
