# Nexus EVPN-VXLAN & vPC — Design Notes, Verification & Troubleshooting

## 1. Point-to-Point Underlay Addressing (`/31`: Spine = `.0`, Leaf = `.1`)

| Subnet | Endpoint A | Endpoint B | Purpose |
| :--- | :--- | :--- | :--- |
| `10.0.11.0/31` | `SPINE1 E1/1` | `LEAF1 E1/1` | Underlay Fabric |
| `10.0.12.0/31` | `SPINE1 E1/2` | `LEAF2 E1/1` | Underlay Fabric |
| `10.0.13.0/31` | `SPINE1 E1/3` | `BLEAF3 E1/1` | Underlay Fabric |
| `10.0.21.0/31` | `SPINE2 E1/1` | `LEAF1 E1/2` | Underlay Fabric |
| `10.0.22.0/31` | `SPINE2 E1/2` | `LEAF2 E1/2` | Underlay Fabric |
| `10.0.23.0/31` | `SPINE2 E1/3` | `BLEAF3 E1/2` | Underlay Fabric |
| Peer-Link (`Po1`) | `LEAF1 E1/3–4` | `LEAF2 E1/3–4` | vPC Peer-Link |
| `10.255.253.0/30` | `LEAF1 E1/5 (.1)` | `LEAF2 E1/5 (.2)` | vPC Peer-Keepalive (`VRF KEEPALIVE`) |
| `vPC10` | `LEAF1 E1/6` & `LEAF2 E1/6` | `ACC-SW e0/1–2` | Dual-Homed LACP Port-Channel |
| Access | `BLEAF3 E1/6` | `H2 e0/1` | Single-Homed Tenant Host |
| VRF-lite | `BLEAF3 E1/7` | `EXT-R e0/1` | External eBGP Peering |

---

## 2. Verified Operational Milestones

- **Underlay & Management:** Verified management reachability, SSH, LLDP/CDP neighbors, and `/31` point-to-point fabric connectivity across all nodes.
- **Control & Data Plane:** Validated iBGP EVPN (`AS 65000`), L2VNI `10010`, active-active `vPC10` with Anycast VTEP (`10.255.1.100`), L3VNI `50001` (`TENANT-A`), and Border Leaf VRF-lite eBGP.
- **End-to-End Traffic:** Verified full reachability between dual-homed `ACC-SW (10.10.10.11)` ↔ `H2 (10.10.10.12)` and external reachability to `EXT-R (8.8.8.8)`.
- **Multi-Vendor Integration:** Integrated Arista vEOS (`LEAF4`) into the IS-IS underlay and BGP EVPN overlay, verified automatically by [`03-network-automation/tests/test_evpn_fabric.py`](../../03-network-automation/tests/test_evpn_fabric.py).

---

## 3. Documented Lab Pitfalls & Fixes

| # | Pitfall | Root Cause | Fix |
| :---: | :--- | :--- | :--- |
| **1** | N9Kv drops into `loader >` after reload | Missing `boot nxos` variable in startup config | Added `boot nxos bootflash:nxos64-cs.10.5.3.F.bin` to all 5 N9Kv nodes and bootstrap configs. |
| **2** | Jumbo ping `9100 df-bit` fails despite `mtu 9216` on N9Kv | Virtualization host tap bridge enforces `MTU 9000` (`8972 df-bit` passes) | Kept payload/MTU aligned at `<= 9000` when peering with Arista vEOS (or configured `ip ospf mtu-ignore`). |
| **3** | Uplink-failure failover across vPC backup underlay drops L3 traffic | vPC peer-link SVI (`Vlan3900`) requires `layer3 peer-router` for dynamic routing over peer-link | Enabled `layer3 peer-router` under `vpc domain` on both `LEAF1` and `LEAF2`. |
| **4** | IOL `e0/1` remains administratively down after EVE-NG wipe/import | Unaddressed IOL interfaces ignore imported `no shutdown` on cold boot | Explicitly ran `no shutdown` on `H2`, `EXT-R`, and `BLEAF3 E1/7` (`no switchport`). |
