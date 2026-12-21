<div align="center">

# 📡 Zabbix + Grafana Monitoring

**Distributed monitoring for mixed infrastructure, with encrypted agents and Telegram alerts that are worth reading.**

![Zabbix](https://img.shields.io/badge/Zabbix-7.0_LTS-D40000?style=for-the-badge&logo=zabbix&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-12-F46800?style=for-the-badge&logo=grafana&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?style=for-the-badge&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Telegram](https://img.shields.io/badge/Alerts-Telegram-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)
[![CI](https://img.shields.io/github/actions/workflow/status/shevchenkod/zabbix-grafana-monitoring/ci.yml?branch=main&style=for-the-badge&label=CI)](https://github.com/shevchenkod/zabbix-grafana-monitoring/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

</div>

<div align="center">

| 📊 **3** example dashboards | 🐍 **6** Python scripts | 📘 **8** runbooks | 🛡 **1** external watchdog | 🔐 **PSK** on every remote agent |
|:-:|:-:|:-:|:-:|:-:|

</div>

<p align="center">
  <img src="docs/screenshots/grafana-overview.png" alt="Overview dashboard: one tile per server, websites up, open problems" width="100%"/>
</p>

<p align="center"><sub>The <code>overview</code> dashboard from this repository on live data from our own servers and sites, December 2026. Host names and domains are replaced.</sub></p>

---

## 🎯 What this is

A practical kit for watching a mixed estate from one place: Linux and Windows servers, ESXi hosts, websites and
TLS certificates, domain expiry, network devices and the odd GSM gateway or PBX. Zabbix 7.0 LTS collects,
Grafana 12 shows, Telegram carries the alerts that matter.

It is based on a real setup. Names, addresses and secrets are replaced with placeholders, and the files are
reference material and starting points rather than a one-command installer. Read them, adapt them, test them on
a lab server first.

| Area | What you get |
|---|---|
| Server and proxy | Docker Compose for Zabbix, PostgreSQL and Grafana; a proxy in a separate network |
| Agents | zabbix-agent2 on Linux and Windows, active-only, one PSK per host |
| ESXi / vSphere | VMware template with a read-only account, and how to read the numbers |
| Websites | availability, TLS days and chain, domain expiry, DNS, ping, from one template |
| Devices | ping, TCP, web UI checks, and a pattern for gear that only has an API |
| Grafana | overview, per-server cards, summary tables, navigation, fixed dashboard UIDs |
| Alerts | Telegram message format, severity routing, and a watchdog for the monitor itself |

## 🏗️ Architecture

```mermaid
graph TB
    subgraph CORE["🧭 Monitoring core"]
        ZS["Zabbix server<br/>and web"]
        DB[("PostgreSQL")]
        GF["Grafana 12<br/>Zabbix plugin"]
        ZS --> DB
        GF -->|"read-only API token"| ZS
    end

    subgraph EDGE["🛰 Proxy network"]
        PX["Zabbix proxy<br/>active, PSK"]
        CK["Checker agent2<br/>SSL, whois, scripts"]
        PX --- CK
    end

    subgraph HOSTS["🖥 Servers"]
        LA["Linux agent2"]
        WA["Windows agent2"]
    end

    subgraph TARGETS["🌐 Agentless targets"]
        WEB["Websites, certs"]
        ESX["ESXi, vCenter"]
        NET["Network gear,<br/>GSM, PBX"]
    end

    subgraph ALERTS["📣 Alerts"]
        TG["Telegram"]
        WD["Watchdog<br/>outside Zabbix"]
    end

    PX -->|"10051, PSK"| ZS
    LA -->|"10051, active, PSK"| PX
    WA -->|"10051, active, PSK"| PX
    PX -.->|"HTTP, ICMP, TCP"| WEB
    PX -.->|"SDK over HTTPS"| ESX
    PX -.->|"ping, TCP, HTTP"| NET
    ZS -->|"actions by severity, tag"| TG
    WD -.->|"checks server, web, Grafana"| ZS
    WD -->|"direct to Bot API"| TG
```

## 📊 In production

<table>
  <tr>
    <td align="center" width="50%">
      <b>Servers</b><br/>
      Agent, CPU, RAM, disk and uptime for every server, then one server in detail
      <br/><br/>
      <img src="docs/screenshots/grafana-servers.png" alt="Servers dashboard"/>
    </td>
    <td align="center" width="50%">
      <b>Websites</b><br/>
      Availability, days left on TLS certificates and domains, response time, open problems
      <br/><br/>
      <img src="docs/screenshots/grafana-websites.png" alt="Websites dashboard"/>
    </td>
  </tr>
</table>

The three dashboards in [`dashboards/`](dashboards/) were imported into the production Grafana with only the host-group filter changed, and captured on live data from 15 servers and their websites. The open problems are real ones from that day: two domains close to expiry, an invalid certificate, pending security updates and two hosts whose agents report fine while ping fails.

## 🧠 Three engineering decisions

| Decision | Why |
|---|---|
| **Everything agentless leaves from one proxy** | Customers allow one known IP instead of the monitoring server. Checks keep running and are buffered when the link to the server is down, and the server never needs inbound access to a customer network. |
| **Quiet by design** | Three failures in a row before a site is down, non-overlapping Warning and High ranges, only High and above plus explicitly tagged triggers reach the chat, and one message per problem with the real error in it. |
| **The monitor is monitored from outside** | A watchdog on another host checks the Zabbix web UI, the trapper port and Grafana, and talks to Telegram directly. When Zabbix or its database dies, something other than Zabbix says so. |

## 🧱 Components and versions

Target versions, the ones the files are written against. A clean-install run on exactly these versions has not
yet been recorded here.

| Part | Version | Notes |
|---|---|---|
| Zabbix server, web, proxy | 7.0 LTS (proxy pinned 7.0.32) | official `alpine-7.0.x` images |
| Zabbix agent2 | 7.0 | active only, PSK |
| PostgreSQL | 16 | Zabbix database |
| Grafana OSS | 12.x (compose pins 12.4.3) | provisioned data source |
| Grafana Zabbix app | 6.9.1 | pinned in the compose file |
| Telegram | Bot API | built-in Zabbix media type |

## 🚀 Quick start

1. Server: copy `deploy/server/env.example` to `.env`, fill it in, `docker compose up -d`. Put a TLS reverse proxy
   with an IP allowlist in front. Details in `docs/install-server-proxy.md`.
2. Proxy: create the PSK, register the proxy in Zabbix, `docker compose up -d --build` in `deploy/proxy`.
3. First server: generate a PSK, run `deploy/agent/install-agent2.sh`, create the host with the same name and the
   PSK identity, link "Linux by Zabbix agent active". See `docs/agent2-psk.md`.
4. Websites: `python scripts/create_website_template.py` once, then `scripts/add_website_host.py` per site.
5. Telegram: create the bot, enable the media type, load `templates/telegram/`, create the two actions.
   See `docs/telegram-alerts.md`.
6. Grafana: provisioning in `deploy/server/grafana-provisioning` loads the files from `dashboards/`.

The scripts read `ZABBIX_URL` and `ZABBIX_TOKEN` from the environment and never write secrets to disk.

## 🔔 What a good alert looks like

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

When it clears, a short message follows with start, end and duration. Properties worth keeping:

- the subject names the severity and the host, not a blanket "DOWN" (an expiring certificate is not an outage)
- the detail line carries the real error, taken from the web scenario
- only High and above, plus triggers tagged `notify=telegram`, reach the chat
- three failed runs in a row before a site is declared down, so one dropped packet does not page anyone

`docs/telegram-alerts.md` also explains why a VM at 97 percent disk or RAM may be perfectly healthy.

## 📂 Repository layout

```text
docs/         install, agents, ESXi, websites, devices, Telegram, Grafana, onboarding checklist
deploy/       compose files, agent installers (Linux, Windows), watchdog, checker scripts
templates/    Telegram message templates (subject and body for problem and recovery)
scripts/      Zabbix API scripts: website template, add a site, disk alert action, Grafana rights
dashboards/   three example Grafana dashboards with fixed UIDs
```

## 📚 Documentation

| Topic | File |
|---|---|
| Server and proxy installation | [docs/install-server-proxy.md](docs/install-server-proxy.md) |
| Agent2 with PSK, Linux and Windows | [docs/agent2-psk.md](docs/agent2-psk.md) |
| ESXi and vSphere | [docs/esxi.md](docs/esxi.md) |
| Websites, certificates and domains | [docs/websites-and-certs.md](docs/websites-and-certs.md) |
| Network devices, GSM modules, PBX | [docs/network-and-devices.md](docs/network-and-devices.md) |
| Telegram alerts | [docs/telegram-alerts.md](docs/telegram-alerts.md) |
| Grafana dashboards | [docs/grafana-dashboards.md](docs/grafana-dashboards.md) |
| Onboarding checklist | [docs/onboarding-checklist.md](docs/onboarding-checklist.md) |

## ⚠️ Limitations

- The Python scripts and compose files are adapted from working originals but were not re-run after cleaning them
  up. CI checks syntax, shell lint, JSON, Compose files, Markdown and secrets, not a live deployment. Treat the
  files as reviewed examples and test them in a lab.
- Three example dashboards are included. The dashboards I use day to day come from a much larger generator tied to
  one environment, so they are not part of this repository.
- Zabbix 7.0 is assumed throughout. Item and trigger names follow the stock 7.0 templates.

## 📄 License

MIT, see [LICENSE](LICENSE).
