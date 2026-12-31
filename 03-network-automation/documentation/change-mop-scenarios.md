# Enterprise Change & Cutover MOP Scenarios (EVPN-VXLAN Fabric)

This guide defines two production-style **Method of Procedure (MOP)** workflows for the 9-node multi-vendor VXLAN EVPN fabric (`5× Cisco NX-OS`, `1× Arista EOS`, `3× Cisco IOS`). Both scenarios demonstrate closed-loop change engineering:

**Pre-Change Baseline → Dry-Run → Controlled Change / Cutover → Noise-Filtered Diff & Automated Assertions → Rollback / Restore Zero-Drift Verification.**

---

## Reusable Noise-Filter List for `pyats diff`

Dynamic fields (IS-IS `hold_timer`, LSDB `checksum`/`remaining_lifetime`/`sequence`, BGP `uptime`/packet counters, interface counters) always change between snapshots and mask real drift. Filter them consistently using:

```bash
EXCLUDE_KEYS=$(grep -v '^#' testbeds/pyats_exclude.txt | grep -v '^$' | tr '\n' ' ')
```

---

## Scenario A: Multi-Vendor Service Rollout, Asymmetric Fault Catch & Rollback

**Business Objective:** Provision new tenant service VLANs (`VLAN 200 ANSIBLE_WEB`, `VLAN 201 ANSIBLE_DB`) consistently across the Cisco NX-OS vPC pair (`LEAF1`, `LEAF2`) and Arista EOS (`LEAF4`), prove that automated validation catches a single-side provisioning mistake, verify zero unintended impact across all 9 devices, and validate a clean rollback with zero drift.

### Step-by-Step MOP Execution

```bash
cd 03-network-automation
export NET_USERNAME="admin"
export NET_PASSWORD="<your-lab-password>"
EXCLUDE_KEYS=$(grep -v '^#' testbeds/pyats_exclude.txt | grep -v '^$' | tr '\n' ' ')

# 1. Pre-Change Backup, Protocol Health & Golden Baseline
ansible-playbook ansible/playbooks/evpn-vxlan/01_backup_all.yml
pytest -v tests/test_evpn_fabric.py
python3 scripts/baseline.py capture -o baselines/pre_change.json
pyats learn bgp interface isis routing vlan --testbed-file testbeds/testbed.yml --output snapshots/scA_pre

# 2. Dry-Run Preview (Zero Device Changes)
ansible-playbook ansible/playbooks/evpn-vxlan/04_vlans_manage.yml --check --diff

# 3. Optional Fault Injection: Provision LEAF1 Only (Simulates Human Omission on vPC Peer)
ansible-playbook ansible/playbooks/evpn-vxlan/07_vpc_asymmetric_fault_demo.yml
python3 scripts/baseline.py diff -b baselines/pre_change.json
# Expected: DRIFT detected ONLY on LEAF1 (missing on LEAF2 & LEAF4) -> exits with code 1

# 4. Controlled Multi-Vendor Rollout (Remediate Across LEAF1, LEAF2 & Arista LEAF4)
ansible-playbook ansible/playbooks/evpn-vxlan/04_vlans_manage.yml

# 5. Post-Change Verification & Noise-Filtered Diff
pytest -v tests/test_evpn_fabric.py
python3 scripts/baseline.py diff -b baselines/pre_change.json
pyats learn bgp interface isis routing vlan --testbed-file testbeds/testbed.yml --output snapshots/scA_post
pyats diff snapshots/scA_pre snapshots/scA_post --output snapshots/scA_diff_raw
pyats diff snapshots/scA_pre snapshots/scA_post --exclude $EXCLUDE_KEYS --output snapshots/scA_diff_clean
# Expected: scA_diff_clean isolates ONLY VLAN 200/201 additions on LEAF1, LEAF2, and LEAF4

# 6. Controlled Rollback & Zero-Drift Verification
ansible-playbook ansible/playbooks/evpn-vxlan/04_vlans_manage.yml -e vlan_state=deleted
python3 scripts/baseline.py diff -b baselines/pre_change.json
# Expected: All 9 devices 100% MATCH (exit code 0)
pyats learn bgp interface isis routing vlan --testbed-file testbeds/testbed.yml --output snapshots/scA_rollback
pyats diff snapshots/scA_pre snapshots/scA_rollback --exclude $EXCLUDE_KEYS --output snapshots/scA_diff_rollback
# Expected: Zero actionable differences between pre_change and rollback
```

---

## Scenario B: Planned `SPINE1` Maintenance Cutover & Zero-Drift Recovery

**Business Objective:** Gracefully isolate `SPINE1` for a planned NX-OS upgrade or hardware replacement while verifying that `SPINE2` carries 100% of east-west (`ACC-SW ↔ H2`) and north-south (`EXT-R 8.8.8.8`) traffic without outage, then restore `SPINE1` and prove mathematically via `pytest`, `DeepDiff`, and `pyATS` that the entire 9-node fabric returned to its exact pre-maintenance golden state.

### Step-by-Step MOP Execution

