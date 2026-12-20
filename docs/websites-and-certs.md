# Websites, certificates and domains

One template, "Website checks", covers every site the same way. All checks run from the proxy, so the source IP
is always the same one that customers allow.

## What the template checks

| Check | How | Alert |
|---|---|---|
| HTTP availability | web scenario, follows redirects, accepts `{$SITE.CODES}` (default 200-299) | High after 3 failed runs |
| Response time | web scenario items | graph only |
| TLS certificate days left | `web.certificate.get` on the checker agent, dependent items | Warning below 21, High below 7 |
| TLS chain validity, issuer | same raw item | Average when not "valid" |
| Domain expiry | `domain-expiry.sh` (whois, RDAP fallback) on the checker agent | Warning below 45, High below 25 and when expired |
| DNS | `net.dns` A record | High after 3 failures |
| Ping, loss, latency | simple ICMP checks | Warning, can be disabled per host |

Thresholds are macros (`{$SSL.WARN}`, `{$SSL.HIGH}`, `{$DOMAIN.WARN}`, `{$DOMAIN.HIGH}`, `{$PING.ALERT}`) so a host
can override them. Create the template once with `python scripts/create_website_template.py`.

## Add a site

```bash
export ZABBIX_URL=https://zabbix.example.com/api_jsonrpc.php ZABBIX_TOKEN=<ZABBIX_API_TOKEN>
python scripts/add_website_host.py shop-example "Shop - example.com" \
  https://example.com/ example.com example.com "Clients/Acme"
```

The script refuses to touch an existing host. Each site is a host with three macros: `{$SITE.URL}`,
`{$SITE.HOST}` (what SSL, DNS and ping use) and `{$SITE.DOMAIN}` (the registrable domain for expiry). The
interface points to the checker container (`zabbix-agent2:10050`).

A global macro `{$SITE.URL}` with value `-` must exist, because the Telegram message references it for hosts
that are not websites.

## Probe first

Before adding anything, test what Zabbix will see, from the proxy host itself:

```bash
ping -c2 example.com; curl -4 -sI -o /dev/null -w '%{http_code}\n' https://example.com/
echo | openssl s_client -connect example.com:443 -servername example.com 2>/dev/null | openssl x509 -noout -enddate
```

Then add the host, wait two minutes, read the items back and kill false alarms immediately.

## Known cases and how to handle them

Sites behind a CDN. The certificate check sees the CDN edge certificate, which is always valid, and is blind to an
expired certificate on your origin (the CDN then shows a 526 error). For your own servers behind a CDN, add an
origin check with the third parameter of the key: `web.certificate.get[example.com,443,<origin-ip>]`, hourly, with
its own triggers. Take the origin IP from the DNS zone, not from old notes.

Sites that return 403 to the monitor. Either add 403 to `{$SITE.CODES}` or allowlist the proxy IP in the WAF.
A bare `curl` getting 403 is not proof: bot filters fingerprint curl. Create the host, force "Execute now" and
read the web scenario result before changing anything.

Redirect-only domains (kept for the name, redirected to a page elsewhere). Use codes `200-399`. The scenario
follows redirects, so "Site is DOWN" fires only when the target is down, while expiry, registrar and name
servers stay monitored. Put the target in the host name so the alert reads clearly.

Hosts that drop ICMP. Set `{$PING.ALERT}` to 0 on the host. Ping graphs stay, alerts stop. Use a TCP 443 check as
the up indicator.

IP-locked staging sites. Allowlist the proxy IP and test with `curl -4`; IPv6 egress may not match the list.

Items that time out. whois can take 20 seconds. The default item timeout is 3 seconds, so set `timeout: 30s` on
slow items (Zabbix 7.0 allows it per item).

Registrars differ. `domain-expiry.sh` normalises dates from many whois formats and falls back to RDAP for TLDs
without a whois server. The value -9999 is reserved for "could not determine" (three samples in a row raise an Information-level
trigger, not a page). A negative number above that means the domain has already expired, and that has its own
High trigger.

## Alert wording

The Telegram subject uses the severity, so an expiring domain does not read like an outage. In the body the
trigger name says the real reason, for example `Domain expires in 19 d: example.com`. When forwarding such
alerts to a customer, say what it is.

## Warning and High thresholds

The Warning and High ranges do not overlap (for example SSL: Warning from 7 to under 21 days, High under 7).
A trigger dependency would not do this job: it only suppresses the dependent problem when it is created and does
not close a Warning that is already open. With separate ranges the Warning recovers when the High one fires, so
the chat gets one escalation, not two open problems.

"Three in a row" is written as `count(...,#3,"gt",0)=3`. A `min()` or `max()` over the last three values would
also match the very first sample of a new host, when fewer than three values exist.
