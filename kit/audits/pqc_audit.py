#!/usr/bin/env python3
"""REDEVKIT post-quantum cryptography inventory.

Static, read-only inventory of the cryptography a project uses, ranked against
the six actions of NSA advisory PP-26-4956 ("Immediate Actions to Push Toward
Post-Quantum", December 2026) and a target profile:

* ``commercial`` (default): interoperable migration; hybrid ML-KEM key exchange
  (RFC 10024 groups such as ``X25519MLKEM768``), the defaults of OpenSSL 3.5+
  and Go 1.24+. This profile is REDEVKIT's choice for systems outside U.S.
  National Security Systems, not an NSA requirement.
* ``cnsa2``: the strict CNSA 2.0 profile of the advisory (ML-KEM-1024,
  ML-DSA-87, LMS/XMSS, AES-256, SHA-384/512).

Every finding is a LEAD to confirm in context (what the call does, its
parameters, the data it protects, its exposure), never a verdict. Comments are
removed before matching; Markdown and plain-text documents are not read;
lockfiles are listed, not matched (their hashes are noise). Test files are
scanned and marked ``context: test``: they are inventory, never a reason to
fail ``--fail-on``.

Trust material (certificates, keys, keystores) is listed by path and kind
only: at most the first 64 KiB of a PEM file are read to find its
``-----BEGIN ...-----`` labels (every label, so a certificate followed by its
private key is a private key), and no byte of key material is ever printed.
Hard-coded secrets are ranked by ``security_scan.py``, not here.

Run by the ``redevkit-post-quantum`` command and by the VERIFY lines of the
tasks it plans. It is deliberately NOT part of ``verify_all.py`` or
``checklist.py``: the post-quantum audit runs only when the user asks for it.

Exit codes: 0 no finding at or above ``--fail-on`` (default ``none``), 1 such
a finding exists outside test files, 2 usage error, 3 nothing to scan.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helpers must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import add_exclusion_arguments, path_filter_from_args, read_text  # noqa: E402
from security_scan import code_views  # noqa: E402  (comment stripping shared with the security scan)


def utf8_stdio() -> None:
    """Write UTF-8 to stdout/stderr on every platform (Windows consoles default to a code page)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
PROFILES = ("commercial", "cnsa2")
SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
MAX_FILE_BYTES = 2 * 1024 * 1024
SELF_PATH = Path(__file__).resolve()

ACTIONS = {
    1: "Inventory cryptography",
    2: "TLS 1.3 with approved profiles",
    3: "Post-quantum CAs and roots of trust",
    4: "Certificates, PKI and code signing",
    5: "Software and firmware updates that enable PQC",
    6: "Triage what cannot be upgraded",
}

# --------------------------------------------------------------------------
# File classes
# --------------------------------------------------------------------------

DOC_SUFFIXES = frozenset({".md", ".markdown", ".mdx", ".rst", ".adoc", ".txt"})
C_FAMILY_SUFFIXES = frozenset({
    ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx", ".vue", ".svelte",
    ".go", ".java", ".kt", ".kts", ".scala", ".groovy", ".cs", ".rs", ".c", ".cc", ".cpp",
    ".h", ".hpp", ".swift", ".m", ".dart",
})
CODE_SUFFIXES = C_FAMILY_SUFFIXES | {".py", ".php", ".rb"}
CONFIG_SUFFIXES = frozenset({
    ".json", ".yaml", ".yml", ".toml", ".ini", ".conf", ".cnf", ".cfg", ".properties", ".xml",
    ".tf", ".hcl", ".sh", ".bash", ".zsh", ".ps1", ".psm1", ".bat", ".cmd", ".gradle",
})
CONFIG_NAMES = frozenset({
    "Dockerfile", "Containerfile", "Caddyfile", "Jenkinsfile", "sshd_config", "ssh_config",
    "Makefile", "Procfile",
})
LOCKFILES = frozenset({
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb",
    "poetry.lock", "Pipfile.lock", "uv.lock", "go.sum", "Cargo.lock", "Gemfile.lock",
    "composer.lock", "packages.lock.json", "gradle.lockfile",
})
TRUST_SUFFIXES = frozenset({
    ".pem", ".crt", ".cer", ".der", ".key", ".pub", ".csr", ".p7b", ".p7c",
    ".p12", ".pfx", ".jks", ".keystore", ".bks",
})
KEYSTORE_SUFFIXES = frozenset({".p12", ".pfx", ".jks", ".keystore", ".bks"})
SSH_KEY_NAME = re.compile(r"^id_(?:rsa|dsa|ecdsa|ed25519)(?:\.pub)?$")
PEM_LABEL = re.compile(rb"-----BEGIN ([A-Z0-9 ]{3,40})-----")
PEM_READ_BYTES = 64 * 1024  # enough for a certificate chain followed by its key; only the labels are kept
TEST_DIRS = frozenset({"test", "tests", "__tests__", "spec", "testdata", "fixtures", "e2e", "test-audits"})
TEST_NAME = re.compile(r"(?:\.(?:test|spec)\.[^.]+$)|(?:^test_.+\.py$)|(?:_test\.(?:py|go)$)|(?:Tests?\.(?:java|kt|cs)$)")


