"""Add the action "Disk space critical -> Telegram". Add-only, idempotent.

Agent filesystem triggers ("FS [/]: Space is critically low") are severity Average, so an action that
only forwards High and above never sends them. This separate action matches them by name and sends
problem and recovery messages to the same users. Set USER_IDS to your alert recipients.
"""
import zbx_lib as z

NAME = "Disk space critical -> Telegram"
MEDIATYPE = "Telegram"  # name of the Telegram media type in Zabbix
USER_IDS = ["1"]  # Zabbix user ids that have a Telegram media entry


def main():
    if z.api("action.get", {"filter": {"name": NAME}, "output": ["actionid"]}):
        print("exists, skipped")
        return
    users = [{"userid": u} for u in USER_IDS]
    # send through the Telegram media type only (not "all media types" of the user)
    mt = z.api("mediatype.get", {"filter": {"name": MEDIATYPE}, "output": ["mediatypeid"]})
    if not mt:
        raise SystemExit(f'media type "{MEDIATYPE}" not found: create it first (docs/telegram-alerts.md)')
    msg = {"default_msg": "1", "mediatypeid": mt[0]["mediatypeid"]}
    res = z.api("action.create", {
        "name": NAME, "eventsource": 0, "status": 0, "esc_period": "1h",
        "pause_suppressed": 1, "notify_if_canceled": 1,
        "filter": {"evaltype": 1, "conditions": [  # AND
            {"conditiontype": 3, "operator": 2, "value": "Space is critically low"},  # trigger name contains
            {"conditiontype": 3, "operator": 2, "value": "FS ["},                     # agent filesystems only
        ]},
        "operations": [{"operationtype": 0, "opmessage": msg, "opmessage_usr": users}],
        "recovery_operations": [{"operationtype": 0, "opmessage": msg, "opmessage_usr": users}],
    })
    print("created", res)


if __name__ == "__main__":
    main()
