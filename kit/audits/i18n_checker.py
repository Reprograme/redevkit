#!/usr/bin/env python3
"""Audit locale completeness and likely user-facing hard-coded strings.

Locale files are recognised in nested layouts (``locales/en/common.json``) and
in flat layouts (``locales/en.json``, ``messages/pt-BR.json``): the language is
taken from the file name when the name is a locale code, otherwise from the
parent directory. A JSON that is not part of a locale layout (``data/id.json``,
``locales/config.json`` next to ``locales/en.json``) is not a language (see
``find_locale_files``). Locale JSON is read as UTF-8 with or without a BOM.

Paths follow the shared exclusion policy (``audit_common.PathFilter``) plus
test and spec folders.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import PathFilter, add_exclusion_arguments, path_filter_from_args  # noqa: E402

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3

# i18n-specific directories, on top of the shared exclusion defaults.
SKIP_DIRS = {"tests", "test", "__tests__", "spec", "specs"}
LOCALE_DIRS = {"locales", "locale", "translations", "lang", "langs", "i18n", "messages", "l10n"}

# ISO 639-1 language codes plus a few common ISO 639-3 codes used by i18n libraries.
LANGUAGE_CODES = set(
    "aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cs cu cv cy "
    "da de dv dz ee el en eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu "
    "hy hz ia id ie ig ii ik io is it iu ja jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb "
    "lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv ny oc oj om "
    "or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw "
    "ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu "
    "fil haw yue cmn ast ckb sco gsw".split()
)
LOCALE_NAME = re.compile(r"^(?P<lang>[A-Za-z]{2,3})(?:[-_](?:[A-Za-z]{4}|[A-Za-z]{2}|\d{3}))*$")


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def is_locale_code(name: str) -> bool:
    match = LOCALE_NAME.match(name)
    return bool(match) and match.group("lang").lower() in LANGUAGE_CODES


def locale_identity(path: Path, root: Path) -> Tuple[str, str]:
    """Return (language, namespace) for a locale file.

    * flat layout ``messages/en.json`` -> ("en", "messages")
    * nested layout ``locales/en/common.json`` -> ("en", "locales/common")
    """
    try:
        rel = path.relative_to(root)
    except ValueError:
        rel = path
    parent = rel.parent
    if is_locale_code(path.stem):
        return path.stem, parent.as_posix() or "."
    if is_locale_code(parent.name):
        return parent.name, (parent.parent / path.stem).as_posix()
    return parent.name or ".", path.stem
CODE_TYPES = {".tsx": "jsx", ".jsx": "jsx", ".ts": "jsx", ".js": "jsx", ".vue": "vue", ".py": "python"}
I18N_PATTERNS = (
    re.compile(r"\buseTranslation\s*\("),
    re.compile(r"\buseTranslations\s*\("),
    re.compile(r"(?<![\w$])t\s*\(\s*[\"']"),
    re.compile(r"\$t\s*\("),
    re.compile(r"\bgettext\s*\("),
    re.compile(r"(?<!\w)_\s*\(\s*[\"']"),
    re.compile(r"\bFormattedMessage\b"),
    re.compile(r"\bi18n\."),
)
HARDCODED_PATTERNS = {
    "jsx": (
        re.compile(r">\s*([A-Z][A-Za-z][A-Za-z\s!?.,'-]{2,80})\s*</"),
        re.compile(r"(?:title|placeholder|label|alt|aria-label)=[\"']([A-Z][A-Za-z\s!?.,'-]{2,80})[\"']"),
    ),
    "vue": (
        re.compile(r">\s*([A-Z][A-Za-z][A-Za-z\s!?.,'-]{2,80})\s*</"),
        re.compile(r"(?:title|placeholder|label|alt|aria-label)=[\"']([A-Z][A-Za-z\s!?.,'-]{2,80})[\"']"),
    ),
    "python": (
        re.compile(r"\bflash\s*\(\s*[\"']([A-Z][^\"']{4,100})[\"']"),
    ),
}


def walk_files(root: Path, path_filter: Optional[PathFilter] = None):
    """Yield non-excluded files under root (exclusion by path segment, never by substring)."""
    path_filter = path_filter if path_filter is not None else PathFilter(root, extra_dirs=SKIP_DIRS)
    yield from path_filter.walk(root)


def find_locale_files(root: Path, path_filter: Optional[PathFilter] = None) -> List[Path]:
    """Locale files: ``.po`` files and the JSON files of a locale layout.

    * A JSON named as a locale code (``en.json``) counts inside a locale folder (``locales/``, ``i18n/``...)
      or next to another locale-named JSON; a lone ``data/id.json`` or ``ast.json`` is data, not a language.
    * Inside a locale folder, a JSON whose folder is a locale code (``locales/en/common.json``) counts.
    * Any other JSON of a locale folder counts only when that folder has no locale layout; next to
      ``en.json`` or ``en/``, a ``config.json`` is not a language.
    """
    found = set()
    candidates: List[Tuple[Path, bool]] = []
    for path in walk_files(root, path_filter):
        if path.suffix == ".po":
            found.add(path)
        elif path.suffix == ".json":
            parts = {part.lower() for part in path.relative_to(root).parts[:-1]}
            candidates.append((path, bool(parts & LOCALE_DIRS)))
    locale_named: Dict[Path, int] = {}  # folder -> how many locale-named JSON files it holds
    nested: set = set()  # folders with a locale-named subfolder holding JSON (locales/en/...)
    for path, _ in candidates:
        if is_locale_code(path.stem):
            locale_named[path.parent] = locale_named.get(path.parent, 0) + 1
        if is_locale_code(path.parent.name):
            nested.add(path.parent.parent)
    for path, in_locale_dir in candidates:
        if is_locale_code(path.stem):
            if in_locale_dir or locale_named[path.parent] >= 2:
                found.add(path)
        elif in_locale_dir and (is_locale_code(path.parent.name)
                                or (path.parent not in locale_named and path.parent not in nested)):
            found.add(path)
    return sorted(found)


def flatten_keys(value: Any, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    if not isinstance(value, dict):
        return keys
    for key, child in value.items():
        name = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(child, dict):
            keys.update(flatten_keys(child, name))
        else:
            keys.add(name)
    return keys


def check_locale_completeness(locale_files: list[Path], root: Path) -> dict[str, Any]:
    if not locale_files:
        return {"status": "not_applicable", "files": 0, "languages": [], "issues": [], "notes": ["No locale files found."]}

    locales: dict[str, dict[str, set[str]]] = {}
    issues: list[dict[str, str]] = []
    for path in locale_files:
        if path.suffix == ".po":
            continue
        try:
            content = json.loads(path.read_text("utf-8-sig"))
        except (OSError, ValueError) as exc:  # ValueError: invalid JSON or invalid UTF-8
            issues.append({"severity": "high", "file": path.relative_to(root).as_posix(), "issue": f"Invalid locale JSON: {exc}"})
            continue
        language, namespace = locale_identity(path, root)
        locales.setdefault(language, {})[namespace] = flatten_keys(content)

    languages = sorted(locales)
    if len(languages) >= 2:
        english = [lang for lang in languages if lang.lower().split("-")[0].split("_")[0] == "en"]
        base = english[0] if english else max(languages, key=lambda lang: sum(len(k) for k in locales[lang].values()))
        namespaces = set().union(*(set(locales[lang]) for lang in languages))
        for namespace in sorted(namespaces):
            base_keys = locales[base].get(namespace, set())
            for language in languages:
                if language == base:
                    continue
                keys = locales[language].get(namespace, set())
                missing = sorted(base_keys - keys)
                extra = sorted(keys - base_keys)
                if missing:
                    issues.append({"severity": "high", "file": f"{namespace} [{language}]", "issue": f"Missing {len(missing)} key(s) present in {base}: {', '.join(missing[:8])}"})
                if extra:
                    issues.append({"severity": "medium", "file": f"{namespace} [{language}]", "issue": f"Has {len(extra)} extra key(s) not in {base}"})

    return {"status": "checked", "files": len(locale_files), "languages": languages, "issues": issues, "notes": []}


def iter_code_files(root: Path, path_filter: Optional[PathFilter] = None):
    for path in walk_files(root, path_filter):
        if path.suffix.lower() in CODE_TYPES:
            yield path


def project_uses_i18n(root: Path, code_files: list[Path], locale_files: list[Path]) -> bool:
    if locale_files:
        return True
    package = root / "package.json"
    if package.is_file():
        try:
            text = package.read_text("utf-8", errors="ignore").lower()
            if any(name in text for name in ("i18next", "next-intl", "react-intl", "vue-i18n", "@lingui")):
                return True
        except OSError:
            pass
    for path in code_files[:200]:
        try:
            content = path.read_text("utf-8", errors="ignore")
        except OSError:
            continue
        if any(pattern.search(content) for pattern in I18N_PATTERNS):
            return True
    return False


def check_hardcoded_strings(root: Path, code_files: list[Path], enforce: bool) -> dict[str, Any]:
    if not enforce:
        return {"status": "not_applicable", "files_checked": 0, "files_using_i18n": 0, "issues": [], "notes": ["No i18n framework or locale files detected."]}

    issues: list[dict[str, Any]] = []
    files_using_i18n = 0
    checked = 0
    for path in code_files[:500]:
        try:
            content = path.read_text("utf-8", errors="ignore")
        except OSError:
            continue
        checked += 1
        has_i18n = any(pattern.search(content) for pattern in I18N_PATTERNS)
        if has_i18n:
            files_using_i18n += 1
            continue
        file_type = CODE_TYPES[path.suffix.lower()]
        for pattern in HARDCODED_PATTERNS[file_type]:
            for match in pattern.finditer(content):
                value = match.group(1).strip()
                if value.lower().startswith(("http", "error", "warning")):
                    continue
                line = content.count("\n", 0, match.start()) + 1
                issues.append({
                    "severity": "medium",
                    "file": path.relative_to(root).as_posix(),
                    "line": line,
                    "issue": "Likely user-facing hard-coded string",
                    "text": value[:100],
                })
                if len(issues) >= 100:
                    break
            if len(issues) >= 100:
                break
        if len(issues) >= 100:
            break
    return {"status": "checked", "files_checked": checked, "files_using_i18n": files_using_i18n, "issues": issues, "notes": []}


def audit(root: Path, strict: bool = False, path_filter: Optional[PathFilter] = None) -> dict[str, Any]:
    path_filter = path_filter if path_filter is not None else PathFilter(root, extra_dirs=SKIP_DIRS)
    locale_files = find_locale_files(root, path_filter)
    code_files = list(iter_code_files(root, path_filter))
    enforce = strict or project_uses_i18n(root, code_files, locale_files)
    locale = check_locale_completeness(locale_files, root)
    code = check_hardcoded_strings(root, code_files, enforce)
    findings = locale["issues"] + code["issues"]
    high = sum(item["severity"] == "high" for item in findings)
    medium = sum(item["severity"] == "medium" for item in findings)
    return {
        "project": str(root),
        "applicable": enforce,
        "locale_check": locale,
        "code_check": code,
        "summary": {"total": len(findings), "high": high, "medium": medium, "passed": high == 0},
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Check locale completeness and likely hard-coded UI strings")
    parser.add_argument("project", nargs="?", default=".")
    parser.add_argument("--strict", action="store_true", help="Scan hard-coded strings even when no i18n setup is detected")
    parser.add_argument("--json", action="store_true", dest="as_json")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    root = Path(args.project).resolve()
    if not root.is_dir():
        parser.error(f"Project directory does not exist: {root}")
    report = audit(root, args.strict, path_filter_from_args(root, args, extra_dirs=SKIP_DIRS))
    if not report["applicable"]:
        reason = "no i18n framework or locale files detected"
        if args.as_json:  # --json prints only JSON: the verdict is a value on its own line, which the orchestrators read
            report["status"] = "skipped"
            report["reason"] = reason
            report["verdict"] = f"SKIPPED ({reason})"
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print(f"i18n Audit: {root}")
            print(f"SKIPPED ({reason})")
        return EXIT_SKIPPED
    if args.as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"i18n Audit: {root}")
        locale = report["locale_check"]
        code = report["code_check"]
        print(f"Locale files: {locale['files']} | Languages: {', '.join(locale['languages']) or 'unknown'}")
        print(f"Code files checked: {code['files_checked']} | Files using i18n: {code['files_using_i18n']}")
        for item in (locale["issues"] + code["issues"])[:30]:
            line = f":{item['line']}" if "line" in item else ""
            print(f"[{item['severity'].upper()}] {item['file']}{line} - {item['issue']}")
        print("[PASS] No blocking i18n issues." if report["summary"]["passed"] else "[FAIL] Blocking i18n issues found.")
    return EXIT_PASS if report["summary"]["passed"] else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
