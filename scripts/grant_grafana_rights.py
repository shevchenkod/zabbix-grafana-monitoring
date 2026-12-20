"""Give the Grafana data source user group read access to every host group.

Grafana shows "No data" for hosts in host groups the data source user cannot read. Groups that are
created later (new client groups, VMware discovery groups) are invisible until this runs, so run it
after onboarding anything new.

WARNING: usergroup.update REPLACES the group's host group rights with the list built here.
Use a dedicated read-only user group for Grafana, not a group that has other rights.
"""
import os

import zbx_lib as z

GROUP = os.environ.get("GRAFANA_USERGROUP", "Grafana read-only")


def main():
    ug = z.api("usergroup.get", {"filter": {"name": GROUP}, "output": ["usrgrpid"]})[0]["usrgrpid"]
    groups = z.api("hostgroup.get", {"output": ["groupid"]})
    z.api("usergroup.update", {"usrgrpid": ug, "hostgroup_rights": [{"id": g["groupid"], "permission": 2} for g in groups]})
    print(f"{GROUP}: read access on {len(groups)} host groups")


if __name__ == "__main__":
    main()
