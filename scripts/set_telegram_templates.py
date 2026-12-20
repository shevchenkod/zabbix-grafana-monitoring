"""Load the message templates from templates/telegram/ into the "Telegram" media type.

Only the trigger-event templates (problem and recovery) are replaced; everything else is kept.
Run from the repository root:  python scripts/set_telegram_templates.py
"""
import pathlib

import zbx_lib as z

ROOT = pathlib.Path(__file__).resolve().parent.parent / "templates" / "telegram"


def read(name):
    return (ROOT / name).read_text(encoding="utf-8").rstrip("\n")


def main():
    mt = z.api("mediatype.get", {"filter": {"name": "Telegram"}, "output": ["mediatypeid"],
                                 "selectMessageTemplates": "extend"})[0]
    out = []
    for m in mt["message_templates"]:
        m = {k: m[k] for k in ("eventsource", "recovery", "subject", "message")}
        if m["eventsource"] == "0" and m["recovery"] == "0":      # trigger, problem
            m["subject"], m["message"] = read("problem.subject.txt"), read("problem.message.txt")
        elif m["eventsource"] == "0" and m["recovery"] == "1":    # trigger, recovery
            m["subject"], m["message"] = read("recovery.subject.txt"), read("recovery.message.txt")
        out.append(m)
    z.api("mediatype.update", {"mediatypeid": mt["mediatypeid"], "message_templates": out})
    print("Telegram message templates updated")


if __name__ == "__main__":
    main()
