"""Create the template "Website checks" (HTTP availability, SSL, domain expiry, DNS, ping). Idempotent.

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
    if z.api("template.get", {"filter": {"host": T}}):
        print("template exists, nothing to do")
        return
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
    tid = z.api("template.create", {
        "host": T, "name": T, "groups": [{"groupid": tgid}], "macros": macros,
        "description": "Agentless website checks from the proxy. Needs an agent interface pointing at the checker container.",
        "tags": [{"tag": "type", "value": "website"}]})["templateids"][0]

    def item(**kw):
        kw.setdefault("hostid", tid)
        kw.setdefault("history", "90d")
        return z.api("item.create", kw)["itemids"][0]

    # domain expiry: checker agent2 -> whois / RDAP script
    item(name="Domain: days until expiry", key_="domain.expiry.days[{$SITE.DOMAIN}]", type=0, value_type=0,
         delay="12h", timeout="30s", units="d", tags=[check("domain")])
    # SSL: one raw item, three dependent items
    raw = item(name="SSL: certificate data (raw)", key_="web.certificate.get[{$SITE.HOST},{$SSL.PORT}]", type=0,
               value_type=4, delay="6h", timeout="20s", history="7d", tags=[check("ssl")])
    js_days = "var j = JSON.parse(value); return Math.floor((j.x509.not_after.timestamp - Date.now()/1000) / 86400);"
    item(name="SSL: days until expiry", key_="ssl.days.left", type=18, master_itemid=raw, value_type=0, units="d", delay="0",
         preprocessing=[{"type": 21, "params": js_days, "error_handler": 0, "error_handler_params": ""}], tags=[check("ssl")])
    item(name="SSL: chain validation", key_="ssl.validation", type=18, master_itemid=raw, value_type=1, delay="0",
         preprocessing=[{"type": 12, "params": "$.result.value", "error_handler": 0, "error_handler_params": ""}], tags=[check("ssl")])
    item(name="SSL: issuer", key_="ssl.issuer", type=18, master_itemid=raw, value_type=1, delay="0",
         preprocessing=[{"type": 12, "params": "$.x509.issuer", "error_handler": 0, "error_handler_params": ""}], tags=[check("ssl")])
    # DNS and ICMP (simple checks run by the proxy)
    item(name="DNS: A record resolves", key_="net.dns[,{$SITE.HOST},A,2,2]", type=0, value_type=3, delay="5m", tags=[check("dns")])
    item(name="Ping: up", key_="icmpping[{$SITE.HOST},3]", type=3, value_type=3, delay="1m", tags=[check("ping")])
    item(name="Ping: loss", key_="icmppingloss[{$SITE.HOST},3]", type=3, value_type=0, delay="1m", units="%", tags=[check("ping")])
    item(name="Ping: response time", key_="icmppingsec[{$SITE.HOST},3]", type=3, value_type=0, delay="1m", units="s", tags=[check("ping")])
    # HTTP availability: web scenario
    z.api("httptest.create", {
        "name": "Availability", "hostid": tid, "delay": "1m", "retries": 2, "agent": "Mozilla/5.0 (compatible; monitoring)",
        "steps": [{"name": "Home", "url": "{$SITE.URL}", "status_codes": "{$SITE.CODES}", "follow_redirects": 1,
                   "timeout": "20s", "no": 1}],
        "tags": [check("http")]})

    # 100 = up, 0 = down: handy for dashboards (status pills, uptime averages)
    item(name="Site: up, %", key_="site.up", type=15, value_type=0, delay="1m", units="%",
         params="100-100*min(1,last(//web.test.fail[Availability]))", tags=[check("http")])

    def trig(desc, expr, prio, **kw):
        return z.api("trigger.create", {"description": desc, "expression": expr, "priority": prio, **kw})["triggerids"][0]

    p = f"/{T}/"
    # opdata trick: the second item in the expression makes {ITEM.LASTVALUE2} (the scenario error) available to messages
    trig("Site is DOWN: {HOST.NAME}",
         f"min({p}web.test.fail[Availability],#3)>0 and length(last({p}web.test.error[Availability]))>=0", 4,
         opdata="{ITEM.LASTVALUE2}", comments="3 consecutive failed runs (about 3 minutes).", tags=[check("http"), TAG_NOTIFY])
    hi = trig("SSL expires in {ITEM.LASTVALUE}: {HOST.NAME}", f"last({p}ssl.days.left)<{{$SSL.HIGH}}", 4, tags=[check("ssl"), TAG_NOTIFY])
    trig("SSL expires in {ITEM.LASTVALUE}: {HOST.NAME}", f"last({p}ssl.days.left)<{{$SSL.WARN}}", 2,
         dependencies=[{"triggerid": hi}], tags=[check("ssl"), TAG_NOTIFY])
    trig("SSL certificate invalid ({ITEM.LASTVALUE}): {HOST.NAME}", f'last({p}ssl.validation)<>"valid"', 3, tags=[check("ssl"), TAG_NOTIFY])
    trig("SSL: no certificate data for 25h: {HOST.NAME}",
         f"nodata({p}web.certificate.get[{{$SITE.HOST}},{{$SSL.PORT}}],25h)=1", 1, tags=[check("ssl")])
    days = f"last({p}domain.expiry.days[{{$SITE.DOMAIN}}])"
    dh = trig("Domain expires in {ITEM.LASTVALUE}: {$SITE.DOMAIN}", f"{days}>=0 and {days}<{{$DOMAIN.HIGH}}", 4, tags=[check("domain"), TAG_NOTIFY])
    trig("Domain expires in {ITEM.LASTVALUE}: {$SITE.DOMAIN}", f"{days}>=0 and {days}<{{$DOMAIN.WARN}}", 2,
         dependencies=[{"triggerid": dh}], tags=[check("domain"), TAG_NOTIFY])
    trig("Cannot determine domain expiry: {$SITE.DOMAIN}", f"max({p}domain.expiry.days[{{$SITE.DOMAIN}}],#3)=-1", 1, tags=[check("domain")])
    trig("DNS does not resolve: {$SITE.HOST}", f"max({p}net.dns[,{{$SITE.HOST}},A,2,2],#3)=0", 4, tags=[check("dns")])
    trig("Ping: no answer for 3 min: {$SITE.HOST}", f"max({p}icmpping[{{$SITE.HOST}},3],3m)=0 and {{$PING.ALERT}}=1", 2, tags=[check("ping")])
    print("template created:", tid)


if __name__ == "__main__":
    sys.exit(main())