```bash
cd 03-network-automation
export NET_USERNAME="admin"
export NET_PASSWORD="<your-lab-password>"
EXCLUDE_KEYS=$(grep -v '^#' testbeds/pyats_exclude.txt | grep -v '^$' | tr '\n' ' ')

# 1. Pre-Cutover Baseline (Start continuous ping on ACC-SW -> H2 and EXT-R 8.8.8.8)
ansible-playbook ansible/playbooks/evpn-vxlan/01_backup_all.yml
pytest -v tests/test_evpn_fabric.py
python3 scripts/baseline.py capture -o baselines/pre_cutover.json
pyats learn bgp interface isis routing vlan --testbed-file testbeds/testbed.yml --output snapshots/scB_pre

# 2. Dry-Run & Execute Graceful SPINE1 Maintenance Isolation
#    Sets IS-IS `set-overload-bit always` (NX-OS syntax) -> pauses 5s for SPF drain -> shuts down Ethernet1/1-4 (mgmt0 stays UP)
ansible-playbook ansible/playbooks/evpn-vxlan/06_spine1_maintenance_isolate.yml --check --diff
ansible-playbook ansible/playbooks/evpn-vxlan/06_spine1_maintenance_isolate.yml

# 3. During-Maintenance Verification (Confirm Traffic Stays Up on SPINE2 & Observe Expected Diff)
python3 scripts/inspect_lab.py
pyats learn bgp interface isis routing --testbed-file testbeds/testbed.yml --output snapshots/scB_during
pyats diff snapshots/scB_pre snapshots/scB_during --exclude $EXCLUDE_KEYS --output snapshots/scB_diff_during
# Expected:
#   - Continuous ping between ACC-SW <-> H2 and EXT-R (8.8.8.8) stays reachable via SPINE2
#   - scB_diff_during explicitly shows SPINE1 adjacencies/EVPN sessions down while SPINE2 remains 100% healthy

# 4. Restore SPINE1 & Wait for Full Control Plane Reconvergence
ansible-playbook ansible/playbooks/evpn-vxlan/06_spine1_maintenance_restore.yml

# 5. Post-Cutover Zero-Drift Acceptance (All 9 Devices Must Return to Exact Golden State)
pytest -v tests/test_evpn_fabric.py
# Expected: 14 / 14 PASSED (all IS-IS, EVPN, vPC, Arista EOS, and eBGP peers fully restored)
python3 scripts/baseline.py diff -b baselines/pre_cutover.json
# Expected: All 9 devices 100% MATCH (zero residual routing or neighbor drift)
pyats learn bgp interface isis routing vlan --testbed-file testbeds/testbed.yml --output snapshots/scB_post
pyats diff snapshots/scB_pre snapshots/scB_post --exclude $EXCLUDE_KEYS --output snapshots/scB_diff_post
# Expected: Zero actionable differences between pre-cutover and post-cutover snapshots
```

---

## Verified Live Lab Execution Results (9-Node Fabric)

Both MOPs were executed end-to-end against the live 9-node multi-vendor fabric (`5× Cisco NX-OS 10.5(3)`, `1× Arista EOS 4.35.4M`, `3× Cisco IOS 17.16.1a`):

| Scenario | Stage | Observed Live Verification Result | Archived Artifacts & Evidence |
| :--- | :--- | :--- | :--- |
| **Baseline** | Pre-Check Health | `inspect_lab.py` **9/9 OK**; `pytest` **14/14 PASSED** (`2.28s`) across IS-IS, EVPN, vPC, Arista EOS, and eBGP | [`01-baseline-inspect-and-pytest.jpg`](../screenshots/01-baseline-inspect-and-pytest.jpg) |
| **Scenario A** | Asymmetric Fault Catch | `07_vpc_asymmetric_fault_demo.yml` (`LEAF1` only) → `baseline.py diff` flagged **`DRIFT` on `LEAF1` ONLY** (`VLAN 200/201` added, exit code `1`) | [`02-scenario-a-leaf1-fault-drift.jpg`](../screenshots/02-scenario-a-leaf1-fault-drift.jpg) |
| **Scenario A** | Multi-Vendor Rollout & Noise Filter | `pytest` **14/14 PASSED**; `pyats diff` raw = **5 files** (3 noisy IS-IS timer files + 2 VLAN files) → filtered clean = **2 files ONLY** (`LEAF1`, `LEAF2` VLAN 200/201); `DeepDiff` confirmed symmetric addition across `LEAF1`, `LEAF2`, and Arista `LEAF4` | [`03-scenario-a-pyats-raw-vs-clean-diff.jpg`](../screenshots/03-scenario-a-pyats-raw-vs-clean-diff.jpg) & [`sample-outputs/nexus/scenario-a/`](../sample-outputs/nexus/scenario-a/) |
| **Scenario A** | Rollback Zero-Drift | `baseline.py diff` = **9/9 MATCH** (exit code `0`); `pyats diff` clean = **0 files (`45/45 Identical`)** | [`04-scenario-a-rollback-zero-drift.png`](../screenshots/04-scenario-a-rollback-zero-drift.png) |
| **Scenario B** | During `SPINE1` Isolation | `SPINE1` L3 interfaces dropped `6 → 2` (`EVPN 0/4`, `mgmt0` stayed UP); `ACC-SW → H2 (10.10.20.12)` **`100% (5/5)`** and `ACC-SW → EXT-R (8.8.8.8)` **`100% (5/5)`** via `SPINE2` | [`05-scenario-b-spine1-isolated-ping.jpg`](../screenshots/05-scenario-b-spine1-isolated-ping.jpg), [`during-diff/`](../sample-outputs/nexus/scenario-b/during-diff/) & [`during_dataplane_ping.txt`](../sample-outputs/nexus/scenario-b/during_dataplane_ping.txt) |
| **Scenario B** | Post-Cutover Zero-Drift | `pytest` **14/14 PASSED** (`2.26s`); `baseline.py diff` = **9/9 MATCH**; `pyats diff` raw = **3 noisy IS-IS timer files** → filtered clean = **0 files (`45/45 Identical`)** | [`06-scenario-b-post-cutover-zero-drift.jpg`](../screenshots/06-scenario-b-post-cutover-zero-drift.jpg), [`06b-scenario-b-pyats-raw-vs-clean-zero-diff.jpg`](../screenshots/06b-scenario-b-pyats-raw-vs-clean-zero-diff.jpg) & [`post-raw-diff/`](../sample-outputs/nexus/scenario-b/post-raw-diff/) |
| **CI/CD** | 3-Stage GitLab Pipeline | All 4 jobs (`ansible_syntax_check`, `verify_evpn_fabric`, `verify_golden_baseline`, `backup_all_configs`) **PASSED** with 30-day backup artifacts | [`07-gitlab-ci-pipeline-passed.jpg`](../screenshots/07-gitlab-ci-pipeline-passed.jpg) |

