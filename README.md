# Enterprise Network Engineering Labs

**Kevin (Hongwei) Dong | Cisco CCIE Enterprise Infrastructure #68801 (Active)**

> A portfolio of hands-on enterprise networking labs covering software-defined WAN (Cisco Catalyst SD-WAN), campus fabric & identity-based segmentation (Cisco SD-Access / ISE / TrustSec SGT), data center fabrics (Nexus EVPN-VXLAN & vPC), and continuous network automation & validation (Ansible, Nornir, pyATS, pytest, DeepDiff, GitLab CI).

Each project includes real architecture decisions, IP/VPN plans, verified lab topologies, troubleshooting case studies, and sanitized, reproducible automation workflows.

---

## Project Portfolio

| # | Project | Core Stack & Highlights |
| :---: | :--- | :--- |
| **01** | Cisco Catalyst SD-WAN Multi-Site *(Publishing Soon)* | 31-node topology (7× C8000V IOS XE 17.9, 4× Controllers 20.9, ASAv service chaining), 7 Architecture Decision Records (ADRs), Legacy MPLS VRF migration, 18-scenario troubleshooting matrix |
| **02** | Cisco SD-Access Campus Fabric *(Publishing Soon)* | Catalyst Center 2.3.7, Cisco ISE 3.3 (ERS/pxGrid + AD), C9800-CL Fabric WLC, Cat9Kv LISP/VXLAN fabric, eBGP L3 handoff across 3 VNs, 7-phase validation, verified TrustSec SGT intra-subnet deny, 9 deployment pitfalls |
| **03** | [Network Automation & Continuous Validation](./03-network-automation/) | 3-stage GitLab CI/CD pipeline (all green), multi-vendor Ansible playbooks (NX-OS / Arista EOS / IOS), Nornir + pytest (14 protocol assertions), Golden Baseline DeepDiff, noise-filtered Cisco pyATS/Genie diffs, verified change & `SPINE1` cutover MOPs with live screenshots |
| **04** | [Nexus EVPN-VXLAN & vPC Data Center Fabric](./04-nexus-evpn-vxlan-vpc/) | 5× Cisco Nexus 9000v (10.5.3) + Arista vEOS + IOS, IS-IS/OSPF underlay, iBGP L2VPN EVPN, vPC active-active Anycast VTEP, L2VNI/L3VNI, Border VRF-lite, 8 sanitized bootstrap configs |

---

## Lab Coverage & Automation Status

| Lab Domain | Infrastructure | Automation | Validation |
| :--- | :---: | :---: | :--- |
| **Cisco Catalyst SD-WAN** | ✅ Completed (31 nodes) | 🔜 Planned | Manual + Wireshark + Whitelist Recovery Script |
| **Cisco SD-Access Fabric** | ✅ Completed (7 phases) | 🔜 Planned | End-to-End 7-Phase Validation & SGT Enforcement |
| **Nexus EVPN-VXLAN & vPC** | ✅ Completed (9 nodes) | ✅ Implemented | Automated (`pytest` 14 assertions + DeepDiff + pyATS) |
| **Catalyst 9000 Stack** | ✅ Completed | ✅ Backup | Automated Configuration Backup (Ansible) |

---

## Security & Licensing Note

- All credentials, lab management passwords, tokens, and internal identifiers have been **sanitized** and replaced with placeholders or environment variables before publication.
- This repository's [MIT License](./LICENSE) applies solely to original documentation, diagrams, playbooks, and scripts authored by Kevin Dong. All vendor software, operating systems, and third-party trademarks remain the property of their respective owners.

---

## Connect

- **LinkedIn:** [linkedin.com/in/hongwei-dong-47638b2b8](https://www.linkedin.com/in/hongwei-dong-47638b2b8)
- **Email:** donghw1004@gmail.com
- **Location:** Hangzhou, China (Open to Relocation to Singapore)