def file_kind(path: Path) -> Optional[str]:
    """``code``, ``config``, ``trust``, ``lockfile``, ``doc`` or None (not read)."""
    name = path.name
    suffix = path.suffix.lower()
    if name in LOCKFILES:
        return "lockfile"
    if suffix in TRUST_SUFFIXES or SSH_KEY_NAME.match(name):
        return "trust"
    if suffix in DOC_SUFFIXES:
        return "doc"
    if name.startswith(".env"):
        return None  # secrets files belong to security_scan.py
    if suffix in CODE_SUFFIXES:
        return "code"
    if suffix in CONFIG_SUFFIXES or name in CONFIG_NAMES or name.startswith("Dockerfile") or name.endswith(".conf"):
        return "config"
    return None


def is_test_path(rel: str) -> bool:
    parts = rel.split("/")
    return any(part.lower() in TEST_DIRS for part in parts[:-1]) or bool(TEST_NAME.search(parts[-1]))


def strip_config_comments(text: str) -> str:
    """Blank whole-line comments (``#``, ``;``, ``//``) of configuration and scripts, keeping line numbers."""
    out = []
    for line in text.splitlines():
        stripped = line.lstrip()
        out.append("" if stripped.startswith(("#", ";", "//", "REM ", "rem ")) else line)
    return "\n".join(out)


def without_comments(text: str, path: Path, kind: str) -> str:
    if kind == "code":
        return code_views(text, path.suffix)[0]
    return strip_config_comments(text)


# --------------------------------------------------------------------------
# Rules (one table: detection + severity per profile)
# --------------------------------------------------------------------------

class Rule(NamedTuple):
    rule_id: str
    action: int
    kind: str  # "vulnerability" (the algorithm or setting is the problem) or "lead" (look closer)
    label: str
    pattern: "re.Pattern[str]"
    severity: Dict[str, str]  # per profile; a profile missing here turns the rule off
    # A hit is dropped when this pattern (per profile) matches the same line or one of the next
    # ``skip_window`` lines (a group list written over several lines).
    skip_if: Optional[Dict[str, "re.Pattern[str]"]] = None
    skip_window: int = 0


def _re(expr: str, flags: int = 0) -> "re.Pattern[str]":
    return re.compile(expr, flags)


I = re.IGNORECASE
# A group list that keeps the library default ("auto") or names a hybrid ML-KEM group is fine;
# under cnsa2 only ML-KEM-1024 counts (ML-KEM-768 and X25519 hybrids are not CNSA 2.0), and
# "auto" does not: the OpenSSL 3.5+ default prefers X25519MLKEM768.
GROUP_OK = {
    "commercial": _re(r"MLKEM|ML-KEM|ML_KEM|\bauto\b", I),
    "cnsa2": _re(r"MLKEM1024|ML-KEM-1024|ML_KEM_1024", I),
}

