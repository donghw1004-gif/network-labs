# 03 — Network Automation & Continuous Validation

**Ansible | Nornir | pyATS / Genie | pytest | DeepDiff | GitLab CI**

## Overview

A multi-vendor NetDevOps automation and continuous validation suite built against a 9-node **VXLAN EVPN** lab fabric (**5× Cisco NX-OS**, **1× Arista EOS**, **3× Cisco IOS**) plus a **Catalyst 9000 Stack** backup target. It combines declarative configuration management (**Ansible** + **Jinja2**), concurrent operational state collection (**Nornir** + **Netmiko** + **TextFSM**), automated protocol assertions (**pytest**), zero-hardcoding state drift detection (**DeepDiff**), and noise-filtered **Cisco pyATS / Genie** pre-/post-change verification inside a 3-stage **GitLab CI/CD** pipeline.

> **Execution Environment Note:** The automation pipeline was developed and tested in a self-hosted GitLab CE + GitLab Runner environment connected to the local lab fabric. This GitHub repository contains the sanitized source code, fixed CI/CD pipeline configuration, playbooks, test suite, and real sanitized diff outputs.

---

## Automation Architecture & 3-Stage CI/CD Pipeline

```text
  Git Push / Change Trigger (Self-Hosted GitLab)
                        │
        ┌───────────────┴───────────────┐
        ▼                               ▼
  Stage 1: LINT                  Stage 2: VERIFY
  ansible-playbook               ├─ 2A: pytest + Nornir (14 assertions:
  --syntax-check                 │      IS-IS, BGP EVPN, vPC, Arista EOS, eBGP)
  (All YAML playbooks)           └─ 2B: baseline.py diff (Nornir + DeepDiff
                                        against Golden Operational Baseline)
                                        │
                                        ▼
                                 Stage 3: BACKUP
                                 Ansible multi-vendor running-config
                                 backup (NX-OS / IOS / EOS) archived
                                 as GitLab CI Artifacts (30-day retention)
```

![3-Stage GitLab CI/CD Pipeline Passed](./screenshots/07-gitlab-ci-pipeline-passed.jpg)
*Self-hosted GitLab CI/CD Pipeline #7 passing all 3 stages (`lint` → `verify_evpn_fabric` & `verify_golden_baseline` → `backup_all_configs` with downloadable configuration artifacts).*

---

## Case Study: Detecting Configuration Drift on `LEAF2` (pyATS Noise Filtering)

Real network operational state is full of dynamic counters (IS-IS `hold_timer`, LSDB `checksum` / `remaining_lifetime` / `sequence`). Running a naive raw diff between pre-change (`golden/`) and post-change (`after/`) snapshots produces noisy false positives across unaffected switches (`SPINE1`, `SPINE2`, `BLEAF3`).

```text
Baseline Snapshot (pyats learn bgp interface isis routing vlan --output golden)
        │
        ▼
Controlled VLAN 100 Change on LEAF2
        │
        ▼
Post-Change Snapshot (pyats learn ... --output after)
        │
        ▼
Raw Diff (pyats diff golden after --output diff_result)
  └─ 4 diff files: 3 noisy IS-IS timer/LSDB diffs (SPINE1, SPINE2, BLEAF3) + 1 real VLAN diff (LEAF2)
        │
        ▼
Dynamic Field Filtering (exclude hold_timer, checksum, remaining_lifetime, sequence)
        │
        ▼
Actionable Clean Diff (diff_result_clean/diff_vlan_nxos_LEAF2_ops.txt)
  └─ 1 file ONLY — pinpointing exact VLAN 100 creation on LEAF2!
```

### Real Sanitized Output Comparison

**1. Raw Diff Noise (`sample-outputs/nexus/raw-diff/diff_isis_nxos_BLEAF3_ops.txt` — excerpt):**
```diff
--- golden/isis_nxos_BLEAF3_ops.txt
+++ after/isis_nxos_BLEAF3_ops.txt
         SPINE1:
            level:
             level-2:
-             hold_timer: 28
+             hold_timer: 24
        BLEAF3.00-00:
-        checksum: 0xF5ED
+        checksum: 0xF3EE
-        remaining_lifetime: 951
+        remaining_lifetime: 1177
```

