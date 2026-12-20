# Network devices, GSM modules and other gear

Anything without an agent is checked from the proxy, so the check source is the same IP as for websites.

## Plain devices: routers, firewalls, NAS, printers

Create a host with an IP interface, monitored by the proxy, and add only what is meaningful.

| Check | Item or template |
|---|---|
| Alive | ICMP ping (the stock "ICMP Ping" template, or `icmpping[,3]`) |
| Service up | `net.tcp.service[tcp,,<port>]`, trigger on `max(...,3m)=0` |
| Web UI | web scenario with certificate verification off (self-signed is normal), accept 200, 401, 403 |
| SNMP gear | the vendor or generic SNMP templates, community or v3 credentials in secret macros |

Mail servers: check the SMTP and IMAP ports and the web UI. Some provider networks drop ICMP, so do not rely
on ping there.

Group and tag devices the same way as everything else, for example `type=network` or `type=service`, so
Grafana selectors do not need special cases.

## Devices that only speak an HTTP or vendor API

GSM gateways, PBXs and similar boxes often have a status API but no SNMP. A small pattern works well:

1. A script on the checker container (mounted read-only, called through a `UserParameter`) logs in to the
   device and prints one JSON document. Keep the credentials in a file or secret macro the script reads, never in
   the item key.
2. One master text item stores the JSON, with a 30 second timeout.
3. Dependent items extract values with JSONPath: signal level, registration state, SIM status, call counts.
4. For lists (trunks, extensions, SIM slots) use a dependent low-level discovery rule over the same master item.

Gotchas collected the hard way:

- A key missing from the JSON (a SIM that vanished when the gateway died) makes the dependent item
  unsupported, and the trigger never fires. Give the JSONPath step an error handler "set value to" `Missing`
  and map it to 0 in JavaScript.
- LLD override operations choose prototypes by name. An operation with operator "equals" and an empty value
  matches nothing and silently attaches a trigger to the wrong object. Use "contains" with a real string.
- A discovered object that disappears stays as "lost" for the lifetime period. To purge once, set the rule's lost
  resources period to immediate while all wanted objects exist, then put it back.
- Dependent items and dependent discovery rules cannot be forced with "Execute now", wait for the master.
- Never put a secret in a key that you then test with `zabbix_agent2 -t`, the full key is echoed.

## PBX (Asterisk, FreePBX)

A root-owned wrapper with a keyword allowlist, called through sudo from the agent, exposes `core show channels`
style counters. Items cover registered trunks, registered phones, active calls. Trunk and extension lists go
through LLD. Alert on a trunk losing registration, not on one phone being offline.

## Home or branch routers

Router APIs usually allow reads without changes. If you do change a router (port forwards, ACLs) from a script,
save the configuration explicitly afterwards and restrict forwarded ports to the proxy IP.

## Where the results go

Network and device hosts get their own band in the Grafana devices dashboard: status, ping, ports, web UI,
open problems. See [grafana-dashboards.md](grafana-dashboards.md).