RULES: Tuple[Rule, ...] = (
    # --- Action 1: algorithm inventory ---
    Rule("PQ101", 1, "vulnerability", "RSA key of 512 or 1024 bits (broken without a quantum computer)",
         _re(r"\bRSA\b.*\b(?:512|1024)\b|rsa:(?:512|1024)\b|key_size\s*=\s*(?:512|1024)\b|"
             r"modulusLength\s*:\s*(?:512|1024)\b|GenerateKey\([^)]*\b(?:512|1024)\s*\)", I),
         {"commercial": "critical", "cnsa2": "critical"}),
    Rule("PQ102", 1, "vulnerability", "RSA-2048 (quantum-vulnerable; below the CNSA 1.0 minimum of 3072)",
         _re(r"\bRSA\b.*\b2048\b|rsa:2048\b|key_size\s*=\s*2048\b|modulusLength\s*:\s*2048\b|"
             r"GenerateKey\([^)]*\b2048\s*\)", I),
         {"commercial": "medium", "cnsa2": "high"}),
    Rule("PQ103", 1, "lead", "RSA key generation or RSA primitive (quantum-vulnerable)",
         _re(r"generateKeyPair(?:Sync)?\(\s*['\"]rsa|rsa\.generate_private_key|RSA\.generate\(|"
             r"KeyPairGenerator\.getInstance\(\s*\"RSA\"|rsa\.GenerateKey\(|RSA_PKCS1|publicEncrypt\(|privateDecrypt\("),
         {"commercial": "medium", "cnsa2": "high"}),
    # (?<![\w-]) keeps ML-DSA and SLH-DSA (post-quantum) and ECDSA out.
    Rule("PQ104", 1, "vulnerability", "DSA signatures",
         _re(r"(?<![\w-])DSA\b|\bssh-dss\b|DSAPrivateKey"),
         {"commercial": "high", "cnsa2": "high"}),
    Rule("PQ105", 1, "vulnerability", "EdDSA (Ed25519/Ed448): quantum-vulnerable signature, not in CNSA",
         _re(r"\bEdDSA\b|\b[Ee]d(?:25519|448)\b"),
         {"commercial": "medium", "cnsa2": "high"}),
    # (?!MLKEM) keeps the hybrid groups SecP256r1MLKEM768 and friends out.
    Rule("PQ106", 1, "vulnerability", "Elliptic curve other than P-384/P-521 (quantum-vulnerable)",
         _re(r"\bP-?(?:224|256)\b|secp(?:224|256)[rk]1(?!MLKEM)|prime256v1|brainpool", I),
         {"commercial": "medium", "cnsa2": "high"}),
    Rule("PQ107", 1, "lead", "Classical-only X25519/X448 key exchange (fine as a fallback next to a hybrid group)",
         _re(r"(?<![A-Za-z0-9])[Xx](?:25519|448)(?!MLKEM)\b"),
         {"commercial": "info", "cnsa2": "medium"}),
    Rule("PQ108", 1, "vulnerability", "Weak Diffie-Hellman group (below 2048 bits)",
         _re(r"\bmodp(?:768|1024|1536)\b|dh_group(?:1|2|5)\b|diffie-hellman-group1-sha1|"
             r"DiffieHellman\w*\([^)]*\b(?:512|768|1024)\b|dhparam\b.*\b(?:512|1024)\b", I),
         {"commercial": "critical", "cnsa2": "critical"}),
    Rule("PQ109", 1, "vulnerability", "Diffie-Hellman of 2048 bits (below the CNSA 1.0 minimum)",
         _re(r"\bffdhe2048\b|\bmodp2048\b|dh_group14\b|diffie-hellman-group14", I),
         {"commercial": "low", "cnsa2": "high"}),
    Rule("PQ110", 1, "vulnerability", "Pairing-based cryptography (not in CNSA)",
         _re(r"\bBLS12[-_]?381\b|\bBN254\b|\balt_bn128\b|\bbn256\b", I),
         {"commercial": "medium", "cnsa2": "high"}),
    Rule("PQ111", 1, "lead", "MD5 or SHA-1 (critical when it signs or certifies; harmless as a cache key)",
         _re(r"\bMD5\b|\bmd5\(|\bSHA-?1\b|\bsha1\b|\bssh-rsa\b|\b(?:SHA1|MD5)with\w*", I),
         {"commercial": "medium", "cnsa2": "medium"}),
    # Single DES only in its API spellings (case-sensitive), so the word "des" in prose never matches.
    Rule("PQ112", 1, "vulnerability", "Obsolete symmetric cipher (DES, 3DES, RC4, Blowfish)",
         _re(r"\b(?:3DES|DESede|DES-EDE3?|des-ede3?(?:-cbc)?|RC4|ARCFOUR|Blowfish)\b|"
             r"(?-i:\bDES(?:/|\.new\(|_(?:CBC|ECB)\b|-(?:CBC|ECB)\b)|\bdes-(?:cbc|ecb)\b)", I),
         {"commercial": "critical", "cnsa2": "critical"}),
    Rule("PQ113", 1, "vulnerability", "AES-128 (CNSA 2.0 requires AES-256)",
         _re(r"\baes-?128|\bAES_128\b|\baes128\b", I),
         {"cnsa2": "low"}),
    Rule("PQ114", 1, "lead", "Pre-standard name (Kyber/Dilithium): move to ML-KEM/ML-DSA (FIPS 203/204)",
         _re(r"\bKyber\d*|X25519Kyber768Draft00|\bDilithium\d*", I),
         {"commercial": "medium", "cnsa2": "medium"}),
    # --- Action 2: TLS ---
    Rule("PQ201", 2, "vulnerability", "TLS 1.0/1.1 or SSL (obsolete, RFC 8996)",
         _re(r"TLSv1(?![.\d_])|TLSv1\.[01]\b|TLSv1_[01]\b|TLS1_[01]_VERSION|\bSSLv[23]\b|"
             r"PROTOCOL_TLSv1(?:_1)?\b|VersionTLS1[01]\b"),
         {"commercial": "critical", "cnsa2": "critical"}),
    Rule("PQ202", 2, "lead", "TLS 1.2 enabled (no post-quantum key exchange in TLS 1.2)",
         _re(r"TLSv1\.2|TLSv1_2|VersionTLS12|TLS1_2_VERSION"),
         {"commercial": "low", "cnsa2": "medium"}),
    Rule("PQ203", 2, "lead", "TLS group list set without a hybrid ML-KEM group (overrides the post-quantum default)",
         _re(r"ssl_ecdh_curve|ecdhCurve|CurvePreferences|SSLOpenSSLConfCmd\s+(?:Groups|Curves)|"
             r"^\s*(?:Groups|Curves)\s*=|set1_groups|SSL_CTX_set1_curves", I),
         {"commercial": "medium", "cnsa2": "high"},
         skip_if=GROUP_OK, skip_window=5),
    Rule("PQ204", 2, "lead", "Hybrid group outside CNSA 2.0 (ML-KEM-768 or an X25519 hybrid): use SecP384r1MLKEM1024",
         _re(r"X25519MLKEM768|SecP256r1MLKEM768|MLKEM768X25519|ML-?KEM-?768", I),
         {"cnsa2": "medium"}),
    # --- Action 3: CAs and roots of trust ---
    Rule("PQ301", 3, "lead", "Certificate authority, issuer or trust bundle",
         _re(r"BEGIN CERTIFICATE|openssl\s+(?:req|ca)\b|kind:\s*(?:Cluster)?Issuer\b|cert-manager|"
             r"step-ca|acmpca|certificate_authority|caBundle|trust_?anchor", I),
         {"commercial": "info", "cnsa2": "info"}),
    # --- Action 4: certificates, tokens and code signing ---
    Rule("PQ401", 4, "vulnerability", "JWT/JWS algorithm that is quantum-vulnerable (RS*, PS*, ES*)",
         _re(r"\b(?:RS|PS|ES)(?:256|384|512)\b"),
         {"commercial": "medium", "cnsa2": "high"}),
    Rule("PQ402", 4, "lead", "Code or artifact signing step",
         _re(r"\bcosign\b|sigstore|gpg\s+(?:--\S+\s+)*--(?:detach-)?sign|\bsigntool\b|\bjarsigner\b|"
             r"\bcodesign\b|\bminisign\b|notation\s+sign|npm\s+publish\s+[^\n]*--provenance", I),
         {"commercial": "info", "cnsa2": "info"}),
)