**2. Actionable Clean Diff (`sample-outputs/nexus/clean-diff/diff_vlan_nxos_LEAF2_ops.txt`):**
```diff
--- golden/vlan_nxos_LEAF2_ops.txt
+++ after/vlan_nxos_LEAF2_ops.txt
 info:
  vlans:
   configuration:
+   100:
+    ip_igmp_snooping: enabled
+  100:
+   interfaces:
+    index[0]: Port-channel1
+    index[1]: Ethernet1/3
+    index[2]: Ethernet1/4
+   mode: ce
+   name: VLAN0100
+   shutdown: False
+   state: active
+   vlan_id: 100
```

Full sanitized diff artifacts: [`sample-outputs/nexus/raw-diff/`](./sample-outputs/nexus/raw-diff/) vs [`sample-outputs/nexus/clean-diff/`](./sample-outputs/nexus/clean-diff/).

---

## Repository Layout

| Path | Description |
| :--- | :--- |
| [`.gitlab-ci.yml`](./.gitlab-ci.yml) | 3-stage pipeline (`lint` → `verify` → `backup`) with artifact archiving (configure GitLab CI path when running from this subdirectory) |
| [`ansible/playbooks/evpn-vxlan/`](./ansible/playbooks/evpn-vxlan/) | 12 multi-vendor playbooks: full backups, Jinja2 loopback rollout/cleanup, VLAN gather/manage, EVPN/vPC checks, JSON assertions, **SPINE1 graceful maintenance isolate/restore**, and **asymmetric vPC fault injection** |
| [`ansible/playbooks/c9k-stack/`](./ansible/playbooks/c9k-stack/) | Catalyst 9000 Stack IOS-XE configuration backup playbook |
| [`ansible/inventories/`](./ansible/inventories/) | Sanitized Ansible (`nexus/hosts.yml`, `group_vars`, `host_vars`) and Nornir (`nornir/`) inventories |
| [`ansible/templates/nxos_loopback.j2`](./ansible/templates/nxos_loopback.j2) | Jinja2 template for safe `--check --diff` loopback changes |
| [`documentation/change-mop-scenarios.md`](./documentation/change-mop-scenarios.md) | **End-to-End Change & Cutover MOPs**: Scenario A (Multi-vendor service rollout + fault catch + rollback) & Scenario B (Planned `SPINE1` maintenance isolation & zero-drift recovery) |
| [`screenshots/`](./screenshots/) | Verified live terminal & GitLab CI/CD evidence across baseline health checks, asymmetric fault detection, noise-filtered pyATS diffs, zero-outage Spine cutover, and rollback verification |
| [`testbeds/testbed.yml`](./testbeds/testbed.yml) | Sanitized Cisco pyATS/Genie testbed (reads password from `%ENV{NET_PASSWORD}`) + [`pyats_exclude.txt`](./testbeds/pyats_exclude.txt) dynamic-field filter list |
| [`scripts/baseline.py`](./scripts/baseline.py) | Nornir + DeepDiff Golden Operational Baseline tool (`capture` & `diff` subcommands across NX-OS, EOS, IOS with noise stripped at collection time) |
| [`scripts/inspect_lab.py`](./scripts/inspect_lab.py) | Multi-vendor concurrent health inspection table (Nornir + Netmiko + TextFSM + Rich) |
| [`tests/test_evpn_fabric.py`](./tests/test_evpn_fabric.py) | `pytest` + Nornir suite running 14 protocol assertions across IS-IS, BGP L2VPN EVPN, vPC consistency, Arista EOS, and external eBGP |
| [`tests/test_golden_diff.py`](./tests/test_golden_diff.py) | Zero-hardcoding `pytest` test comparing live fabric state against `baselines/golden.json` via DeepDiff |

