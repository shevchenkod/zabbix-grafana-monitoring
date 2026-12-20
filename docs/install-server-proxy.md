# Server and proxy installation

Two hosts are enough: one for the server, web UI and Grafana, one in the network the checks should come from
for the proxy. Both run Docker. Sizes below are for a few hundred hosts; ESXi discovery adds many items.

## 1. Server host

Open ports: 443 on the reverse proxy (restricted, see below), 10051 only from the proxy host, 22 from admin IPs.

```bash
cd deploy/server
cp env.example .env && chmod 600 .env       # fill in the passwords
docker compose up -d
docker compose ps
```

Put a TLS terminator in front of `zabbix-web:8080` and `grafana:3000` (Caddy, nginx or Traefik). Do not expose
the Zabbix frontend to the world: allow admin IPs and, if you work from a phone, client certificates (mTLS).
Both UIs hold your whole infrastructure map.

First login: user `Admin`, the default password is documented by Zabbix. Change it immediately, then create a
named admin user for yourself and an API token for automation (Users, API tokens).

## 2. Retention and disk

The database is what fills the disk, usually faster than expected. About 1 GB of history per day for 37 thousand
items was seen in practice. Set Administration, Housekeeping, override item history period, to a short value:

| Setting | Value |
|---|---|
| History storage period | 7 days |
| Trend storage period | 180 days |

Trends keep the graphs for months. Be aware that PostgreSQL does not give space back on DELETE, so a database that
has already filled the disk needs a copy-truncate-reload (or `VACUUM FULL` with enough free space). Cheaper to set
retention on day one and to alert on disk space of the monitoring host itself (see the watchdog below).

Keep Docker logs bounded (the compose file sets `max-size`) and journald at a few hundred MB.

## 3. Proxy host

The proxy runs in the network the checks must originate from. Customers who restrict access allow this one IP.

The container runs as the unprivileged `zabbix` user. Give its group read access to the key and keep everyone
else out. In the official Alpine images that user is uid 1997, gid 1995; confirm with
`docker run --rm --entrypoint id zabbix/zabbix-proxy-sqlite3:alpine-7.0.32`.

```bash
cd deploy/proxy
mkdir -p enc
openssl rand -hex 32 > enc/proxy.psk
sudo chown -R root:1995 enc            # group = the container's zabbix group
sudo chmod 750 enc && sudo chmod 640 enc/proxy.psk
```

In Zabbix: Administration, Proxies, Create proxy.

| Field | Value |
|---|---|
| Proxy name | `proxy-1` (same as `ZBX_HOSTNAME`) |
| Proxy mode | Active |
| Encryption | PSK, identity `proxy-1`, value from `enc/proxy.psk` |

Edit `docker-compose.yml` (`ZBX_SERVER_HOST`, names), then:

```bash
docker compose up -d --build
docker logs zabbix-proxy 2>&1 | grep -iE "error|cannot|failed|received configuration" | tail
```

"Received configuration data" means the PSK and name match. In the UI the proxy shows a recent "Last seen".

Notes from running this for a while:

- `ZBX_CACHESIZE` too small shows up as the proxy restarting about every five minutes. 128M is a safe start.
- ESXi and vCenter checks need `ZBX_STARTVMWARECOLLECTORS` of at least 1 on the proxy that monitors them.
- The checker container (agent2 with whois, curl and jq) runs the custom scripts: certificate data, domain expiry.
  Hosts that use them get an agent interface with DNS name `zabbix-agent2`, port 10050.

Firewall of the proxy host: 10051 from your server and agent IPs only, nothing else inbound except SSH.

## 4. Watch the monitor itself

If Zabbix dies, Zabbix cannot tell you. Two layers:

1. A trigger on the proxy, evaluated by the server: "proxy last seen" older than 600 seconds. It fires when the
   proxy host dies, and routes to Telegram through a normal action.
2. `deploy/watchdog/watchdog.sh` on the proxy host (or any other box), by cron every five minutes. It checks the
   web UI (and the string "database error"), TCP 10051 and Grafana `/api/health`, and sends to Telegram directly.
   Two failed runs before it speaks, a repeat each hour, a green message on recovery.

One important disk lesson: when PostgreSQL cannot write, the Zabbix page shows "Database error", Grafana shows
"No data" everywhere, and Grafana's own `/api/health` may still say ok. Do not trust it alone.

## 5. Backups

A daily config-only dump is cheap and enough to rebuild the setup (history is disposable):

```bash
docker compose exec -T postgres pg_dump -U zabbix -Fc \
  --exclude-table-data='history*' --exclude-table-data='trends*' zabbix > /var/backups/zabbix/zabbix-config.dump
```

Write dumps outside this repository (the example uses `/var/backups/zabbix`). A dump holds host names, macros and
secrets stored in the database. The `.gitignore` blocks `*.dump`, `*.sql` and common backup names as a second line
of defence, not as a plan.

Add the Grafana volume and the compose directory, encrypt, copy off the host, keep a week locally and a month
remotely. Prove the backup by restoring it into a scratch database and comparing the host and item counts.

## 6. Next

[Agents with PSK](agent2-psk.md), then the checklist in [onboarding-checklist.md](onboarding-checklist.md).