### Visual Walkthrough (Live Terminal & CI/CD Screenshots)

#### 1. Baseline Multi-Vendor Inspection & 14/14 Protocol Assertions
![Baseline Inspection and Pytest](../screenshots/01-baseline-inspect-and-pytest.jpg)

#### 2. Scenario A — Asymmetric vPC Drift Catch, Noise-Filtered `pyATS` Diff & Rollback Zero-Drift
![Scenario A LEAF1 Fault Drift](../screenshots/02-scenario-a-leaf1-fault-drift.jpg)

![Scenario A pyATS Raw vs Clean Diff](../screenshots/03-scenario-a-pyats-raw-vs-clean-diff.jpg)

![Scenario A Rollback 9/9 Zero Drift](../screenshots/04-scenario-a-rollback-zero-drift.png)

#### 3. Scenario B — `SPINE1` Isolated Single-Spine Failover & Post-Cutover Zero-Drift Recovery
![Scenario B SPINE1 Isolated Single-Spine Ping](../screenshots/05-scenario-b-spine1-isolated-ping.jpg)

![Scenario B Post-Cutover 14/14 Pytest and 9/9 Match](../screenshots/06-scenario-b-post-cutover-zero-drift.jpg)

![Scenario B pyATS Post-Cutover Raw vs Clean Zero Diff](../screenshots/06b-scenario-b-pyats-raw-vs-clean-zero-diff.jpg)

#### 4. Self-Hosted GitLab CI/CD 3-Stage Pipeline Passed
![GitLab CI 3-Stage Pipeline Passed](../screenshots/07-gitlab-ci-pipeline-passed.jpg)

### Real-World Lab Notes Caught During Live Testing
- **NX-OS `set-overload-bit` Syntax:** On Cisco NX-OS `10.5(3)`, `set-overload-bit` under `router isis` requires the explicit **`always`** keyword (`set-overload-bit always` / `no set-overload-bit always`), unlike IOS/IOS-XE where bare `set-overload-bit` is accepted.
- **Cisco IOL-L2 Cold-Boot SVI Behavior:** After a full lab cold boot, Cisco IOL-L2 (`IOS 17.16.1a`) can bring up non-default SVIs (such as `ACC-SW` `Vlan10`) in an `administratively down` state even when `no shutdown` is saved in `startup-config`, causing recursive withdrawal of `0.0.0.0/0`. Verifying `show ip int brief` / `baseline.py capture` route counts during Pre-Check catches this immediately before a cutover window.

---

## Interview Talking Points Enabled by These Two MOPs

1. **Change Safety First:** Always pair `ansible-playbook --check --diff` with pre-change snapshots and automated rollback verification (`pre` vs `rollback` = 0 diff).
2. **Signal vs. Noise in Network Diffs:** Explain why raw `pyats diff` fails in production due to IS-IS hold timers, LSDB lifetimes, and BGP uptimes—and how explicit exclusion filters (`testbeds/pyats_exclude.txt`) plus normalized JSON snapshots (`scripts/baseline.py`) turn noisy CLI output into CI/CD-grade pass/fail gates.
3. **Graceful Maintenance Engineering:** Setting IS-IS `set-overload-bit` before shutting down `SPINE1` fabric links drains transit cleanly onto `SPINE2`, while preserving out-of-band `mgmt0` telemetry for live verification.