---

## Quick Start (Lab Usage)

```bash
cd 03-network-automation
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Export lab credentials via environment variables (never hardcode in YAML)
export NET_USERNAME="admin"
export NET_PASSWORD="<your-lab-password>"

# 1. Run Ansible syntax check & backup
ansible-playbook -i ansible/inventories/nexus/hosts.yml ansible/playbooks/evpn-vxlan/01_backup_all.yml

# 2. Run 14-assertion EVPN/vPC/EOS/eBGP pytest verification
pytest -v tests/test_evpn_fabric.py

# 3. Capture & compare Golden Baseline (Nornir + DeepDiff)
python3 scripts/baseline.py capture
python3 scripts/baseline.py diff

# 4. Run Cisco pyATS/Genie pre-/post-change diff with noise filtering
pyats learn bgp interface isis routing vlan --testbed-file testbeds/testbed.yml --output golden
# ... execute controlled change ...
pyats learn bgp interface isis routing vlan --testbed-file testbeds/testbed.yml --output after
pyats diff golden after --exclude hold_timer checksum remaining_lifetime sequence --output diff_clean
```

---

## Enterprise Change & Cutover MOP Scenarios

Full step-by-step runbooks with exact Pre-Check → Dry-Run → Execute → Noise-Filtered Diff → Rollback/Restore commands are documented in [`documentation/change-mop-scenarios.md`](./documentation/change-mop-scenarios.md):

1. **Scenario A — Multi-Vendor Service Rollout, Asymmetric Fault Catch & Rollback:** Provision `VLAN 200/201` across Cisco NX-OS (`LEAF1/LEAF2`) and Arista EOS (`LEAF4`), optionally inject a single-side `LEAF1` omission (`07_vpc_asymmetric_fault_demo.yml`) to prove automated drift detection, complete multi-vendor remediation, verify with noise-filtered `pyats diff`, and confirm `0 diffs` after rollback.
2. **Scenario B — Planned `SPINE1` Maintenance Cutover & Zero-Drift Recovery:** Gracefully drain and isolate `SPINE1` (`06_spine1_maintenance_isolate.yml`: IS-IS `set-overload-bit always` + fabric link shutdown while keeping `mgmt0` online), verify uninterrupted traffic via `SPINE2`, restore `SPINE1` (`06_spine1_maintenance_restore.yml`), and verify 100% return to pre-cutover golden state across all 9 devices.

### Live Verification Highlights

**Pre-Change Multi-Vendor Inspection & 14/14 Protocol Assertions (`Nornir` + `pytest`)**

![Baseline Multi-Vendor Inspection and 14/14 Pytest Passed](./screenshots/01-baseline-inspect-and-pytest.jpg)

**Scenario A — Automated Asymmetric vPC Fault Catch (`LEAF1 DRIFT`, Exit Code 1) & Noise-Filtered `pyATS` Diff (5 Raw → 2 Clean)**

![Scenario A Asymmetric Fault Drift Detected on LEAF1](./screenshots/02-scenario-a-leaf1-fault-drift.jpg)

![Scenario A pyATS Raw vs Clean Diff Comparison](./screenshots/03-scenario-a-pyats-raw-vs-clean-diff.jpg)

**Scenario B — `SPINE1` Isolated (`EVPN 0/4`) with 100% Uninterrupted Data Plane via `SPINE2` (`5/5` East-West & North-South)**

![Scenario B SPINE1 Isolated Single-Spine Data Plane Verification](./screenshots/05-scenario-b-spine1-isolated-ping.jpg)

*See [`documentation/change-mop-scenarios.md`](./documentation/change-mop-scenarios.md) for the full visual walkthrough including rollback & post-cutover zero-drift proofs (`9/9 MATCH` and `0` filtered pyATS diffs).*

---

## Related Lab Topology

- Target 9-node Data Center fabric & bootstrap configs: [`04-nexus-evpn-vxlan-vpc`](../04-nexus-evpn-vxlan-vpc/)
