#!/usr/bin/env python3
"""
Golden Operational Baseline tool (Nornir + DeepDiff) for multi-vendor EVPN fabrics.

Strips dynamic counters (IS-IS hold-times, BGP uptime, route age) at collection time
so DeepDiff reports only actionable operational drift across Cisco NX-OS, Arista EOS,
and Cisco IOS devices.

Usage:
    export NET_USERNAME="admin"
    export NET_PASSWORD="<your-lab-password>"
    python3 scripts/baseline.py capture
    python3 scripts/baseline.py diff
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

from deepdiff import DeepDiff
from nornir import InitNornir
from nornir_netmiko.tasks import netmiko_send_command
from rich.console import Console
from rich.table import Table

DEFAULT_BASELINE = Path("baselines/golden.json")
NORNIR_CONFIG = os.environ.get("NORNIR_CONFIG", "ansible/inventories/nornir/config.yaml")
VPC_HOSTS = {"LEAF1", "LEAF2"}


def _as_list(obj):
    if obj is None:
        return []
    return [obj] if isinstance(obj, dict) else list(obj)


def _init_nornir():
    nr = InitNornir(config_file=NORNIR_CONFIG)
    username = os.environ.get("NET_USERNAME")
    password = os.environ.get("NET_PASSWORD")
    if username:
        nr.inventory.defaults.username = username
    if password:
        nr.inventory.defaults.password = password
    return nr


def _collect_nxos(task) -> dict:
    # 1. Layer 3 interfaces (normalized: VRF, IP, admin/link/proto state)
    intf_raw = json.loads(
        task.run(netmiko_send_command, command_string="show ip interface brief vrf all | json").result
    )
    interfaces = {}
    for row in _as_list(intf_raw.get("TABLE_intf", {}).get("ROW_intf")):
        interfaces[row["intf-name"]] = {
            "vrf": row.get("vrf-name-out", ""),
            "ip": row.get("prefix", ""),
            "state": f"{row.get('admin-state')}/{row.get('link-state')}/{row.get('proto-state')}",
        }

    # 2. IS-IS adjacencies (excludes dynamic hold-timer)
    isis_raw = json.loads(
        task.run(netmiko_send_command, command_string="show isis adjacency | json").result
    )
    isis_neighbors = {}
    for adj in _as_list(
        isis_raw.get("TABLE_process_tag", {})
        .get("ROW_process_tag", {})
        .get("TABLE_vrf", {})
        .get("ROW_vrf", {})
        .get("TABLE_process_adj", {})
        .get("ROW_process_adj")
    ):
        isis_neighbors[adj["adj-sys-name-out"]] = {
            "interface": adj.get("adj-intf-name-out", ""),
            "state": adj.get("adj-state-out", ""),
        }

    # 3. BGP L2VPN EVPN peers (excludes uptime and packet counters)
    evpn_raw = json.loads(
        task.run(netmiko_send_command, command_string="show bgp l2vpn evpn summary | json").result
    )
    evpn_peers = {}
    for peer in _as_list(
        evpn_raw.get("TABLE_vrf", {})
        .get("ROW_vrf", {})
        .get("TABLE_af", {})
        .get("ROW_af", {})
        .get("TABLE_saf", {})
        .get("ROW_saf", {})
        .get("TABLE_neighbor", {})
        .get("ROW_neighbor")
    ):
        evpn_peers[peer["neighborid"]] = {
            "as": str(peer.get("neighboras", "")),
            "state": peer.get("state", ""),
        }

    # 4. VLAN inventory
    vlan_raw = json.loads(
        task.run(netmiko_send_command, command_string="show vlan brief | json").result
    )
    vlans = {}
    for v in _as_list(vlan_raw.get("TABLE_vlanbriefxbrief", {}).get("ROW_vlanbriefxbrief")):
        vlans[str(v["vlanshowbr-vlanid"])] = {
            "name": v.get("vlanshowbr-vlanname", ""),
            "state": v.get("vlanshowbr-vlanstate", ""),
        }

    # 5. Default VRF route prefixes (excludes route uptime)
    route_raw = json.loads(
        task.run(netmiko_send_command, command_string="show ip route | json").result
    )
    prefixes = sorted(
        {
            r["ipprefix"]
            for r in _as_list(
                route_raw.get("TABLE_vrf", {})
                .get("ROW_vrf", {})
                .get("TABLE_addrf", {})
                .get("ROW_addrf", {})
                .get("TABLE_prefix", {})
                .get("ROW_prefix")
            )
            if "ipprefix" in r
        }
    )

    state = {
        "platform": "cisco_nxos",
        "interfaces": interfaces,
        "isis_neighbors": isis_neighbors,
        "evpn_peers": evpn_peers,
        "vlans": vlans,
        "routes_default": prefixes,
    }

    # 6. vPC state (LEAF1 / LEAF2 only)
    if task.host.name in VPC_HOSTS:
        vpc_raw = json.loads(
            task.run(netmiko_send_command, command_string="show vpc brief | json").result
        )
        state["vpc"] = {
            "domain": str(vpc_raw.get("vpc-domain-id", "")),
            "role": vpc_raw.get("vpc-role", ""),
            "peer_status": vpc_raw.get("vpc-peer-status", ""),
            "keepalive": vpc_raw.get("vpc-peer-keepalive-status", ""),
            "consistency": vpc_raw.get("vpc-peer-consistency", ""),
            "type2_consistency": vpc_raw.get("vpc-type-2-consistency", ""),
        }
    return state


def _collect_eos(task) -> dict:
    intf_raw = json.loads(
        task.run(netmiko_send_command, command_string="show ip interface brief | json").result
    )
    interfaces = {}
    for name, info in intf_raw.get("interfaces", {}).items():
        ip_obj = info.get("interfaceAddress", {}).get("ipAddr", {})
        ip_str = f"{ip_obj['address']}/{ip_obj['maskLen']}" if ip_obj.get("address") else "unassigned"
        interfaces[name] = {
            "ip": ip_str,
            "state": f"{info.get('interfaceStatus')}/{info.get('lineProtocolStatus')}",
        }

    isis_raw = json.loads(
        task.run(netmiko_send_command, command_string="show isis neighbors | json").result
    )
    isis_neighbors = {}
    for nbr in (
        isis_raw.get("vrfs", {})
        .get("default", {})
        .get("isisInstances", {})
        .get("UNDERLAY", {})
        .get("neighbors", {})
        .values()
    ):
        for adj in nbr.get("adjacencies", []):
            isis_neighbors[adj["hostname"]] = {
                "interface": adj.get("interfaceName", ""),
                "state": adj.get("state", ""),
            }

    evpn_raw = json.loads(
        task.run(netmiko_send_command, command_string="show bgp evpn summary | json").result
    )
    evpn_peers = {
        ip: {"as": str(p.get("asn", "")), "state": p.get("peerState", "")}
        for ip, p in evpn_raw.get("vrfs", {}).get("default", {}).get("peers", {}).items()
    }

    vlan_raw = json.loads(
        task.run(netmiko_send_command, command_string="show vlan brief | json").result
    )
    vlans = {
        str(vid): {"name": v.get("name", ""), "state": v.get("status", "")}
        for vid, v in vlan_raw.get("vlans", {}).items()
    }

    route_raw = json.loads(
        task.run(netmiko_send_command, command_string="show ip route | json").result
    )
    prefixes = sorted(route_raw.get("vrfs", {}).get("default", {}).get("routes", {}).keys())

    return {
        "platform": "arista_eos",
        "interfaces": interfaces,
        "isis_neighbors": isis_neighbors,
        "evpn_peers": evpn_peers,
        "vlans": vlans,
        "routes_default": prefixes,
    }


def _collect_ios(task) -> dict:
    intfs = task.run(
        netmiko_send_command, command_string="show ip interface brief", use_textfsm=True
    ).result
    interfaces = {}
    if isinstance(intfs, list):
        for row in intfs:
            interfaces[row["interface"]] = {
                "ip": row.get("ip_address", ""),
                "state": f"{row.get('status')}/{row.get('proto')}",
            }

    route_raw = task.run(netmiko_send_command, command_string="show ip route").result
    prefixes = sorted(set(re.findall(r"\b\d+\.\d+\.\d+\.\d+/\d+\b", str(route_raw))))

    bgp_raw = str(task.run(netmiko_send_command, command_string="show ip bgp summary").result)
    bgp_peers = {}
    for match in re.finditer(
        r"^\s*(\d+\.\d+\.\d+\.\d+)\s+4\s+(\d+)\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\S+\s+(\S+)",
        bgp_raw,
        re.M,
    ):
        peer_ip, asn, last_col = match.groups()
        bgp_peers[peer_ip] = {
            "as": asn,
            "state": "Established" if last_col.isdigit() else last_col,
        }

    return {
        "platform": "cisco_ios",
        "interfaces": interfaces,
        "bgp_peers": bgp_peers,
        "routes_default": prefixes,
    }


def collect_fabric_snapshot() -> dict:
    nr = _init_nornir()

    def dispatch(task):
        if task.host.platform == "cisco_nxos":
            return _collect_nxos(task)
        if task.host.platform == "arista_eos":
            return _collect_eos(task)
        return _collect_ios(task)

    agg = nr.run(task=dispatch)
    snapshot = {}
    for host, mres in agg.items():
        if mres.failed:
            raise RuntimeError(f"Collection failed on {host}: {mres.exception}")
        snapshot[host] = mres.result
    return dict(sorted(snapshot.items()))


def cmd_capture(output_path: Path) -> None:
    console = Console(width=110)
    console.print("[bold cyan]Collecting noise-filtered golden state across 9 devices...[/bold cyan]")
    snap = collect_fabric_snapshot()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n")

    table = Table(title=f"Golden Baseline Saved -> {output_path}")
    table.add_column("Device", style="cyan")
    table.add_column("Platform", style="magenta")
    table.add_column("Intfs", justify="right")
    table.add_column("IS-IS", justify="right")
    table.add_column("EVPN/BGP", justify="right")
    table.add_column("VLANs", justify="right")
    table.add_column("Routes", justify="right")

    for host, d in snap.items():
        isis_cnt = str(len(d.get("isis_neighbors", {}))) if "isis_neighbors" in d else "-"
        bgp_cnt = str(len(d.get("evpn_peers", d.get("bgp_peers", {}))))
        vlan_cnt = str(len(d.get("vlans", {}))) if "vlans" in d else "-"
        table.add_row(
            host,
            d["platform"],
            str(len(d["interfaces"])),
            isis_cnt,
            bgp_cnt,
            vlan_cnt,
            str(len(d["routes_default"])),
        )
    console.print(table)


def cmd_diff(baseline_path: Path) -> None:
    console = Console(width=110)
    if not baseline_path.exists():
        console.print(f"[red]Baseline file {baseline_path} not found. Run `capture` first.[/red]")
        sys.exit(2)

    golden = json.loads(baseline_path.read_text())
    console.print(f"[bold cyan]Comparing live fabric state against {baseline_path} via DeepDiff...[/bold cyan]")
    live = collect_fabric_snapshot()

    table = Table(title=f"Fabric Drift Report (Baseline: {baseline_path})")
    table.add_column("Device", style="cyan", no_wrap=True)
    table.add_column("Status", justify="center", no_wrap=True)
    table.add_column("Drift Details (Golden vs Live)")

    has_drift = False
    for host in sorted(set(golden.keys()) | set(live.keys())):
        diff = DeepDiff(golden.get(host, {}), live.get(host, {}), ignore_order=True)
        if not diff:
            table.add_row(host, "[bold green]MATCH[/bold green]", "100% match with golden baseline")
        else:
            has_drift = True
            table.add_row(host, "[bold red]DRIFT[/bold red]", diff.to_json(indent=2))

    console.print(table)
    if has_drift:
        console.print("[bold red]Drift detected! Exiting with code 1.[/bold red]")
        sys.exit(1)
    console.print("[bold green]All 9 devices match the golden baseline with zero drift.[/bold green]")


def main() -> None:
    parser = argparse.ArgumentParser(description="Golden Operational Baseline capture & drift diff tool")
    sub = parser.add_subparsers(dest="action", required=True)

    p_cap = sub.add_parser("capture", help="Capture golden operational baseline to JSON")
    p_cap.add_argument("-o", "--output", type=Path, default=DEFAULT_BASELINE)

    p_diff = sub.add_parser("diff", help="Compare live operational state against golden baseline")
    p_diff.add_argument("-b", "--baseline", type=Path, default=DEFAULT_BASELINE)

    args = parser.parse_args()
    if args.action == "capture":
        cmd_capture(args.output)
    else:
        cmd_diff(args.baseline)


if __name__ == "__main__":
    main()
