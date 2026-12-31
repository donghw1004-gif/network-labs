# 04 — Nexus EVPN-VXLAN & vPC Multi-Vendor Data Center Fabric

## Overview

A 9-node multi-vendor **VXLAN EVPN** data center fabric built in EVE-NG combining **5× Cisco Nexus 9000v (`NX-OS 10.5.3`)**, **1× Arista vEOS (`LEAF4`)**, and **3× Cisco IOS (`IOL 17.16`)** devices. Covers Spine-Leaf `/31` point-to-point underlay routing (**IS-IS / OSPF**), **iBGP L2VPN EVPN** (Route Reflector spines), **vPC active-active Anycast VTEP** (`LEAF1` + `LEAF2`), **L2VNI & L3VNI (Symmetric IRB)**, **Border Leaf VRF-lite eBGP** to an external router (`EXT-R`), and automated CI/CD verification.

---

## Network Topology

```text
               SPINE1 (N9Kv)               SPINE2 (N9Kv)
               Lo0 10.255.0.1              Lo0 10.255.0.2
             E1/1  E1/2  E1/3  E1/4      E1/1  E1/2  E1/3  E1/4
              |     |      \     \       /      /     |     |
              +-----+-------+-----X-----+------+------+-----+
              |             |                  |            |
            LEAF1 ======== LEAF2            BLEAF3        LEAF4
         (N9Kv vPC)     (N9Kv vPC)       (N9Kv Border) (Arista vEOS)
        E1/3-4 peer-link  E1/5 KA          E1/6   E1/7
              \            /                |      |
               \          /                 H2    EXT-R
                ACC-SW (vPC10)            (Host) (Lo0 8.8.8.8)
```

---

## Node Inventory

| Device | Platform / OS | Role | Loopback0 (RID) | Loopback1 (VTEP) |
| :--- | :--- | :--- | :--- | :--- |
| **SPINE1** | Cisco Nexus 9000v `10.5.3` | Spine / BGP EVPN Route Reflector | `10.255.0.1/32` | — |
| **SPINE2** | Cisco Nexus 9000v `10.5.3` | Spine / BGP EVPN Route Reflector | `10.255.0.2/32` | — |
| **LEAF1** | Cisco Nexus 9000v `10.5.3` | vPC Leaf Pair (Primary) | `10.255.0.11/32` | `10.255.1.11/32` (+ Anycast `.100`) |
| **LEAF2** | Cisco Nexus 9000v `10.5.3` | vPC Leaf Pair (Secondary) | `10.255.0.12/32` | `10.255.1.12/32` (+ Anycast `.100`) |
| **BLEAF3** | Cisco Nexus 9000v `10.5.3` | Border Leaf (VRF-lite eBGP) | `10.255.0.13/32` | `10.255.1.13/32` |
| **LEAF4** | Arista vEOS `4.35.4M` | Multi-Vendor EVPN Leaf | `10.255.0.14/32` | VTEP (`IS-IS` + `EVPN`) |
| **ACC-SW** | Cisco IOL L2 `17.16` | Dual-Homed Access Switch (`vPC10`) | — | — |
| **H2** | Cisco IOL L3 `17.16` | Single-Homed Tenant Host | — | — |
| **EXT-R** | Cisco IOL L3 `17.16` | External eBGP Peer (`8.8.8.8/32`) | `8.8.8.8/32` | — |

---

## Technologies Used

- **Underlay:** Point-to-point `/31` links (`10.0.11–23.0/31`), `MTU 9000/9216`, IS-IS (`UNDERLAY`) & OSPF / Multicast / Ingress Replication lab tracks.
- **Overlay:** iBGP L2VPN EVPN (`AS 65000`), VXLAN (`NVE`), L2VNI `10010`, L3VNI `50001` (`TENANT-A`), Anycast Gateway.
- **Multi-Homing & Redundancy:** Cisco Nexus vPC (`Port-Channel` peer-link on `E1/3–4`, dedicated `VRF KEEPALIVE` on `E1/5`), Anycast VTEP (`10.255.1.100/32`), `layer3 peer-router` for orphan/uplink-failure backup routing.
- **External Connectivity:** Border Leaf (`BLEAF3`) VRF-lite eBGP peering to `EXT-R`.
- **Multi-Vendor Interop:** Arista vEOS (`LEAF4`) peering IS-IS underlay and BGP EVPN overlay directly with Cisco Nexus spines.

---

## Artifacts & Automation Integration

- **Sanitized Bootstrap Configurations (8 Devices):** [`configurations/`](./configurations/) — clean Day-0 baseline configs (management VRF, SSH, LLDP, `/31` fabric IPs, Loopbacks, vPC keepalive) ready for repeatable protocol builds.
- **Design Notes & Verified Pitfalls:** [`documentation/design-and-troubleshooting.md`](./documentation/design-and-troubleshooting.md)
- **Automated Deployment, Verification & Drift Detection:** This exact 9-node fabric is the live target of [`03-network-automation`](../03-network-automation/), which runs:
  - Ansible multi-vendor configuration backups, declarative VLAN management, and JSON assertions;
  - `pytest` + Nornir 14-assertion suite (`test_evpn_fabric.py`);
  - Nornir + DeepDiff Golden Baseline drift detection (`baseline.py`);
  - Cisco pyATS / Genie pre-/post-change snapshot diffing with noise filtering (`LEAF2` VLAN case study).

---

## Key Takeaways

- **vPC `layer3 peer-router` is essential for underlay backup routing:** During dual-uplink failure drills on `LEAF1` (rerouting via `Vlan3900` over the peer-link), `layer3 peer-router` prevents TTL/routing blackholes across the vPC pair.
- **MTU alignment in virtualized multi-vendor fabrics:** Host Linux tap interfaces default to `MTU 9000` while NX-OS fabric ports use `MTU 9216`; aligning MTU (or configuring `ip ospf mtu-ignore` where needed) avoids silent IGP adjacency stalls when integrating Arista vEOS.
- **Always persist `boot nxos` on virtual Nexus 9000v:** Without explicit `boot nxos bootflash:<image>` saved in startup config, N9Kv nodes can drop to `loader >` after reboot.
