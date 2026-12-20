"""Tiny Zabbix API helper. Configuration comes from the environment, nothing is stored on disk:

    export ZABBIX_URL=https://zabbix.example.com/api_jsonrpc.php
    export ZABBIX_TOKEN=<ZABBIX_API_TOKEN>      # Users, API tokens in the Zabbix UI
"""
import json
import os
import urllib.request

URL = os.environ.get("ZABBIX_URL", "https://zabbix.example.com/api_jsonrpc.php")
TOKEN = os.environ.get("ZABBIX_TOKEN", "")
PROXY_NAME = os.environ.get("ZABBIX_PROXY_NAME", "proxy-1")


def api(method, params):
    if not TOKEN:
        raise SystemExit("set ZABBIX_TOKEN")
    body = json.dumps({"jsonrpc": "2.0", "method": method, "params": params, "id": 1}).encode()
    headers = {"Content-Type": "application/json-rpc", "Authorization": "Bearer " + TOKEN}
    with urllib.request.urlopen(urllib.request.Request(URL, body, headers), timeout=120) as r:
        res = json.load(r)
    if "error" in res:
        raise RuntimeError(f"{method}: {res['error'].get('data') or res['error']}")
    return res["result"]


_groups = {}


def group(name):
    """Host group id, created when missing."""
    if name not in _groups:
        found = api("hostgroup.get", {"filter": {"name": name}})
        _groups[name] = found[0]["groupid"] if found else api("hostgroup.create", {"name": name})["groupids"][0]
    return _groups[name]


def proxy_id(name=None):
    return api("proxy.get", {"filter": {"name": name or PROXY_NAME}})[0]["proxyid"]


def template_id(name):
    return api("template.get", {"filter": {"host": name}})[0]["templateid"]
