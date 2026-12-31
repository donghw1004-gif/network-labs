#!/usr/bin/env python3
"""Multi-vendor concurrent health inspection script (Nornir + Netmiko + TextFSM + Rich)."""
import os
import re
from nornir import InitNornir
from nornir_netmiko.tasks import netmiko_send_command
from rich.console import Console
from rich.table import Table

NORNIR_CONFIG = os.environ.get("NORNIR_CONFIG", "ansible/inventories/nornir/config.yaml")


def count_nxos_evpn_peers(raw_text: str) -> str:
    match = re.search(r"L2VPN EVPN config peers\s+(\d+),\s+capable peers\s+(\d+)", raw_text)
    if match:
        return f"EVPN {match.group(2)}/{match.group(1)}"
    return "-"


def count_eos_evpn_peers(raw_text: str) -> str:
    peers = re.findall(r"^\s*\d+\.\d+\.\d+\.\d+\s+4\s+\d+\s+.*$", raw_text, re.M)
    estab = [p for p in peers if "Estab" in p or "Est" in p]
    return f"EVPN {len(estab)}/{len(peers)}" if peers else "-"


def count_ios_bgp_peers(raw_text: str) -> str:
    peers = re.findall(r"^\s*\d+\.\d+\.\d+\.\d+\s+4\s+\d+\s+.*$", raw_text, re.M)
    return f"BGP {len(peers)}" if peers else "-"


def inspect_host(task):
    platform = task.host.platform
    if platform == "cisco_nxos":
        ver = task.run(netmiko_send_command, command_string="show version", use_textfsm=True).result
        intfs = task.run(netmiko_send_command, command_string="show ip interface brief vrf all", use_textfsm=True).result
        bgp_raw = task.run(netmiko_send_command, command_string="show bgp l2vpn evpn summary").result
        os_ver = ver[0].get("os", "NX-OS").split()[0] if isinstance(ver, list) and ver else "NX-OS"
        up_cnt = sum(
            1 for i in intfs
            if isinstance(i, dict) and "up" in str(i.get("proto_status", i.get("status", ""))).lower()
        ) if isinstance(intfs, list) else "-"
        return {"os": f"NX-OS {os_ver}", "up_l3": str(up_cnt), "bgp_peers": count_nxos_evpn_peers(str(bgp_raw))}

    if platform == "arista_eos":
        ver = task.run(netmiko_send_command, command_string="show version", use_textfsm=True).result
        intfs = task.run(netmiko_send_command, command_string="show ip interface brief", use_textfsm=True).result
        bgp_raw = task.run(netmiko_send_command, command_string="show bgp evpn summary").result
        os_ver = ver[0].get("image", "EOS") if isinstance(ver, list) and ver else "EOS"
        up_cnt = sum(
            1 for i in intfs
            if isinstance(i, dict) and "up" in str(i.get("line_protocol", i.get("proto", i.get("status", "")))).lower()
        ) if isinstance(intfs, list) else "-"
        return {"os": f"EOS {os_ver}", "up_l3": str(up_cnt), "bgp_peers": count_eos_evpn_peers(str(bgp_raw))}

    ver = task.run(netmiko_send_command, command_string="show version", use_textfsm=True).result
    intfs = task.run(netmiko_send_command, command_string="show ip interface brief", use_textfsm=True).result
    bgp_raw = task.run(netmiko_send_command, command_string="show ip bgp summary").result
    os_ver = ver[0].get("version", "IOS") if isinstance(ver, list) and ver else "IOS"
    up_cnt = sum(
        1 for i in intfs
        if isinstance(i, dict) and "up" in str(i.get("line_protocol", i.get("proto", i.get("status", "")))).lower()
    ) if isinstance(intfs, list) else "-"
    return {"os": f"IOS {os_ver}", "up_l3": str(up_cnt), "bgp_peers": count_ios_bgp_peers(str(bgp_raw))}


def main() -> None:
    nr = InitNornir(config_file=NORNIR_CONFIG)
    if os.environ.get("NET_USERNAME"):
        nr.inventory.defaults.username = os.environ["NET_USERNAME"]
    if os.environ.get("NET_PASSWORD"):
        nr.inventory.defaults.password = os.environ["NET_PASSWORD"]

    results = nr.run(task=inspect_host)

    table = Table(title="Multi-Vendor EVPN Fabric Health Inspection (Nornir + TextFSM)")
    table.add_column("Device", style="cyan", no_wrap=True)
    table.add_column("Mgmt IP", style="white", no_wrap=True)
    table.add_column("Platform", style="magenta", no_wrap=True)
    table.add_column("OS Version", style="green", no_wrap=True)
    table.add_column("Up L3 Intfs", justify="right")
    table.add_column("BGP / EVPN Peers", justify="right", no_wrap=True)
    table.add_column("Status", justify="center")

    for host, multi_res in results.items():
        h = nr.inventory.hosts[host]
        if multi_res.failed:
            sub_err = next((r.exception for r in multi_res if r.failed and r.exception), multi_res.exception)
            err = str(sub_err).splitlines()[0][:50]
            table.add_row(host, h.hostname, h.platform, err, "-", "-", "[red]FAIL[/red]")
        else:
            d = multi_res.result
            table.add_row(host, h.hostname, h.platform, d["os"], d["up_l3"], d["bgp_peers"], "[bold green]OK[/bold green]")

    Console(width=110).print(table)


if __name__ == "__main__":
    main()
