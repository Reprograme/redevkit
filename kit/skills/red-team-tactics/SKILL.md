---
name: red-team-tactics
description: MITRE ATT&CK red team phases and reporting. Use only for authorized penetration tests.
---

# Red Team Tactics

> Adversary simulation principles based on MITRE ATT&CK framework.

## 0. Authorization First

Use this skill only for engagements the user is authorized to run. Before any active step,
confirm in writing: the owner's authorization, the scope (hosts, accounts, time window), the
excluded systems and the emergency contact. Without them, limit the work to passive review
and defensive recommendations. Any destructive or irreversible action is gate G4: stop and
get explicit confirmation first.

---

## 1. MITRE ATT&CK Phases

Enterprise tactics as of ATT&CK v20 (v19 split Defense Evasion into Stealth and Defense
Impairment). Check IDs in reports against `attack.mitre.org`.

### Attack Lifecycle

```text
RECONNAISSANCE → RESOURCE DEVELOPMENT → INITIAL ACCESS → EXECUTION
       ↓
PERSISTENCE → PRIVILEGE ESC → STEALTH → DEFENSE IMPAIRMENT → CRED ACCESS → DISCOVERY
       ↓
LATERAL MOVEMENT → COLLECTION → C2 → EXFILTRATION → IMPACT
```

### Phase Objectives

| Phase | Objective |
|-------|-----------|
| **Recon** | Map attack surface |
| **Resource Development** | Prepare infrastructure and tooling |
| **Initial Access** | Get first foothold |
| **Execution** | Run code on target |
| **Persistence** | Survive reboots |
| **Privilege Escalation** | Get admin/root |
| **Stealth** | Avoid detection by blending in |
| **Defense Impairment** | Degrade security controls and logging (simulated only) |
| **Credential Access** | Harvest credentials |
| **Discovery** | Map internal network |
| **Lateral Movement** | Spread to other systems |
| **Collection** | Gather target data |
| **C2** | Maintain command channel |
| **Exfiltration** | Extract data |
| **Impact** | Demonstrate business effect (simulated only) |

---

## 2. Reconnaissance Principles

### Passive vs Active

| Type | Trade-off |
|------|-----------|
| **Passive** | No target contact, limited info |
| **Active** | Direct contact, more detection risk |

### Information Targets

| Category | Value |
|----------|-------|
| Technology stack | Attack vector selection |
| Employee info | Social engineering |
| Network ranges | Scanning scope |
| Third parties | Supply chain attack |

---

## 3. Initial Access Vectors

### Selection Criteria

| Vector | When to Use |
|--------|-------------|
| **Phishing** | Human target, email access |
| **Public exploits** | Vulnerable services exposed |
| **Valid credentials** | Leaked or cracked |
| **Supply chain** | Third-party access |

---

## 4. Privilege Escalation Principles

### Windows Targets

| Check | Opportunity |
|-------|-------------|
| Unquoted service paths | Write to path |
| Weak service permissions | Modify service |
| Token privileges | Abuse SeDebug, etc. |
| Stored credentials | Harvest |

### Linux Targets

| Check | Opportunity |
|-------|-------------|
| SUID binaries | Execute as owner |
| Sudo misconfiguration | Command execution |
| Kernel vulnerabilities | Kernel exploits |
| Cron jobs | Writable scripts |

---

## 5. Stealth and Defense Impairment Principles

### Key Techniques

| Technique | Tactic | Purpose |
|-----------|--------|---------|
| LOLBins (T1218) | Stealth | Use legitimate tools |
| Obfuscation (T1027) | Stealth | Hide malicious code |
| Timestomping (T1070.006) | Stealth | Hide file modifications |
| Log clearing (T1685.005, T1685.006) | Defense Impairment | Remove evidence (simulated only: never clear the client's logs) |

### Operational Security

- Work during business hours
- Mimic legitimate traffic patterns
- Use encrypted channels
- Blend with normal behavior

---

## 6. Lateral Movement Principles

### Credential Types

| Type | Use |
|------|-----|
| Password | Standard auth |
| Hash | Pass-the-hash |
| Ticket | Pass-the-ticket |
| Certificate | Certificate auth |

### Movement Paths

- Admin shares
- Remote services (RDP, SSH, WinRM)
- Exploitation of internal services

---

## 7. Active Directory Attacks

### Attack Categories

| Attack | Target |
|--------|--------|
| Kerberoasting | Service account passwords |
| AS-REP Roasting | Accounts without pre-auth |
| DCSync | Domain credentials |
| Golden Ticket | Persistent domain access |

---

## 8. Reporting Principles

### Attack Narrative

Document the full attack chain:

1. How initial access was gained
2. What techniques were used
3. What objectives were achieved
4. Where detection failed

### Detection Gaps

For each successful technique:

- What should have detected it?
- Why didn't detection work?
- How to improve detection

---

## 9. Ethical Boundaries

### Always

- Stay within scope
- Minimize impact
- Report immediately if real threat found
- Document all actions

### Never

- Destroy production data
- Cause denial of service (unless scoped)
- Access beyond proof of concept
- Retain sensitive data

---

## 10. Anti-Patterns

| ❌ Don't | ✅ Do |
|----------|-------|
| Rush to exploitation | Follow methodology |
| Cause damage | Minimize impact |
| Skip reporting | Document everything |
| Ignore scope | Stay within boundaries |

---

## 11. Related

- Defensive review and scans: `{{SKILL:vulnerability-scanner}}`.
- Persona for offensive work: `{{PERSONA:penetration-tester}}`.

---

> **Remember:** Red team simulates attackers to improve defenses, not to cause harm.
