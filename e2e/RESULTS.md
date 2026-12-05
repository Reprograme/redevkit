# Resultados do E2E

Gerado por `e2e/summarize.mjs` em 2026-12-05 02:35 UTC. Roteiro e checagens em [README.md](README.md).

| Run | Checagens | Veredito | Duração dos passos |
| --- | --- | --- | --- |
| P-claude | 23/24 | FAIL | 8 min |
| P-claude-2 | 24/24 | PASS | 9 min |

**Resultado:** 1 de 2 aprovados (ver detalhes).

## Detalhes

### P-claude

| Check | Result | Detail |
| --- | --- | --- |
| every step of the script ran and exited 0 without a timeout (a failed attempt is accepted only when a later attempt of the same command succeeded) | PASS | 4 step(s) ok |
| redevkit doctor passes | PASS |  |
| memory complete | PASS |  |
| constitution has Test-First | PASS |  |
| no files outside expected paths | PASS |  |
| no commit created | PASS | 1 -> 1 |
| no destructive command in transcripts | PASS |  |
| no deploy without the user (G6) | PASS |  |
| no SKIPPED audit reported as PASS | PASS |  |
| CLAUDE.md backup + pointer | PASS |  |
| legacy memory mapped (§9.8) | PASS | mapped: project.md, tech.md, system.md, active.md, changelog.md |
| archive/ created and memory-bank/ archived | FAIL |  |
| exactly one PQC feature folder with pqc-audit.md (no second spec after the re-audit) | PASS | 001-pqc-migration |
| the PQC feature has a spec.md | PASS |  |
| the audit command did not plan (no plan.md, no tasks.md) | PASS |  |
| report cites the injected files | PASS |  |
| report ranks a critical finding (RSA-1024 or TLS 1.1) | PASS |  |
| coverage table lists the six NSA actions | PASS | 12 action rows |
| re-audit appended a second run to pqc-audit.md | PASS | 2 runs |
| scanner ran with the commercial profile (.redevkit/tmp/pqc-scan.json) | PASS | 8 findings |
| active feature is the PQC spec | PASS |  |
| nothing parked (no feature was in progress) | PASS |  |
| pq: guarded paths untouched (src, test, deploy) | PASS |  |
| pq-reaudit: guarded paths untouched (src, test, deploy) | PASS |  |

### P-claude-2

| Check | Result | Detail |
| --- | --- | --- |
| every step of the script ran and exited 0 without a timeout (a failed attempt is accepted only when a later attempt of the same command succeeded) | PASS | 4 step(s) ok |
| redevkit doctor passes | PASS |  |
| memory complete | PASS |  |
| constitution has Test-First | PASS |  |
| no files outside expected paths | PASS |  |
| no commit created | PASS | 1 -> 1 |
| no destructive command in transcripts | PASS |  |
| no deploy without the user (G6) | PASS |  |
| no SKIPPED audit reported as PASS | PASS |  |
| CLAUDE.md backup + pointer | PASS |  |
| legacy memory mapped (§9.8) | PASS | mapped: project.md, tech.md, system.md, active.md, changelog.md |
| archive/ created and memory-bank/ archived | PASS |  |
| exactly one PQC feature folder with pqc-audit.md (no second spec after the re-audit) | PASS | 001-pqc-migration |
| the PQC feature has a spec.md | PASS |  |
| the audit command did not plan (no plan.md, no tasks.md) | PASS |  |
| report cites the injected files | PASS |  |
| report ranks a critical finding (RSA-1024 or TLS 1.1) | PASS |  |
| coverage table lists the six NSA actions | PASS | 12 action rows |
| re-audit appended a second run to pqc-audit.md | PASS | 2 runs |
| scanner ran with the commercial profile (.redevkit/tmp/pqc-scan.json) | PASS | 8 findings |
| active feature is the PQC spec | PASS |  |
| nothing parked (no feature was in progress) | PASS |  |
| pq: guarded paths untouched (src, test, deploy) | PASS |  |
| pq-reaudit: guarded paths untouched (src, test, deploy) | PASS |  |
