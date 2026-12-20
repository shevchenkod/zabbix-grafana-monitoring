"""Create or complete the template "Website checks" (HTTP availability, SSL, domain expiry, DNS, ping).

Safe to re-run: missing items, the web scenario and triggers are created, existing ones are left alone.
If a run fails half way, fix the cause and run it again.

All checks run from the proxy: HTTP scenario, ICMP and DNS directly, SSL and whois through the
"checker" agent2 container (see deploy/proxy). Hosts that use the template need an agent
interface that points at that container (DNS name zabbix-agent2, port 10050).

Adapted from a script that ran in production; re-test on a lab server before relying on it.
"""
import sys

import zbx_lib as z

T = "Website checks"
GROUP = "Templates/Monitoring"

TAG_NOTIFY = {"tag": "notify", "value": "telegram"}  # routes the problem to Telegram, see docs/telegram-alerts.md


def check(value):
    return {"tag": "check", "value": value}


def main():
    found = z.api("templategroup.get", {"filter": {"name": GROUP}})
    tgid = found[0]["groupid"] if found else z.api("templategroup.create", {"name": GROUP})["groupids"][0]
    macros = [
        {"macro": "{$SITE.URL}", "value": "https://example.com/", "description": "URL to check (redirects are followed)"},
        {"macro": "{$SITE.HOST}", "value": "example.com", "description": "host name for SSL, DNS and ping"},
        {"macro": "{$SITE.DOMAIN}", "value": "example.com", "description": "registrable domain for expiry"},
        {"macro": "{$SITE.CODES}", "value": "200-299", "description": "accepted HTTP status codes"},
        {"macro": "{$SSL.PORT}", "value": "443"},
        {"macro": "{$SSL.WARN}", "value": "21"}, {"macro": "{$SSL.HIGH}", "value": "7"},
        {"macro": "{$DOMAIN.WARN}", "value": "45"}, {"macro": "{$DOMAIN.HIGH}", "value": "25"},
        {"macro": "{$PING.ALERT}", "value": "1", "description": "0 = keep ping graphs, no ping alerts (host drops ICMP)"},
    ]
    existing = z.api("template.get", {"filter": {"host": T}, "output": ["templateid"]})
    if existing:
        tid = existing[0]["templateid"]
        print("template exists, reconciling missing items, scenario and triggers")
    else:
        tid = z.api("template.create", {
            "host": T, "name": T, "groups": [{"groupid": tgid}], "macros": macros,
            "description": "Agentless website checks from the proxy. Needs an agent interface pointing at the checker container.",
            "tags": [{"tag": "type", "value": "website"}]})["templateids"][0]
        print("template created:", tid)

    # Idempotent reconcile: every object is looked up first and created only when missing, so a run that
    # failed half way can simply be repeated. Existing objects are never modified.
    have_items = {i["key_"]: i["itemid"] for i in z.api("item.get", {"templateids": tid, "output": ["key_", "itemid"]})}
    created = []

    def item(key_, **kw):
        if key_ in have_items:
            return have_items[key_]
        kw.setdefault("history", "90d")
        iid = z.api("item.create", {"hostid": tid, "key_": key_, **kw})["itemids"][0]
        have_items[key_] = iid
        created.append(f"item {key_}")
        return iid

    # domain expiry: checker agent2 -> whois / RDAP script
    item("domain.expiry.days[{$SITE.DOMAIN}]", name="Domain: days until expiry", type=0, value_type=0,
         delay="12h", timeout="30s", units="d", tags=[check("domain")])
    # SSL: one raw item, three dependent items
    raw = item("web.certificate.get[{$SITE.HOST},{$SSL.PORT}]", name="SSL: certificate data (raw)", type=0,
               value_type=4, delay="6h", timeout="20s", history="7d", tags=[check("ssl")])
    js_days = "var j = JSON.parse(value); return Math.floor((j.x509.not_after.timestamp - Date.now()/1000) / 86400);"
    item("ssl.days.left", name="SSL: days until expiry", type=18, master_itemid=raw, value_type=0, units="d", delay="0",
         preprocessing=[{"type": 21, "params": js_days, "error_handler": 0, "error_handler_params": ""}], tags=[check("ssl")])
    item("ssl.validation", name="SSL: chain validation", type=18, master_itemid=raw, value_type=1, delay="0",
         preprocessing=[{"type": 12, "params": "$.result.value", "error_handler": 0, "error_handler_params": ""}], tags=[check("ssl")])
    item("ssl.issuer", name="SSL: issuer", type=18, master_itemid=raw, value_type=1, delay="0",
         preprocessing=[{"type": 12, "params": "$.x509.issuer", "error_handler": 0, "error_handler_params": ""}], tags=[check("ssl")])
    # DNS and ICMP (simple checks run by the proxy)
    item("net.dns[,{$SITE.HOST},A,2,2]", name="DNS: A record resolves", type=0, value_type=3, delay="5m", tags=[check("dns")])
    item("icmpping[{$SITE.HOST},3]", name="Ping: up", type=3, value_type=3, delay="1m", tags=[check("ping")])
    item("icmppingloss[{$SITE.HOST},3]", name="Ping: loss", type=3, value_type=0, delay="1m", units="%", tags=[check("ping")])
    item("icmppingsec[{$SITE.HOST},3]", name="Ping: response time", type=3, value_type=0, delay="1m", units="s", tags=[check("ping")])

    # HTTP availability: web scenario (creates the items web.test.fail[...] and web.test.error[...])
    if not z.api("httptest.get", {"templateids": tid, "filter": {"name": "Availability"}, "output": ["httptestid"]}):
        z.api("httptest.create", {
            "name": "Availability", "hostid": tid, "delay": "1m", "retries": 2, "agent": "Mozilla/5.0 (compatible; monitoring)",
            "steps": [{"name": "Home", "url": "{$SITE.URL}", "status_codes": "{$SITE.CODES}", "follow_redirects": 1,
                       "timeout": "20s", "no": 1}],
            "tags": [check("http")]})
        created.append("web scenario Availability")

    # 100 = up, 0 = down: handy for dashboards (status pills, uptime averages)
    item("site.up", name="Site: up, %", type=15, value_type=0, delay="1m", units="%",
         params="100-100*min(1,last(//web.test.fail[Availability]))", tags=[check("http")])

    # triggers are identified by (description, priority): the Warning and High variants share a description
    have_trig = {(t["description"], int(t["priority"])): t["triggerid"]
                 for t in z.api("trigger.get", {"templateids": tid, "output": ["triggerid", "description", "priority"]})}

    def trig(desc, expr, prio, **kw):
        if (desc, prio) in have_trig:
            return have_trig[(desc, prio)]
        tr = z.api("trigger.create", {"description": desc, "expression": expr, "priority": prio, **kw})["triggerids"][0]
        have_trig[(desc, prio)] = tr
        created.append(f"trigger {desc} ({prio})")
        return tr

    p = f"/{T}/"
    # "3 in a row" is written as count(...,#3,...)=3. min()/max() over #3 would also fire on the first sample
    # of a new host, when fewer than three values exist yet.
    # opdata trick: the second item in the expression makes {ITEM.LASTVALUE2} (the scenario error) available to messages
    trig("Site is DOWN: {HOST.NAME}",
         f'count({p}web.test.fail[Availability],#3,"gt",0)=3 and length(last({p}web.test.error[Availability]))>=0', 4,
         opdata="{ITEM.LASTVALUE2}", comments="3 consecutive failed runs (about 3 minutes).", tags=[check("http"), TAG_NOTIFY])
    # Warning and High ranges do not overlap, so crossing the High threshold closes the Warning problem
    # by itself (a trigger dependency would not do that).
    ssl = f"last({p}ssl.days.left)"
    trig("SSL expires in {ITEM.LASTVALUE}: {HOST.NAME}", f"{ssl}<{{$SSL.HIGH}}", 4, tags=[check("ssl"), TAG_NOTIFY])
    trig("SSL expires in {ITEM.LASTVALUE}: {HOST.NAME}", f"{ssl}>={{$SSL.HIGH}} and {ssl}<{{$SSL.WARN}}", 2, tags=[check("ssl"), TAG_NOTIFY])
    trig("SSL certificate invalid ({ITEM.LASTVALUE}): {HOST.NAME}", f'last({p}ssl.validation)<>"valid"', 3, tags=[check("ssl"), TAG_NOTIFY])
    trig("SSL: no certificate data for 25h: {HOST.NAME}",
         f"nodata({p}web.certificate.get[{{$SITE.HOST}},{{$SSL.PORT}}],25h)=1", 1, tags=[check("ssl")])
    # domain days: -9999 = unknown (reserved, see domain-expiry.sh), negative above that = already expired
    days = f"last({p}domain.expiry.days[{{$SITE.DOMAIN}}])"
    trig("Domain EXPIRED ({ITEM.LASTVALUE} d): {$SITE.DOMAIN}", f"{days}>-9999 and {days}<0", 4, tags=[check("domain"), TAG_NOTIFY])
    trig("Domain expires in {ITEM.LASTVALUE}: {$SITE.DOMAIN}", f"{days}>=0 and {days}<{{$DOMAIN.HIGH}}", 4, tags=[check("domain"), TAG_NOTIFY])
    trig("Domain expires in {ITEM.LASTVALUE}: {$SITE.DOMAIN}", f"{days}>={{$DOMAIN.HIGH}} and {days}<{{$DOMAIN.WARN}}", 2, tags=[check("domain"), TAG_NOTIFY])
    trig("Cannot determine domain expiry: {$SITE.DOMAIN}",
         f'count({p}domain.expiry.days[{{$SITE.DOMAIN}}],#3,"eq",-9999)=3', 1, tags=[check("domain")])
    trig("DNS does not resolve: {$SITE.HOST}", f'count({p}net.dns[,{{$SITE.HOST}},A,2,2],#3,"eq",0)=3', 4, tags=[check("dns")])
    trig("Ping: no answer for 3 min: {$SITE.HOST}", f"max({p}icmpping[{{$SITE.HOST}},3],3m)=0 and {{$PING.ALERT}}=1", 2, tags=[check("ping")])

    print("created now:" if created else "nothing missing, template is complete")
    for c in created:
        print("  ", c)


if __name__ == "__main__":
    sys.exit(main())
