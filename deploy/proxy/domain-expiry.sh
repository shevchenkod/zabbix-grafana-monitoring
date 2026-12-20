#!/bin/sh
# Zabbix UserParameter: domain registration facts from whois (RDAP fallback).
# Usage: domain-expiry.sh example.com [days|expiry|created|json]
#   days    (default) integer days until expiry (floor, negative = already expired),
#           -9999 = could not determine (a reserved value that no real expiry can reach)
#   expiry  expiry date as unix timestamp, 0 = could not determine
#   created registration (creation) date as unix timestamp, 0 = could not determine
#   json    {"created":ts,"expires":ts,"days":n,"registrar":"..","ns":"ns1, ns2"} (0 / -9999 / "" when unknown)
d="$1"; mode="${2:-days}"
[ -z "$d" ] && { [ "$mode" = "days" ] && echo -9999 || echo 0; exit 0; }
# whois / RDAP output cached 6h per domain so all modes cost one query
c="/tmp/whois-cache-$d"; rc="/tmp/rdap-cache-$d"
fresh() { [ -s "$1" ] && [ $(( $(date +%s) - $(stat -c %Y "$1") )) -lt 21600 ]; }
if fresh "$c"; then out=$(cat "$c")
else out=$(timeout 15 whois "$d" 2>/dev/null); [ -n "$out" ] && printf '%s\n' "$out" > "$c"; fi
rdap() { fresh "$rc" || timeout 12 curl -sL "https://rdap.org/domain/$d" > "$rc" 2>/dev/null; jq -r "$1" "$rc" 2>/dev/null; }

# days_left <unix ts>: whole days until the timestamp, rounded down (so 12 hours past expiry is -1, not 0)
days_left() {
  diff=$(( $1 - $(date +%s) ))
  if [ "$diff" -ge 0 ]; then echo $(( diff / 86400 )); else echo $(( -((-diff + 86399) / 86400) )); fi
}

# date_ts <label regex> <rdap eventAction>: unix timestamp or empty
date_ts() {
  line=$(printf '%s\n' "$out" | grep -iE "^[[:space:]]*($1)[[:space:]]*:" | grep -viE 'option|registrar:' | head -1)
  raw=$(printf '%s' "$line" | sed -E 's/^[^:]*:[[:space:]]*//')
  # normalise to YYYY-MM-DD
  day=$(printf '%s' "$raw" | sed -nE 's/^([0-9]{4})[-.\/]([0-9]{2})[-.\/]([0-9]{2}).*/\1-\2-\3/p')
  [ -z "$day" ] && day=$(printf '%s' "$raw" | sed -nE 's/^([0-9]{2})[-.\/]([0-9]{2})[-.\/]([0-9]{4}).*/\3-\2-\1/p')
  # other textual formats (e.g. 02-Mar-2025): let date parse them
  [ -z "$day" ] && [ -n "$raw" ] && day=$(date -d "$raw" +%Y-%m-%d 2>/dev/null)
  # fallback: RDAP (covers TLDs without a whois server, e.g. .pro)
  [ -z "$day" ] && day=$(rdap ".events[]? | select(.eventAction==\"$2\") | .eventDate" | head -1 | cut -c1-10)
  [ -n "$day" ] && date -d "$day" +%s 2>/dev/null
}
# common labels across registries (generic TLDs, ccTLDs with their own whois formats)
EXP='registry expiry date|registrar registration expiration date|expiration date|expiry date|expires|expires on|expire|paid-till|renewal date|valid until|option expiration date'
CRE='creation date|created|created on|registered|registered on|registration date|registration time|domain registration date|record created'

case "$mode" in
  created) t=$(date_ts "$CRE" registration); echo "${t:-0}" ;;
  expiry)  t=$(date_ts "$EXP" expiration); echo "${t:-0}" ;;
  json)
    cr=$(date_ts "$CRE" registration); ex=$(date_ts "$EXP" expiration)
    days=-9999; [ -n "$ex" ] && days=$(days_left "$ex")
    # registrar: value on the label line, or the next non-empty line (NASK .pl style "REGISTRAR:\n  Name")
    reg=$(printf '%s\n' "$out" | awk 'f&&NF{sub(/^[ \t]+/,"");print;exit} tolower($0)~/^[ \t]*(sponsoring registrar|registrar name|registrar organization|registrar)[ \t]*:/{v=$0;sub(/^[^:]*:[ \t]*/,"",v);if(v!=""){print v;exit};f=1}')
    [ -z "$reg" ] && reg=$(rdap '.entities[]? | select(.roles[]?=="registrar") | .vcardArray[1][]? | select(.[0]=="fn") | .[3]' | head -1)
    # name servers: "Name Server:"/"nserver:" lines, plus indented continuation lines after "nameservers:" (.pl)
    ns=$(printf '%s\n' "$out" | awk 'tolower($0)~/^[ \t]*(name server|nserver|nameserver|nameservers|name servers|dns)[ \t]*:/{v=$0;sub(/^[^:]*:[ \t]*/,"",v);if(v!="")print v;f=1;next} f&&/^[ \t]+[A-Za-z0-9.-]+\./{print;next} {f=0}' \
         | awk '{print tolower($1)}' | sed 's/\.$//' | grep -E '^[a-z0-9-]+(\.[a-z0-9-]+)+$' | sort -u | paste -sd, - | sed 's/,/, /g')
    [ -z "$ns" ] && ns=$(rdap '.nameservers[]?.ldhName' | tr '[:upper:]' '[:lower:]' | sed 's/\.$//' | sort -u | paste -sd, - | sed 's/,/, /g')
    jq -cn --argjson c "${cr:-0}" --argjson e "${ex:-0}" --argjson n "$days" --arg r "$reg" --arg s "$ns" \
       '{created:$c,expires:$e,days:$n,registrar:$r,ns:$s}' ;;
  *) t=$(date_ts "$EXP" expiration); [ -n "$t" ] && days_left "$t" || echo -9999 ;;
esac
