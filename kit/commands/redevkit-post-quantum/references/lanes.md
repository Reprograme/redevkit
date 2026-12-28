# Audit lanes

Three read-only lanes cover the six NSA actions. Each brief follows the delegation contract of
`{{SKILLDIR:redevkit-orchestrate}}/references/briefs.md` and adds what is below.

## What every brief carries

- **Goal:** confirm or disprove the scanner leads of the lane's actions and find what a static
  scan cannot see; return findings, never fixes.
- **Scope:** the audited paths and, explicitly, what is out of scope.
- **Profile:** `commercial` or `cnsa2`, with § 2 and § 3 of
  `{{SKILLDIR:vulnerability-scanner}}/references/post-quantum.md` (targets and risk levels) and
  its § 5 rules.
- **Leads:** the part of `.redevkit/tmp/pqc-scan.json` for the lane's actions (findings,
  libraries, runtimes, trust material).
- **Read-only:** do not create, edit or delete files; do not commit, branch or open pull
  requests; do not read the content of secrets (private keys, `.env`, keystores, CI
  credentials): path and type only; do not probe live endpoints. Read-only commands are
  allowed: `git log`, a dependency listing that does not change lockfiles, the runtime version
  (`node -p process.versions.openssl`, `python -c "import ssl; print(ssl.OPENSSL_VERSION)"`,
  `go version`, `java -version`), and `openssl x509 -noout -text -in <certificate>` on public
  certificates only, never on a private key.
- **Questions:** return them with up to 3 options, the recommended one first; never ask the user.
- **Return:** the contract's Return line, where the findings are the JSON below (valid, with
  `unknown` where the data does not exist) and the changed paths are always none. Never invent
  a line, a version or a result.

## L1 inventory and legacy (actions 1 and 6)

`security-auditor`.

- Every direct and indirect use of cryptography in code, configuration and dependencies, and
  its **function**: key exchange, signature, certificate, cipher, hash, KDF, MAC, RNG, trust
  anchor. Tests, comments and unreachable code are inventory only; an exported module that nothing
  imports is a finding (`post-quantum.md` § 5 of `{{SKILL:vulnerability-scanner}}`).
- The data each use protects and how long it must stay secret (short, medium, long).
- What has no upgrade path (third-party services, old clients, hardware), the compensating
  controls that exist (segmentation, allowlists), and whether a CI guard or a log of the
  negotiated TLS group already exists.

## L2 transport and platform (actions 2 and 5)

`devops-engineer`, briefed read-only.

- TLS servers and clients (HTTP, gRPC, database drivers), proxies, load balancers, CDN,
  ingress and service mesh found in the repository: minimum version, group list, fallback, and
  whether a group list overrides the library's post-quantum default.
- Runtimes, OpenSSL/BoringSSL, crypto providers, libraries and base images: the version that
  enables PQC, confirmed in official documentation (cite the URL); whether the default is
  already on or needs configuration; the cost (handshake size, CPU, memory, MTU).
- Client compatibility: which clients would fail a stricter profile.

## L3 trust and signing (actions 3 and 4)

`security-auditor`.

- Internal and external CAs, mTLS, `openssl.cnf`, cert-manager `Issuer`/`ClusterIssuer`,
  Vault, cloud private CAs, step-ca: root sizes and what belongs to the provider.
- X.509 certificates and trust stores, JWT/JWS/JWE, SAML, OIDC, signing of commits, releases,
  container images, packages and firmware: the producer → channel → consumer chain and the
  owner of each signing process.

## Return format

```json
{
  "lane": "L2",
  "actions": [2, 5],
  "status": "complete | partial | blocked",
  "findings": [
    {
      "id": "L2-001",
      "title": "Public nginx without a hybrid group",
      "evidence": ["deploy/nginx.conf:14"],
      "evidence_type": "code | configuration | command-output",
      "operation": "key-exchange | signature | certificate | cipher | hash | kdf | mac | rng | trust-anchor | unknown",
      "algorithm": "ECDHE P-256",
      "protocol": "TLS 1.2/1.3",
      "component": "public gateway",
      "exposure": "internet | shared | internal | isolated | third-party | unknown",
      "secrecy_horizon": "long | medium | short | unknown",
      "pqc_support": "confirmed | partial | unavailable | unknown",
      "confidence": "high | medium | low",
      "risk": "critical | high | medium | low | info",
      "disposition": "FIX | FIX_WITH_APPROVAL | MITIGATE | VENDOR_ACTION | PLATFORM_CHANGE | TRACK_ONLY",
      "recommendation": "ssl_protocols TLSv1.2 TLSv1.3; ssl_ecdh_curve X25519MLKEM768:X25519:secp256r1:secp384r1",
      "tests_needed": ["handshake with a legacy client in staging"],
      "references": ["official URL"]
    }
  ],
  "disproved_leads": [{"lead": "PQ-F004", "reason": "SHA-1 used as a cache key, not a signature"}],
  "coverage_gaps": []
}
```

The coordinator maps lane IDs to the report's `PQC-NNN` IDs when it merges them.
