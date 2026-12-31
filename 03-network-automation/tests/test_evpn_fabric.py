"""Automated VXLAN EVPN fabric validation suite (pytest + Nornir — 14 assertions)."""
import json
import os
import re
import pytest
from nornir import InitNornir
from nornir_netmiko.tasks import netmiko_send_command

NORNIR_CONFIG = os.environ.get("NORNIR_CONFIG", "ansible/inventories/nornir/config.yaml")
NXOS_HOSTS = ["SPINE1", "SPINE2", "LEAF1", "LEAF2", "BLEAF3"]
VPC_HOSTS = ["LEAF1", "LEAF2"]


def _as_list(obj):
    if obj is None:
        return []
    return [obj] if isinstance(obj, dict) else list(obj)


@pytest.fixture(scope="session")
def fabric_state():
    """Collect fabric operational state concurrently once per pytest session."""
    nr = InitNornir(config_file=NORNIR_CONFIG)
    if os.environ.get("NET_USERNAME"):
        nr.inventory.defaults.username = os.environ["NET_USERNAME"]
    if os.environ.get("NET_PASSWORD"):
        nr.inventory.defaults.password = os.environ["NET_PASSWORD"]

    data = {}

    def collect(task):
        p = task.host.platform
        res = {}
        if p == "cisco_nxos":
            res["isis"] = json.loads(
                task.run(netmiko_send_command, command_string="show isis adjacency | json").result
            )
            res["evpn"] = json.loads(
                task.run(netmiko_send_command, command_string="show bgp l2vpn evpn summary | json").result
            )
            if task.host.name in VPC_HOSTS:
                res["vpc"] = json.loads(
                    task.run(netmiko_send_command, command_string="show vpc brief | json").result
                )
        elif p == "arista_eos":
            res["isis"] = json.loads(
                task.run(netmiko_send_command, command_string="show isis neighbors | json").result
            )
            res["evpn"] = json.loads(
                task.run(netmiko_send_command, command_string="show bgp evpn summary | json").result
            )
        elif task.host.name == "EXT-R":
            res["bgp_raw"] = task.run(
                netmiko_send_command, command_string="show ip bgp summary"
            ).result
        return res

    target_nr = nr.filter(filter_func=lambda h: h.name in NXOS_HOSTS + ["LEAF4", "EXT-R"])
    agg = target_nr.run(task=collect)
    for host, mres in agg.items():
        assert not mres.failed, f"State collection failed on {host}: {mres.exception}"
        data[host] = mres.result
    return data


@pytest.mark.parametrize("host", NXOS_HOSTS)
def test_nxos_isis_underlay(fabric_state, host):
    """Verify all NX-OS IS-IS underlay adjacencies are UP and meet expected count."""
    adjs = _as_list(
        fabric_state[host]["isis"]["TABLE_process_tag"]["ROW_process_tag"]
        ["TABLE_vrf"]["ROW_vrf"]["TABLE_process_adj"]["ROW_process_adj"]
    )
    up_peers = [a["adj-sys-name-out"] for a in adjs if a.get("adj-state-out") == "UP"]
    expected_min = 4 if host.startswith("SPINE") else 2
    assert len(up_peers) >= expected_min, f"{host} IS-IS UP={up_peers}, expected >={expected_min}"


@pytest.mark.parametrize("host", NXOS_HOSTS)
def test_nxos_evpn_overlay(fabric_state, host):
    """Verify all NX-OS BGP L2VPN EVPN overlay peers are Established."""
    peers = _as_list(
        fabric_state[host]["evpn"]["TABLE_vrf"]["ROW_vrf"]
        ["TABLE_af"]["ROW_af"]["TABLE_saf"]["ROW_saf"]["TABLE_neighbor"]["ROW_neighbor"]
    )
    estab = [p["neighborid"] for p in peers if p.get("state") == "Established"]
    expected = 4 if host.startswith("SPINE") else 2
    assert len(estab) == expected, f"{host} EVPN Established={estab}, expected={expected}"


@pytest.mark.parametrize("host", VPC_HOSTS)
def test_nxos_vpc_health(fabric_state, host):
    """Verify LEAF1 / LEAF2 vPC Peer-Link, Keepalive, and Type-1/Type-2 consistency."""
    vpc = fabric_state[host]["vpc"]
    assert vpc["vpc-peer-status"] == "peer-ok"
    assert vpc["vpc-peer-keepalive-status"] == "peer-alive"
    assert vpc["vpc-peer-consistency"] == "consistent"
    assert vpc["vpc-type-2-consistency"] == "consistent"


def test_eos_leaf4_isis_and_evpn(fabric_state):
    """Verify Arista vEOS (LEAF4) IS-IS underlay and BGP EVPN overlay health."""
    isis_nbrs = fabric_state["LEAF4"]["isis"]["vrfs"]["default"]["isisInstances"]["UNDERLAY"]["neighbors"]
    up_isis = [
        adj["hostname"]
        for nbr in isis_nbrs.values()
        for adj in nbr.get("adjacencies", [])
        if adj.get("state") == "up"
    ]
    assert len(up_isis) == 2, f"LEAF4 IS-IS UP={up_isis}"

    evpn_peers = fabric_state["LEAF4"]["evpn"]["vrfs"]["default"]["peers"]
    estab = [ip for ip, info in evpn_peers.items() if info.get("peerState") == "Established"]
    assert len(estab) == 2, f"LEAF4 EVPN Established={estab}"


def test_ext_router_ebgp(fabric_state):
    """Verify external router EXT-R maintains an Established eBGP session with BLEAF3."""
    raw = fabric_state["EXT-R"]["bgp_raw"]
    match = re.search(r"172\.31\.0\.1\s+4\s+65003\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\S+\s+(\d+)", raw)
    assert match is not None, f"EXT-R eBGP neighbor 172.31.0.1 not Established:\n{raw}"