PQC_PRESENT = _re(
    r"\b(?:ML-?KEM(?:-?(?:512|768|1024))?|ML-?DSA(?:-?(?:44|65|87))?|SLH-?DSA|X25519MLKEM768|"
    r"SecP256r1MLKEM768|SecP384r1MLKEM1024|X448MLKEM1024|MLKEM768X25519|MLKEM(?:512|768|1024)|"
    r"XMSS|HSS[-_]?LMS|LMS_SHA256)\b", I)

# --------------------------------------------------------------------------
# Dependencies and runtimes (action 5)
# --------------------------------------------------------------------------

# library name -> (note, provides post-quantum algorithms)
CRYPTO_LIBRARIES: Dict[str, Tuple[str, bool]] = {
    # JavaScript / TypeScript
    "node-forge": ("RSA/ECC toolkit, classical algorithms only", False),
    "elliptic": ("ECC only", False),
    "jsrsasign": ("RSA/ECDSA and JWS, classical only", False),
    "node-rsa": ("RSA only", False),
    "tweetnacl": ("X25519/Ed25519, classical only", False),
    "crypto-js": ("symmetric ciphers and hashes, includes DES/RC4", False),
    "jsonwebtoken": ("JWT: check the algorithms it signs with", False),
    "jose": ("JOSE: check the algorithms it signs with", False),
    "openpgp": ("OpenPGP: check the key algorithms", False),
    "@noble/curves": ("ECC only", False),
    "@noble/post-quantum": ("ML-KEM/ML-DSA/SLH-DSA", True),
    # Python
    "cryptography": ("pyca/cryptography: ML-KEM/ML-DSA depend on the OpenSSL it links", False),
    "pycryptodome": ("classical algorithms", False),
    "pycryptodomex": ("classical algorithms", False),
    "pycrypto": ("UNMAINTAINED since 2013: replace", False),
    "pyopenssl": ("OpenSSL bindings: PQC depends on the OpenSSL version", False),
    "rsa": ("pure-Python RSA", False),
    "ecdsa": ("pure-Python ECDSA", False),
    "pyjwt": ("JWT: check the algorithms it signs with", False),
    "python-jose": ("JOSE: check the algorithms it signs with", False),
    "paramiko": ("SSH: check the host key and kex algorithms", False),
    "pynacl": ("X25519/Ed25519, classical only", False),
    "liboqs-python": ("Open Quantum Safe bindings", True),
    "oqs": ("Open Quantum Safe bindings", True),
    # Go
    "golang.org/x/crypto": ("Go extended crypto: check the algorithms used", False),
    "github.com/cloudflare/circl": ("includes ML-KEM/ML-DSA", True),
    "github.com/golang-jwt/jwt": ("JWT: check the algorithms it signs with", False),
    # Rust
    "ring": ("classical algorithms", False),
    "rustls": ("TLS: hybrid ML-KEM depends on the version and crypto provider", False),
    "ed25519-dalek": ("Ed25519, classical only", False),
    "x25519-dalek": ("X25519, classical only", False),
    "p256": ("P-256, classical only", False),
    "ml-kem": ("ML-KEM", True),
    "ml-dsa": ("ML-DSA", True),
    "pqcrypto": ("post-quantum algorithms", True),
    # JVM
    "bcprov": ("Bouncy Castle: recent versions include ML-KEM/ML-DSA", False),
    "bcpkix": ("Bouncy Castle PKIX", False),
    "jjwt": ("JWT: check the algorithms it signs with", False),
    "nimbus-jose-jwt": ("JOSE: check the algorithms it signs with", False),
    # Ruby, PHP, .NET
    "rbnacl": ("X25519/Ed25519, classical only", False),
    "phpseclib": ("classical algorithms", False),
    "firebase/php-jwt": ("JWT: check the algorithms it signs with", False),
    "BouncyCastle.Cryptography": ("Bouncy Castle .NET: recent versions include ML-KEM/ML-DSA", False),
    "System.IdentityModel.Tokens.Jwt": ("JWT: check the algorithms it signs with", False),
}
UNMAINTAINED = {"pycrypto"}
TEXT_MANIFESTS = frozenset({
    "requirements.txt", "requirements.in", "requirements-dev.txt", "pyproject.toml", "Pipfile",
    "setup.cfg", "setup.py", "go.mod", "Cargo.toml", "pom.xml", "build.gradle", "build.gradle.kts",
    "Gemfile",
})
JSON_MANIFESTS = {
    "package.json": ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"),
    "composer.json": ("require", "require-dev"),
}
GO_VERSION = re.compile(r"^go\s+(\d+)\.(\d+)", re.MULTILINE)
FROM_IMAGE = re.compile(r"^\s*FROM\s+(?:--\S+\s+)*(\S+)", re.MULTILINE | re.IGNORECASE)
RUNTIME_IMAGES = ("node", "python", "golang", "openjdk", "eclipse-temurin", "amazoncorretto", "nginx", "httpd", "caddy", "haproxy", "envoy")


