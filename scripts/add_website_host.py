"""Add one website to monitoring (add-only: an existing host is never modified).

    python add_website_host.py shop-example "Shop - example.com" https://example.com/ example.com example.com "Clients/Acme"
    python add_website_host.py old-domain "Redirect - old.example" https://old.example/ old.example old.example "Clients/Acme" 200-399

Arguments: host key, visible name, URL, host name for SSL/DNS/ping, registrable domain, host group, [accepted codes].
"""
import sys

import zbx_lib as z


def main(argv):
    if len(argv) < 7:
        raise SystemExit(__doc__)
    key, name, url, host, domain, grp = argv[1:7]
    codes = argv[7] if len(argv) > 7 else "200-299"
    if z.api("host.get", {"filter": {"host": key}, "output": ["hostid"]}):
        print("exists, skipped:", key)
        return
    tags = [{"tag": "type", "value": "website"}, {"tag": "client", "value": grp.split("/")[-1]}]
    res = z.api("host.create", {
        "host": key, "name": name,
        "groups": [{"groupid": z.group(grp)}, {"groupid": z.group("Websites (all)")}],
        # agent interface = the checker container next to the proxy (whois and SSL run there)
        "interfaces": [{"type": 1, "main": 1, "useip": 0, "ip": "", "dns": "zabbix-agent2", "port": "10050"}],
        "monitored_by": 1, "proxyid": z.proxy_id(),
        "templates": [{"templateid": z.template_id("Website checks")}],
        "tags": tags,
        "macros": [{"macro": "{$SITE.URL}", "value": url}, {"macro": "{$SITE.HOST}", "value": host},
                   {"macro": "{$SITE.DOMAIN}", "value": domain}, {"macro": "{$SITE.CODES}", "value": codes}]})
    print("created", key, res["hostids"][0])


if __name__ == "__main__":
    main(sys.argv)
