# Agent2 with PSK

Agents run in active mode only: the agent opens the connection to the proxy and asks for its work. Nothing
listens on the server, so there is no inbound port to open at the customer and no passive check to spoof.
Every host gets its own PSK identity and key, so a leak is one host to rotate.

## Generate a key

```bash
openssl rand -hex 32 > web-01.psk        # 64 hex characters; keep it in your password manager, not in git
```

Identity convention: `psk-<hostname>`. The host name must match the host in Zabbix exactly.

## Firewall

The agent only needs an outbound connection to the proxy.

| Where | Rule |
|---|---|
| Proxy host or cloud firewall | allow TCP 10051 inbound from the server's public IP |
| Server host, if it blocks outbound | allow TCP 10051 outbound to the proxy |
| Agentless targets (sites, devices) | allow the proxy IP for the checks that reach them (HTTP, TCP, ICMP) |
| Only if you ever use passive checks | allow TCP 10050 inbound from the proxy IP |

With a cloud-provider firewall, add rules only, and export the current ruleset to a file before changing it.
With `ufw` on the proxy host:

```bash
sudo ufw allow from 198.51.100.25 to any port 10051 proto tcp comment 'agent web-01'
```

## Linux (Ubuntu, Debian)

```bash
printf '%s\n%s\n' "web-01" "$(cat web-01.psk)" | \
  sudo ZBX_PROXY=203.0.113.10:10051 bash deploy/agent/install-agent2.sh
```

The script adds the Zabbix 7.0 repository, installs `zabbix-agent2`, leaves `Server=` unset (no passive checks,
nothing is accepted from outside), sets `ServerActive=<proxy>` and the host name, and writes
`/etc/zabbix/zabbix_agent2.d/psk.conf` plus the key file with mode 600. The PSK comes over stdin so it never
lands in the process list or shell history. See `deploy/agent/psk.conf.example` for the resulting config.

Docker monitoring needs the `zabbix` user in the `docker` group. That is off by default because the group is
root-equivalent on the host. Pass `--docker-group` only on hosts where you accept that.

Active versus passive. Active (used here): the agent connects out to `ServerActive`, `Server=` stays unset, no
inbound port. Passive: set `Server=<proxy-ip>`, allow TCP 10050 from the proxy, and use the non-active templates.
Choose one per host; active-only is the safer default.

RHEL-family systems: add the Zabbix 7.0 repository for your release and install `zabbix-agent2`, then use the same
configuration files.

## Windows

Download the agent2 MSI (amd64, OpenSSL) from the Zabbix download page, then in an elevated PowerShell:

```powershell
.\deploy\agent\install-agent2.ps1 -HostName "app-01" -Proxy "203.0.113.10:10051" `
  -Psk "<PSK>" -Msi "C:\temp\zabbix_agent2-7.0.x-windows-amd64-openssl.msi"
```

The key file is written next to the agent and restricted to SYSTEM and Administrators. Windows Firewall needs no
inbound rule for active checks. The service is called "Zabbix Agent 2".

## Create the host in Zabbix

| Field | Value |
|---|---|
| Host name | `web-01` (exactly the agent's `Hostname`) |
| Monitored by | Proxy, `proxy-1` |
| Templates | "Linux by Zabbix agent active" or "Windows by Zabbix agent active" |
| Groups | for example `Linux servers`, or `Clients/<name>` |
| Tags | `type=server`, plus `client=<name>` for customer machines |
| Encryption | Connections from host: PSK, identity `psk-web-01`, key from the file |

Docker hosts: the stock "Docker by Zabbix agent 2" template uses passive items. Clone it and change the item
type to Zabbix agent (active), otherwise it stays empty on an active-only agent.

## Verify

```bash
systemctl is-active zabbix-agent2
journalctl -u zabbix-agent2 --since -5min --no-pager | tail -20
zabbix_agent2 -t agent.hostname            # local test, no secret in the key
```

In Zabbix, within a couple of minutes: the "Active agent availability" item turns green and Latest data fills.

Symptoms and fixes:

- `sslv3 alert handshake failure ... SSL alert number 40` means the PSK or identity differs between agent and host
  entry. Re-sync the key file and the host's encryption tab; the identity is case-sensitive.
- "no active checks on server" means the host name does not match any host.
- Do not paste a real secret into `zabbix_agent2 -t 'key[...]'`: the full key, parameters included, is echoed.
- A key piped from Windows may carry a trailing carriage return; the installer strips it. Check the length on the
  target (`wc -c` should show the key plus one newline).

## Rotating a key

Generate a new key, write it to the host, update the Encryption tab, restart the agent. The host is unmonitored
for under a minute. Do one host first.