def _library_pattern(name: str) -> "re.Pattern[str]":
    return re.compile(r"(?<![\w./@-])" + re.escape(name) + r"(?![\w-])", re.IGNORECASE)


LIBRARY_PATTERNS = {name: _library_pattern(name) for name in CRYPTO_LIBRARIES}


def scan_manifest(path: Path, rel: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """(crypto libraries declared, runtime declarations) of one dependency manifest."""
    libraries: List[Dict[str, Any]] = []
    runtimes: List[Dict[str, Any]] = []
    text = read_text(path)
    name = path.name
    declared: List[str] = []
    if name in JSON_MANIFESTS:
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
        if isinstance(data, dict):
            for key in JSON_MANIFESTS[name]:
                if isinstance(data.get(key), dict):
                    declared.extend(data[key].keys())
            engines = data.get("engines")
            if name == "package.json" and isinstance(engines, dict) and engines.get("node"):
                runtimes.append({"file": rel, "runtime": "node", "declared": str(engines["node"]),
                                 "note": "confirm the bundled OpenSSL (node -p process.versions.openssl): hybrid ML-KEM groups need OpenSSL 3.5+"})
        for lib in CRYPTO_LIBRARIES:
            if lib in declared or lib.lower() in (d.lower() for d in declared):
                libraries.append(_library_entry(rel, lib))
    else:
        body = strip_config_comments(text)
        for lib, pattern in LIBRARY_PATTERNS.items():
            if pattern.search(body):
                libraries.append(_library_entry(rel, lib))
        if name == "go.mod":
            match = GO_VERSION.search(body)
            if match:
                major, minor = int(match.group(1)), int(match.group(2))
                runtimes.append({"file": rel, "runtime": "go", "declared": f"{major}.{minor}",
                                 "note": "Go 1.24+ enables X25519MLKEM768 by default in crypto/tls" if (major, minor) >= (1, 24)
                                 else "below Go 1.24: crypto/tls has no hybrid ML-KEM default"})
    return libraries, runtimes


def _library_entry(rel: str, lib: str) -> Dict[str, Any]:
    note, pqc = CRYPTO_LIBRARIES[lib]
    return {"file": rel, "library": lib, "note": note, "pqc": pqc}


def scan_runtime_file(path: Path, rel: str) -> List[Dict[str, Any]]:
    name = path.name
    text = read_text(path)
    if name in {".nvmrc", ".node-version"}:
        value = text.strip().splitlines()[0] if text.strip() else ""
        return [{"file": rel, "runtime": "node", "declared": value,
                 "note": "confirm the bundled OpenSSL (node -p process.versions.openssl): hybrid ML-KEM groups need OpenSSL 3.5+"}]
    if name.startswith("Dockerfile") or name == "Containerfile":
        out = []
        for image in FROM_IMAGE.findall(strip_config_comments(text)):
            base = image.split("/")[-1].split(":")[0].split("@")[0].lower()
            if base in RUNTIME_IMAGES:
                out.append({"file": rel, "runtime": f"image {base}", "declared": image,
                            "note": "confirm the image's OpenSSL or TLS library version and its default key-exchange groups"})
        return out
    return []


def trust_material(path: Path, rel: str) -> Dict[str, Any]:
    """Kind of a certificate/key file, from its name and its PEM label only."""
    suffix = path.suffix.lower()
    if suffix in KEYSTORE_SUFFIXES:
        return {"file": rel, "kind": "keystore", "note": "container not opened; list its entries with the owner"}
    if SSH_KEY_NAME.match(path.name):
        kind = "ssh-public-key" if path.name.endswith(".pub") else "ssh-private-key"
        return {"file": rel, "kind": kind, "note": ""}
    try:
        with open(path, "rb") as handle:
            head = handle.read(PEM_READ_BYTES)
    except OSError as error:
        return {"file": rel, "kind": "unreadable", "note": str(error)}
    labels = [match.group(1).decode("ascii") for match in PEM_LABEL.finditer(head)]
    # A file that holds a private key anywhere (a certificate followed by its key) is a private key.
    label = next((item for item in labels if "PRIVATE KEY" in item), labels[0] if labels else "")
    if "PRIVATE KEY" in label:
        kind = "private-key"
    elif "CERTIFICATE REQUEST" in label:
        kind = "certificate-request"
    elif "CERTIFICATE" in label:
        kind = "certificate"
    elif "PUBLIC KEY" in label:
        kind = "public-key"
    elif suffix in {".der", ".cer", ".crt"}:
        kind = "certificate"
    else:
        kind = "unknown"
    return {"file": rel, "kind": kind, "note": ""}


# --------------------------------------------------------------------------
# Scan
# --------------------------------------------------------------------------

def normalize_scope(project: Path, value: str) -> str:
    """``--only`` value as a posix path relative to the project ('' = the whole project)."""
    candidate = Path(value)
    if candidate.is_absolute():
        try:
            candidate = candidate.resolve().relative_to(project)
        except ValueError:
            raise ValueError(f"--only path outside the project: {value}") from None
    # "src/../lib" is "lib", and "../other" is outside the project (a usage error, not 0 files).
    normalized = os.path.normpath(candidate.as_posix()).replace("\\", "/")
    if normalized == ".." or normalized.startswith("../"):
        raise ValueError(f"--only path outside the project: {value}")
    parts = [part for part in normalized.split("/") if part not in {"", "."}]
    return "/".join(parts)


def _in_scope(rel: str, only: Sequence[str]) -> bool:
    if not only:
        return True
    return any(rel == prefix or rel.startswith(prefix.rstrip("/") + "/") for prefix in only)


def match_rules(text: str, profile: str) -> Iterable[Tuple[int, Rule, str]]:
    """(line number, rule, matched text) for every rule hit in ``text`` (comments already removed)."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        for rule in RULES:
            if profile not in rule.severity:
                continue
            match = rule.pattern.search(line)
            if not match:
                continue
            skip = rule.skip_if.get(profile) if rule.skip_if else None
            if skip is not None and any(skip.search(near) for near in lines[index:index + 1 + rule.skip_window]):
                continue
            yield index + 1, rule, match.group(0).strip()[:120]


def scan(project_path: str, profile: str = "commercial", path_filter=None, only: Sequence[str] = ()) -> Dict[str, Any]:
    project = Path(project_path).resolve()
    if path_filter is None:
        from audit_common import PathFilter
        path_filter = PathFilter(project)
    only = [scope for scope in (normalize_scope(project, p) for p in only) if scope]
    findings: List[Dict[str, Any]] = []
    pqc_present: List[Dict[str, Any]] = []
    trust: List[Dict[str, Any]] = []
    libraries: List[Dict[str, Any]] = []
    runtimes: List[Dict[str, Any]] = []
    lockfiles: List[str] = []
    gaps: List[str] = []
    counts = {"code": 0, "config": 0, "doc": 0}
    # The walk applies .gitignore unless --no-gitignore.
    private_key_label = (
        "Private key file in the project"
        + (", not ignored by git" if getattr(path_filter, "gitignore", True) else " (.gitignore not applied: --no-gitignore)")
        + " (kind from its name or PEM label; key material never printed)"
    )

    for path in path_filter.walk(project):
        if path.resolve() == SELF_PATH or path.is_symlink():
            continue
        rel = path.relative_to(project).as_posix()
        if not _in_scope(rel, only):
            continue
        kind = file_kind(path)
        manifest = path.name in TEXT_MANIFESTS or path.name in JSON_MANIFESTS
        if manifest:
            try:
                libs, rts = scan_manifest(path, rel)
            except OSError as error:
                gaps.append(f"{rel}: {error}")
                libs, rts = [], []
            libraries.extend(libs)
            runtimes.extend(rts)
            for lib in libs:
                if lib["library"] in UNMAINTAINED:
                    findings.append(_finding(5, "vulnerability", "PQ501", "Unmaintained cryptography library",
                                             "high", rel, 0, lib["library"], "test" if is_test_path(rel) else "config"))
        if path.name in {".nvmrc", ".node-version"} or path.name.startswith("Dockerfile") or path.name == "Containerfile":
            try:
                runtimes.extend(scan_runtime_file(path, rel))
            except OSError as error:
                gaps.append(f"{rel}: {error}")
        if kind is None:
            continue
        if kind == "doc":
            if not manifest:  # requirements*.txt was read above as a manifest
                counts["doc"] += 1
            continue
        if kind == "lockfile":
            lockfiles.append(rel)
            continue
        if kind == "trust":
            item = trust_material(path, rel)
            trust.append(item)
            if item["kind"] in {"private-key", "ssh-private-key"}:
                findings.append(_finding(1, "vulnerability", "PQ115", private_key_label,
                                         "critical", rel, 0, item["kind"], "test" if is_test_path(rel) else "config"))
            continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                gaps.append(f"{rel}: larger than 2 MB, not read")
                continue
            with open(path, "rb") as handle:
                if b"\0" in handle.read(8192):
                    continue  # binary
            text = read_text(path)
        except OSError as error:
            gaps.append(f"{rel}: {error}")
            continue
        counts[kind] += 1
        context = "test" if is_test_path(rel) else kind
        body = without_comments(text, path, kind)
        seen = set()
        for number, rule, matched in match_rules(body, profile):
            key = (number, rule.rule_id)
            if key in seen:
                continue
            seen.add(key)
            findings.append(_finding(rule.action, rule.kind, rule.rule_id, rule.label,
                                     rule.severity[profile], rel, number, matched, context))
        for number, line in enumerate(body.splitlines(), 1):
            match = PQC_PRESENT.search(line)
            if match:
                pqc_present.append({"file": rel, "line": number, "match": match.group(0), "context": context})

    for runtime in runtimes:
        if runtime["runtime"] == "go" and runtime["note"].startswith("below"):
            findings.append(_finding(5, "lead", "PQ502", "Go below 1.24: no hybrid ML-KEM default in crypto/tls",
                                     "low", runtime["file"], 0, f"go {runtime['declared']}",
                                     "test" if is_test_path(runtime["file"]) else "config"))

    findings.sort(key=lambda f: (-SEVERITY_RANK[f["severity"]], f["context"] == "test", f["action"], f["file"], f["line"]))
    for index, finding in enumerate(findings, 1):
        finding["id"] = f"PQ-F{index:03d}"
    summary: Dict[str, Any] = {level: 0 for level in SEVERITY_RANK}
    for finding in findings:
        summary[finding["severity"]] += 1
    summary["total"] = len(findings)
    summary["in_tests"] = sum(1 for f in findings if f["context"] == "test")
    summary["by_action"] = {str(a): sum(1 for f in findings if f["action"] == a) for a in ACTIONS}
    nothing = counts["code"] + counts["config"] == 0 and not trust and not libraries and not runtimes
    summary["status"] = "SKIPPED (no source, configuration, manifest or certificate file to scan)" if nothing else (
        "REVIEW" if findings else "NO LEADS")
    return {
        "tool": "pqc_audit",
        "project": str(project),
        "profile": profile,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scope": only or ["."],
        "scanned": {"code_files": counts["code"], "config_files": counts["config"],
                    "documents_not_read": counts["doc"], "lockfiles_listed": len(lockfiles)},
        "summary": summary,
        "findings": findings,
        "pqc_present": pqc_present,
        "trust_material": trust,
        "crypto_libraries": libraries,
        "runtimes": runtimes,
        "lockfiles": lockfiles,
        "gaps": gaps,
        "actions": {str(k): v for k, v in ACTIONS.items()},
        "not_covered": [
            "live endpoints (negotiated TLS groups are confirmed in a handshake, never by this scan)",
            "contents of certificates, keys and keystores (algorithm and size need the owner or a read-only openssl command)",
            "infrastructure outside the repository (load balancers, CDN, HSM/KMS, vendor products)",
        ],
    }


def _finding(action: int, kind: str, rule_id: str, label: str, severity: str, rel: str, line: int,
             matched: str, context: str) -> Dict[str, Any]:
    return {"action": action, "kind": kind, "rule": rule_id, "label": label, "severity": severity,
            "file": rel, "line": line, "match": matched, "context": context}


def should_fail(report: Dict[str, Any], threshold: str) -> bool:
    if threshold == "none":
        return False
    rank = SEVERITY_RANK[threshold]
    return any(f["context"] != "test" and SEVERITY_RANK[f["severity"]] >= rank for f in report["findings"])


def print_summary(report: Dict[str, Any], excluded: str) -> None:
    summary = report["summary"]
    print(f"\n{'=' * 60}\nPost-quantum inventory: {report['project']}\nProfile: {report['profile']}\n{'=' * 60}")
    print(excluded)
    scanned = report["scanned"]
    print(f"Status: {summary['status']}")
    print(f"Files: {scanned['code_files']} code, {scanned['config_files']} configuration, "
          f"{scanned['documents_not_read']} documents not read, {scanned['lockfiles_listed']} lockfiles listed")
    print(f"Findings: {summary['total']} ({summary['in_tests']} in tests)")
    for level in ("critical", "high", "medium", "low", "info"):
        print(f"  {level}: {summary[level]}")
    for action, title in ACTIONS.items():
        print(f"  action {action} ({title}): {summary['by_action'][str(action)]}")
    for finding in report["findings"][:40]:
        where = f"{finding['file']}:{finding['line']}" if finding["line"] else finding["file"]
        print(f"  - {finding['id']} [{finding['severity']}] A{finding['action']} {where} {finding['label']} ({finding['match']})"
              + (" [test]" if finding["context"] == "test" else ""))
    if len(report["findings"]) > 40:
        print(f"  ... {len(report['findings']) - 40} more in the JSON output")
    print(f"Post-quantum algorithms already present: {len(report['pqc_present'])}")
    print(f"Trust material: {len(report['trust_material'])} file(s); crypto libraries: {len(report['crypto_libraries'])}; "
          f"runtime declarations: {len(report['runtimes'])}")
    for gap in report["gaps"]:
        print(f"  gap: {gap}")
    print("=" * 60)


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Static post-quantum cryptography inventory (leads, not verdicts)")
    parser.add_argument("project_path", nargs="?", default=".", help="Project directory to scan")
    parser.add_argument("--profile", choices=PROFILES, default="commercial")
    parser.add_argument("--only", action="append", default=[], metavar="PATH",
                        help="Limit the scan to this path, relative to the project (repeatable)")
    parser.add_argument("--output", choices=["json", "summary"], default="json")
    parser.add_argument("--report", metavar="FILE",
                        help="Also write the JSON report to FILE (UTF-8; parent folders are created)")
    parser.add_argument("--fail-on", choices=["none", "low", "medium", "high", "critical"], default="none",
                        help="Exit 1 when a finding outside test files is at or above this severity (default: none)")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    project = Path(args.project_path).resolve()
    if not project.is_dir():
        print(json.dumps({"error": f"Directory not found: {project}"}))
        return EXIT_USAGE
    for value in args.only:
        try:
            scope = normalize_scope(project, value)
        except ValueError as error:
            print(json.dumps({"error": str(error)}))
            return EXIT_USAGE
        if not (project / scope).exists():
            print(json.dumps({"error": f"--only path not found: {value}"}))
            return EXIT_USAGE
    path_filter = path_filter_from_args(project, args)
    report = scan(str(project), args.profile, path_filter, args.only)
    report["excluded"] = path_filter.describe()
    if args.report:
        target = Path(args.report)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))
    if args.output == "summary":
        print_summary(report, report["excluded"])
    else:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    if report["summary"]["status"].startswith("SKIPPED"):
        return EXIT_SKIPPED
    return EXIT_FAIL if should_fail(report, args.fail_on) else EXIT_PASS


if __name__ == "__main__":
    raise SystemExit(main())
