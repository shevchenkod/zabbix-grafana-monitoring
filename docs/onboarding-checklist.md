# Onboarding checklist

Use this every time something new enters monitoring. The order matters: look before you create, probe before
you trust, and read results back before you call it done.

## Always

1. Search first. `host.get` by IP, domain and name. Legacy imports leave website hosts and ping-only hosts; reuse
   the site host, ask before removing the ping-only one.
2. Probe from the proxy host: ping, TCP ports, HTTP status, certificate end date. That is what Zabbix will see.
3. Pick the group and tags. Own objects in your own groups (`owner=<you>`), customer objects in
   `Clients/<name>` with `client=<name>`. `type` is `website`, `server`, `service`, `network`, `pbx`.
4. Create it. Prefer the scripts (add-only, idempotent) over clicking.
5. Wait about two minutes, then read item values and open problems for the new host. Kill false alarms at once.
6. If Grafana should show it: run `scripts/grant_grafana_rights.py`, reload the dashboard, check the card.
7. Record the change in your private inventory: what, where, which credential, who approved.
8. Large additions (VMware discovery, many hosts): check the database host's disk and re-estimate history size.

## New Linux or Windows server

- [ ] Server owner agreed to an agent
- [ ] Proxy host firewall allows TCP 10051 from the server's IP
- [ ] PSK generated, stored in the password manager
- [ ] Agent installed (`deploy/agent/`), service running, no errors in the log
- [ ] Host created: same name, proxy, PSK identity `psk-<name>`, template "... by Zabbix agent active"
- [ ] Docker present: agent installed with `--docker-group` (root-equivalent, decide per host), cloned active Docker template linked
- [ ] "Active agent availability" green, Latest data filling
- [ ] Disk action covers it (name match), tags set, Grafana rights refreshed

## New website

- [ ] Probe URL, certificate and whois from the proxy
- [ ] `add_website_host.py` with the right codes (`200-399` for redirect-only, add 403 only when verified)
- [ ] Behind a CDN: origin certificate check added for your own servers
- [ ] Hosts that drop ICMP: `{$PING.ALERT}` set to 0
- [ ] After two minutes: status up, SSL days, domain days all have values (domain -9999 means unknown)
- [ ] Warning triggers that must reach Telegram carry `notify=telegram`

## New ESXi host

- [ ] Read-only `zabbix-ro` account created, role Read-only, propagate
- [ ] Proxy can reach TCP 443 of the host, VMware collectors enabled on the proxy
- [ ] Host created with "VMware" template, URL, user and secret password macros
- [ ] Standalone host: overall-health item and its triggers disabled
- [ ] NAT: public ping template linked
- [ ] Grafana rights refreshed after discovery created its groups

## New network device, gateway or PBX

- [ ] What does it expose: ICMP, ports, web UI, SNMP, an API?
- [ ] Host with IP interface, proxy, ping and TCP items, web scenario if there is a UI
- [ ] Device API: script on the checker container, master item plus dependent items, 30 s timeout
- [ ] Only the proxy IP allowed in the device's ACL
- [ ] Triggers tagged for Telegram only when someone would act on them

## Decommissioning

Disable the host first, keep it a month, then delete. Remove its firewall rule on the proxy host and its PSK from
the password manager. Add, never remove, without agreement: changing an existing panel or metric is a proposal
("now X, proposing Y"), not a silent edit.
