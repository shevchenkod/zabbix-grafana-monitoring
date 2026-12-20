# zabbix-grafana-monitoring

A practical kit for watching a mixed estate from one place: Linux and Windows servers, ESXi hosts, websites and
TLS certificates, domain expiry, network devices, and the odd GSM gateway or PBX. Zabbix 7.0 LTS does the
collecting, Grafana 12 shows it, Telegram carries the alerts that matter.

It is based on a setup that runs in production for a small managed-services practice. Names, addresses and
secrets have been replaced with placeholders. The files are reference material and starting points, not a
one-command installer: read them, adapt them, test them on a lab server first.

## What it covers

- Zabbix server and a Zabbix proxy in a separate network, so every agentless check leaves from one source IP
- zabbix-agent2 on Linux and Windows, active-only, one PSK per host
- ESXi / vSphere hosts through the VMware template and a read-only account
- Websites: availability, response, TLS certificate days and chain, domain registration expiry, DNS, ping
- Network devices and other gear: ping, TCP ports, web UI checks, custom checks for devices that have an API
- Grafana dashboards on the Zabbix data source: overview, per-server cards, summary tables, navigation
- Telegram alerts with a readable message, severity-based routing and a watchdog that watches the monitor itself

## Architecture

```mermaid
graph TB
    subgraph CORE["🧭 Monitoring core"]
        ZS["Zabbix server and web"]
        DB[("PostgreSQL")]
        GF["Grafana 12 and Zabbix plugin"]
        ZS --> DB
        GF -->|"API, read-only token"| ZS
    end

    subgraph EDGE["🛰 Proxy network"]
        PX["Zabbix proxy, active, PSK"]
        CK["Checker agent2: SSL, whois, custom scripts"]
        PX --- CK
    end

    subgraph HOSTS["🖥 Servers"]
        LA["Linux agent2, PSK"]
        WA["Windows agent2, PSK"]
    end

    subgraph TARGETS["🌐 Agentless targets"]
        WEB["Websites and certificates"]
        ESX["ESXi / vCenter"]
        NET["Network devices, GSM, PBX"]
    end

    PX -->|"10051, PSK"| ZS
    LA -->|"10051, active, PSK"| PX
    WA -->|"10051, active, PSK"| PX
    PX -.->|"HTTP, ICMP, TCP, SDK"| WEB
    PX -.->|"HTTPS SDK"| ESX
    PX -.->|"ping, TCP, HTTP"| NET

    subgraph ALERTS["📣 Alerts"]
        TG["Telegram"]
        WD["Watchdog, outside Zabbix"]
    end

    ZS -->|"actions by severity and tag"| TG
    WD -.->|"checks server, web, Grafana"| ZS
    WD -->|"direct to Bot API"| TG
```

Why a proxy: customers allow one known IP instead of the monitoring server, the checks keep running (and are
buffered) when the link to the server is down, and the server never needs inbound access to a customer network.

## Components and versions

Target versions:

| Part | Version | Notes |
|---|---|---|
| Zabbix server, web, proxy | 7.0 LTS (proxy pinned 7.0.32) | target, official `alpine-7.0.x` images |
| Zabbix agent2 | 7.0 | target, active only, PSK |
| PostgreSQL | 16 | target, Zabbix database |
| Grafana OSS | 12.x (compose pins 12.4.3) | target |
| Grafana Zabbix app | 6.9.1 | target, pinned in the compose file |
| Telegram | Bot API | built-in Zabbix media type |
| Docker and Compose | current | server and proxy are containers |

These are target versions, the ones the files are written against. A clean-install run on exactly these
versions has not yet been recorded here.

## Repository layout

```text
docs/         install, agents, ESXi, websites, devices, Telegram, Grafana, onboarding checklist
deploy/       compose files, agent installers (Linux, Windows), watchdog, checker scripts
templates/    Telegram message templates (subject and body for problem and recovery)
scripts/      Zabbix API scripts: website template, add a site, disk alert action, Grafana rights
dashboards/   example Grafana dashboards (import with the Zabbix data source)
```

## Quick start

1. Server: copy `deploy/server/env.example` to `.env`, fill it in, `docker compose up -d`. Put a TLS reverse proxy
   with an IP allowlist in front. Details in `docs/install-server-proxy.md`.
2. Proxy: create the PSK, register the proxy in Zabbix, `docker compose up -d --build` in `deploy/proxy`.
3. First server: generate a PSK, run `deploy/agent/install-agent2.sh`, create the host with the same name and the
   PSK identity, link "Linux by Zabbix agent active". See `docs/agent2-psk.md`.
4. Websites: `python scripts/create_website_template.py` once, then `scripts/add_website_host.py` per site.
5. Telegram: create the bot, set up the media type, load `templates/telegram/`, create the two actions.
   See `docs/telegram-alerts.md`.
6. Grafana: provisioning is in `deploy/server/grafana-provisioning`; import the files from `dashboards/`.

The scripts read `ZABBIX_URL` and `ZABBIX_TOKEN` from the environment and never write secrets to disk.

## What a good alert looks like

One message, one problem, enough to decide without opening anything:

```text
🔴 High – shop-example

Site is DOWN: Shop - example.com

🎯 Target: https://example.com/
🖥 Host: Shop - example.com
🚨 Detail: Step "Home" of scenario "Availability" failed: Got response code 502
⚠️ Severity: High
▶️ Started: 2026.01.15 09:42:10
📊 Dashboard: https://grafana.example.com/d/overview

🔗 Incident: https://zabbix.example.com/tr_events.php?triggerid=1234&eventid=5678
```

And when it clears, a short message with start, end and duration. Properties worth keeping:

- the subject names the severity and the host, not a blanket "DOWN" (an expiring certificate is not an outage)
- the detail line carries the real error, taken from the web scenario
- only High and above, plus triggers explicitly tagged `notify=telegram`, reach the chat
- three failed runs in a row before a site is declared down, so one dropped packet does not page anyone

More in `docs/telegram-alerts.md`, including why a VM at 97 percent disk or RAM may be perfectly healthy.

## Screenshots

Example screenshots (overview dashboard, servers table, a server card, websites table, a Telegram alert) will be
added to `docs/screenshots/`.

## Documentation

- [Server and proxy installation](docs/install-server-proxy.md)
- [Agent2 with PSK, Linux and Windows](docs/agent2-psk.md)
- [ESXi and vSphere](docs/esxi.md)
- [Websites, certificates and domains](docs/websites-and-certs.md)
- [Network devices, GSM modules and other gear](docs/network-and-devices.md)
- [Telegram alerts](docs/telegram-alerts.md)
- [Grafana dashboards](docs/grafana-dashboards.md)
- [Onboarding checklist](docs/onboarding-checklist.md)

## Limitations

- The Python scripts and compose files are adapted from working originals but were not re-run after cleaning
  them up. Treat them as reviewed examples and test in a lab.
- Three example dashboards are included. The production dashboards are generated by a much larger script tied
  to one environment, so they are not part of this repository.
- Zabbix 7.0 is assumed throughout. Item and trigger names follow the stock 7.0 templates.

## License

MIT, see [LICENSE](LICENSE).
