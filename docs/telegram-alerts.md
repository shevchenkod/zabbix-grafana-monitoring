# Telegram alerts

Goal: few messages, each one actionable. A chat that cries wolf gets muted, and then the real incident is missed.

## Bot and media type

1. Create a Telegram bot through @BotFather and keep the token as `<TELEGRAM_BOT_TOKEN>`.
2. Add the bot to a group, send a message, read the group's id from `getUpdates` (a negative number,
   `<CHAT_ID>`). A private chat id works too.
3. Zabbix, Alerts, Media types, "Telegram" (built in). It ships disabled: tick Enabled and save. Set the
   parameter `api_token` to the bot token. Leave
   `api_chat_id` at its default `{ALERT.SENDTO}` so each user's media entry decides where messages go; do not
   hardcode a chat there. Parameter names are those of the 7.0 built-in type; older releases used `Token` and `To`.
4. Users, your user, Media: add Telegram with "Send to" set to `<CHAT_ID>`. Other users or teams get their own
   chat the same way. Test with the Test button.

Keep the token out of tickets and screenshots. Out-of-band scripts such as the watchdog read it from a 600 file.

## Message template

Files in `templates/telegram/`, loaded with `python scripts/set_telegram_templates.py`:

- subject `🔴 {EVENT.SEVERITY} – {HOST.NAME}` and `🟢 RESOLVED – {HOST.NAME}`
- body: event name, target, host, detail (`{EVENT.OPDATA}`), severity, start time, dashboard link, incident link
- recovery body adds end time and duration

Why not a blanket "DOWN" subject: a certificate that expires in 19 days is a Warning, not an outage, and a
subject that says DOWN makes the reader open a ticket for the wrong thing. The trigger name in the body carries
the cause, the subject carries the weight.

Make `{EVENT.OPDATA}` useful. For the site trigger it holds the web scenario error, via the second item in the
expression (`length(last(/Template/web.test.error[Availability]))>=0` makes `{ITEM.LASTVALUE2}` available).

## Who gets what

Two actions are enough.

| Action | Condition | Why |
|---|---|---|
| Notify (High and above) | severity at least High, OR trigger tag `notify=telegram` | the formula is `A or B`; the tag lets a Warning through on purpose |
| Disk space critical | trigger name contains "Space is critically low" AND "FS [" | agent filesystem triggers are Average, so action 1 ignores them |

Action conditions on a tag value use condition type 26 in the API (value is the tag value, value2 the tag
name). Open problems keep the tags they had when raised, so a newly tagged trigger does not alert retroactively.
Every new trigger that must reach Telegram needs the tag, or High severity. `scripts/add_disk_alert_action.py`
creates the second action.

Add a third for the proxy: trigger "proxy last seen" above 600 seconds, evaluated by the server, so it still
fires when the proxy host itself is gone.

## Thresholds that worked

| Signal | Warning | High | Notes |
|---|---|---|---|
| Site down | n/a | 3 failed runs of 1 minute | one failed run is usually noise |
| TLS certificate days | below 21 | below 7 | Warning tagged `notify=telegram` |
| Domain days | below 45 | below 25 | registrars need time to renew |
| Disk used (agent) | stock "low" trigger, graph | stock "critically low" (Average) via the disk action | alert on fill rate if you can |
| CPU | graph only | none | alert on sustained load, not spikes |
| Proxy last seen | n/a | above 600 s | evaluated by the server |

## Avoiding noise

- Require several consecutive failures with `count(item,#3,"gt",0)=3` instead of reacting to a single sample (unlike `min(...,#3)`, it does not fire on the first sample of a new host).
- Keep Warning and High ranges separate so the Warning closes when High fires; use trigger dependencies for
  real cause and effect, such as service checks depending on the host being up.
- Do not alert on "no data" for things that run hourly unless the window is a full day.
- Use maintenance windows for planned work; set "pause suppressed" on actions.
- Repeat unresolved problems at most hourly (escalation step of 1h) and send the recovery.
- One chat for incidents. Reports and summaries go elsewhere.
- Review once a month: what fired, what was ignored, remove or retune whatever was ignored twice.

## Why a VM at 97 percent disk or RAM may be normal

On an ESXi host, "disk percent" in a VM table is datastore allocation (committed over committed plus
uncommitted). Thick provisioned disks stay at 97 to 100 percent forever, regardless of what the guest has
written. "RAM percent" is memory the hypervisor has handed to the VM, which stays high after first touch.
Neither tells you the guest is full. Alert on the guest agent (`vfs.fs.size[/,pused]`, `Memory utilization`),
on datastore free space, and on ballooning or swap. If you must show the columns, say what they mean in the
panel description so nobody pages the on-call over a healthy VM.

## Test and watchdog

Send a test from the media type page, then break something harmless (point a test site at a bad URL) and
confirm both the problem and the recovery message arrive. `deploy/watchdog/watchdog.sh` covers the case where
Zabbix cannot send at all; its token and chat id live in `/etc/watchdog.env`.
