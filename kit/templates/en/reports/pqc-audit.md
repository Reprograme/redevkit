---
type: pqc-audit
---

# Post-quantum audit: [PROJECT OR FEATURE NAME]

- **Feature**: `specs/[NNN-short-name]/`, or `parked` (not planned yet), or `none` (nothing to fix)
- **Profile**: [commercial | cnsa2]
- **Scope**: [paths audited] · **Out of scope**: [paths and systems not audited]
- **Source**: NSA advisory PP-26-4956, as summarized in the vulnerability-scanner reference
  `post-quantum.md`

<!--
Append-only: every run of redevkit-post-quantum adds a "Run" section at the end of this file.
Never edit or delete an earlier run. Keep these tokens in English: commercial, cnsa2, critical,
high, medium, low, info, FIX, FIX_WITH_APPROVAL, MITIGATE, VENDOR_ACTION, PLATFORM_CHANGE,
TRACK_ONLY, covered, partial, skipped, not-applicable, open, fixed-in-code, observed, new,
PASS, FAIL, SKIPPED, clean, dirty, parked, none, and the header line "Superseded by" (added
when a fresh audit replaces a parked one).
Sensitive: this file lists weaknesses with file and line. In a public repository, handle it
like any security report. Trust material is listed by path and kind only, never by value.
-->

## Run [YYYY-MM-DD HH:MM]

- **Run by**: redevkit-post-quantum
- **Assumptions**: [defaults adopted without an answer, or none]

### Code state

| Field | Value |
| --- | --- |
| Commit (HEAD) | `[SHA]` or `n/a (not a git repository)` |
| Branch | `[BRANCH]` |
| Working tree | clean / dirty |
| Tree fingerprint | `sha256:[HASH]` or `n/a (no Python interpreter)` |

### Execution

| Step | How it ran | Result |
| --- | --- | --- |
| Scanner | `pqc_audit.py --profile [PROFILE] --output json` | exit [CODE]: [TOTALS], or `SKIPPED (reason)` |
| Secrets check | `security_scan.py --scan-type secrets` (only when private keys are listed) | [RESULT], or not needed |
| L1 inventory and legacy | parallel / inline ([REASON]) | complete / partial / blocked |
| L2 transport and platform | parallel / inline ([REASON]) | complete / partial / blocked |
| L3 trust and signing | parallel / inline ([REASON]) | complete / partial / blocked |

### Coverage per NSA action

| Action | Status | Evidence | Not covered |
| --- | --- | --- | --- |
| 1 Inventory cryptography | covered / partial / skipped / not-applicable | [WHAT WAS CHECKED] | [GAPS] |
| 2 TLS 1.3 with approved profiles | | | |
| 3 Post-quantum CAs and roots of trust | | | |
| 4 Certificates, PKI and code signing | | | |
| 5 Updates that enable PQC | | | |
| 6 Triage what cannot be upgraded | | | |

### Findings

<!--
Status: open; fixed-in-code (this run no longer sees it: the scanner and the lanes found the
fix); observed (the user gave runtime evidence after the deploy, such as a handshake or a TLS
log line with the new group, recorded in a later run); new (first seen in this run). Only FIX and approved
FIX_WITH_APPROVAL findings become requirements in the spec.
-->

| ID | Action | Risk | Disposition | Evidence | Algorithm or setting | Exposure | Secrecy horizon | PQC support | Confidence | Status | Recommendation |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PQC-001 | [1-6] | [RISK] | [DISPOSITION] | `[FILE:LINE]` | [ALGORITHM] | [EXPOSURE] | [long/medium/short/unknown] | [confirmed (URL)/partial/unavailable/unknown] | [high/medium/low] | open | [WHAT TO CHANGE] |

**Disproved leads:** [scanner IDs and the reason, one line each, or none]

### Delta from the previous run

[First run, or: fixed-in-code [IDS]; still open [IDS]; new [IDS]]

### Mitigation plan (action 6)

| ID | Disposition | Product or component | Algorithm | Owner | Compensating control | Question for the vendor | Review date |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PQC-0NN | [MITIGATE/VENDOR_ACTION/PLATFORM_CHANGE/TRACK_ONLY/FIX_WITH_APPROVAL pending] | [COMPONENT] | [ALGORITHM] | [OWNER or unknown] | [CONTROL] | [QUESTION or n/a] | [YYYY-MM-DD] |

### Inventory

- **Post-quantum already present**: [file:line and algorithm, or none]
- **Trust material**: [path and kind (certificate, private-key, keystore...), or none]
- **Crypto libraries**: [manifest, library, note]
- **Runtime declarations**: [file, runtime, declared version, note]

### Brief for redevkit-plan

<!-- Parked runs only (.redevkit/post-quantum/). Remove this section in a feature folder. -->

```text
Feature: Post-quantum cryptography migration ([PROFILE])
Problem: [WHAT IS EXPOSED AND WHY IT MATTERS, ONE LINE]
Approach: findings first by risk, signatures in three stages, rules of post-quantum.md § 5
In scope: [FINDING IDS: FIX and approved FIX_WITH_APPROVAL]
Out of scope: [MITIGATION PLAN IDS]
Success metrics: re-audit with the same profile and scope shows no open FIX finding; [OTHERS]
Constraints and assumptions: [SUMMARY]
Source: .redevkit/post-quantum/[FILE]
```
