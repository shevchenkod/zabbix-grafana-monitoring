# Grafana dashboards

Grafana reads Zabbix through the Zabbix app (data source `alexanderzobnin-zabbix-datasource`). Zabbix stays the
place to configure and alert; Grafana is for looking.

## Data source

`deploy/server/grafana-provisioning/` provisions the app and the data source. The data source uses an API token of
a Zabbix user in a read-only user group. Give that group read access to the host groups it must show;
`scripts/grant_grafana_rights.py` re-applies read access to every group, which you need after onboarding a new
client or after VMware discovery creates groups. Symptom of missing rights: Grafana "No data" while Zabbix has data.

## How the dashboards are organised

One folder, a handful of dashboards, the same navigation bar on top of each.

| Dashboard | Content |
|---|---|
| Overview | one status tile per server, count of websites up, open problems sorted by severity |
| Servers | summary table of all servers first, then the selected server's card |
| Websites | table with status, SSL days, domain days, ping; open problems |
| Domains and SSL | the expiry register, sorted by days left |
| ESXi | summary table per host, then the selected host: datastores, VMs, latency |
| Devices | routers, gateways, PBX: status, ping, ports, web UI |

The navigation bar is an HTML text panel with coloured buttons, the current page highlighted. A card per object
(server, ESXi host) is placed under the summary table and chosen with a variable. Where a list is long, a multi-select
variable (default All) filters tables, counters and charts together.

`dashboards/` holds three example dashboards with fixed UIDs: `overview`, `servers`, `websites`. The navigation
buttons link to `/d/overview`, `/d/servers` and `/d/websites`, so keep the UIDs if you edit them. They refer to the
data source by the UID `zabbix`, which `deploy/server/grafana-provisioning/datasources/zabbix.yaml` sets.

Two ways to load them:

- Provisioned: the server compose file mounts `dashboards/` and the provider in
  `grafana-provisioning/dashboards/dashboards.yaml` loads it into a folder called Monitoring.
- By hand: Dashboards, New, Import, upload each file. The data source must have the UID `zabbix`. If yours has
  another UID, replace `"uid": "zabbix"` inside the `datasource` objects of the file before importing.

They use the stock Linux template item names ("CPU utilization", "Memory utilization", "FS [/]: Space: Used, in %",
"Active agent availability") and the items from `scripts/create_website_template.py`. The server variable lists hosts
of the group "Linux servers"; change the group or the regex to match your groups.

## Technique notes

Selectors key off groups and tags. A wrong tag puts a server into the wrong list, so tag at creation: `type`, and
`client` only for customer objects.

Matrix tables. One row per host, one column per item: query all items with a host regex, then transform with
Reduce (last value per series), Join by labels (value `item`, join `host`), Organize fields (rename, order).
Plugin functions drop the item label, so do column maths with a Calculate field transform, not with plugin
functions.

Colours that mean the same everywhere:

- domain days: above 45 green, 25 to 45 orange, below 25 red
- SSL days: above 21 green, 7 to 21 orange, below 7 red
- disk and RAM: green, yellow at 80 to 85, red at 90 to 95
- network in blue, out orange

Layout rules that avoid rework:

- table rows visible without inner scrollbars: height for the row count, 36 px per grid unit
- set a small `custom.minWidth` per column, the default of 150 causes horizontal scroll; fixed widths for pills
- stat cards: value size 30, title size 16, never clip text; make them wider, not taller
- bar gauges with clipped values: `namePlacement: left`, manual sizing, value size 14; a taller panel does not help
- time series legends scroll when there are many series: size the panel for the host with the most items
- no commas in host names that feed a custom variable (Grafana splits custom variable options on commas;
  escape as `\,` if you must)
- public dashboards cannot use template variables
- override colours by regex or refId, not by item name, because names differ between hosts

## Checking your work

Screenshot every changed dashboard at 1366 and 1700 px width and look at them. Check no table scrolls, nothing
is cut off, both light and dark themes are readable. If you generate dashboards from a script, keep UIDs stable
so bookmarks survive, and diff the new JSON against the old one before deploying, so no panel or column is lost.

## Access

Keep anonymous access off. Put Grafana behind the same reverse proxy rules as Zabbix: IP allowlist or client
certificates. If a trusted proxy sets the user name header for certificate users, strip that header from every
other request and test four cases: valid certificate, allowed IP without certificate, spoofed header, foreign IP.
