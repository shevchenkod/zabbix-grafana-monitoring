# ESXi and vSphere

Standalone ESXi hosts and vCenter are monitored without agents through the built-in "VMware" template. The
proxy talks to the SDK endpoint over HTTPS, so the proxy must reach port 443 of the host, and
`ZBX_STARTVMWARECOLLECTORS` must be set on it (see `deploy/proxy/docker-compose.yml`).

## Read-only account

Create a dedicated local user on each ESXi host, never reuse root.

1. Host Client, Manage, Security and users, Users, Add user: `zabbix-ro` with a long random password.
2. Host Client, root of the inventory, Actions, Permissions, Add user: `zabbix-ro`, role Read-only,
   "Propagate to all children" ticked.
3. Log in once as `zabbix-ro` to confirm it can see hosts, VMs and datastores.

The same can be scripted with the vSphere API (`AccountManager.CreateUser`, then `SetEntityPermissions` with the
built-in ReadOnly role on the root folder). Store the password as a secret macro, never in a template.

## Add the host in Zabbix

| Field | Value |
|---|---|
| Host name | `esxi-01` |
| Monitored by | the proxy that can reach it |
| Template | "VMware" |
| Macro `{$VMWARE.URL}` | `https://esxi-01.example.com/sdk` |
| Macro `{$VMWARE.USERNAME}` | `zabbix-ro` |
| Macro `{$VMWARE.PASSWORD}` | secret text macro |

Discovery then creates hosts for the hypervisor and every VM, in groups created by the host prototypes. Expect
many items; check the database disk after a big rollout and re-estimate history size.

Also link a plain ping template to the same ESXi host that Grafana reads, or its card shows "no ping".

## Things that behave oddly

- Standalone ESXi has no vCenter health API. The item "Get overall health VC state" fails with a TLS or
  `unexpected eof` error every minute. Disable that item and its two triggers on standalone hosts.
- A certificate error from the VMware collector comes from the TLS verify macro. Set the host macro
  `{$HTTP.TLS.VERIFY}` to `none` for hosts with self-signed certificates, or install a proper certificate.
- ESXi behind NAT reports its VMkernel IP, which makes the discovered "Hypervisor ping" useless. Disable it and
  link a small template with a simple check `icmpping[<public IP>,3]` named the same, so dashboards still get a
  value. Templates can be linked to discovered hosts even though their interfaces are read-only.
- Snapshot items show backup software's temporary snapshots at night. They disappear on their own, do not
  delete them during a backup window.
- Grafana "No data" for the new hosts: the data source user cannot read the discovery host groups. Run
  `scripts/grant_grafana_rights.py` after each discovery round.

## Reading the numbers

Two numbers in a VM table look alarming and usually are not.

- VM disk percent is datastore allocation: committed divided by committed plus uncommitted. Thick provisioned
  disks sit at 97 to 100 percent forever. Real guest fill comes from the guest agent (`vfs.fs.size[/,pused]`).
- VM RAM percent is memory the host holds for the VM. After first touch it stays high, whatever the guest does.
  Zero ballooning and swapping means the host is not under memory pressure right now; check CPU ready,
  storage latency and trends as well before calling the host healthy.

Alert on the guest agent's own disk and memory items, plus datastore free space and host-level memory pressure
(ballooning, swapping), not on those two columns. See [telegram-alerts.md](telegram-alerts.md).
