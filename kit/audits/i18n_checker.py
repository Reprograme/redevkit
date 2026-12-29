#!/usr/bin/env python3
"""Audit locale completeness and likely user-facing hard-coded strings.

Locale files are recognised in nested layouts (``locales/en/common.json``) and
in flat layouts (``locales/en.json``, ``messages/pt-BR.json``): the language is
taken from the file name when the name is a locale code, otherwise from the
folder below ``locales/`` that is one, at any depth (``locales/en/auth/login.json``),
otherwise from the code beside another name (``messages.en.json``, ``en.common.json``,
``translation_pt_BR.json``). A file with no code at all is not compared when others have one.
A JSON that is not part of a locale layout (``data/id.json``,
``locales/config.json`` next to ``locales/en.json``) is not a language (see
``find_locale_files``). Locale JSON is read as UTF-8 with or without a BOM.

A regional variant needs only what differs from its language: ``en-GB.json`` falls back
to ``en.json`` (i18next, vue-i18n), and a note says how many keys come from there.

Plural forms follow each language: Japanese has no ``item_one``, Portuguese must
have it (see ``plural_categories``). ``.po`` files are found but not validated:
that part is SKIPPED, and so is the audit when there is no code file to check.

Paths follow the shared exclusion policy (``audit_common.PathFilter``) plus
test and spec folders.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import PathFilter, add_exclusion_arguments, is_test_file, path_filter_from_args  # noqa: E402
from accessibility_checker import _tag_spans, strip_comments  # noqa: E402  (JSX-aware)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
MAX_CODE_FILES = 500
MAX_STRINGS = 100
PO_NOT_VALIDATED = ".po files not validated"
# Locale formats that are found and not read, as ``.po``: the output names them.
UNREAD_SUFFIXES = {".ts", ".js", ".mjs", ".cjs", ".yml", ".yaml", ".php", ".arb", ".properties", ".toml", ".json5", ".ftl", ".xlf"}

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


def language_folder(folders: Sequence[str]) -> Optional[int]:
    """Index of the folder that names the language, or None.

    It is the first locale code below the innermost locale folder that has one below it:
    ``locales/en/auth`` -> ``en``, ``src/io/locales/en`` -> ``en``, ``i18n/en/messages`` -> ``en``. Without
    a locale folder only the immediate folder can name the language.
    """
    for index in range(len(folders) - 1, -1, -1):
        if folders[index].lower() in LOCALE_DIRS:
            for below in range(index + 1, len(folders)):
                if is_locale_code(folders[below]):
                    return below
    if folders and is_locale_code(folders[-1]):
        return len(folders) - 1
    return None


def coded_name(stem: str) -> Tuple[Optional[str], str]:
    """(locale code, the rest) of a file name that holds both, (None, ``stem``) without a code.

    ``messages.en``, ``translation_pt_BR``, ``app-en`` and ``en.common``.
    """
    for separator in re.finditer(r"(?<=.)[._-]", stem):
        if is_locale_code(stem[separator.end():]):
            return stem[separator.end():], stem[:separator.start()]
    head, _, rest = stem.partition(".")
    return (head, rest) if rest and is_locale_code(head) else (None, stem)


def locale_identity(path: Path, root: Path, read_name: bool = True) -> Tuple[str, str]:
    """Return (language, namespace) for a locale file; ``read_name`` False ignores a code beside another name.

    * flat layout ``messages/en.json`` -> ("en", "messages")
    * nested layout ``locales/en/common.json`` -> ("en", "locales/common"), at any depth:
      ``locales/en/auth/login.json`` -> ("en", "locales/auth/login")
    * code beside another name ``i18n/messages.en.json`` -> ("en", "i18n/messages")
    * no code: the folder stands for the language ``i18n/english/app.json`` -> ("english", "app")
    """
    try:
        rel = path.relative_to(root)
    except ValueError:
        rel = path
    folders = list(rel.parts[:-1])
    index = language_folder(folders)
    if is_locale_code(path.stem):
        if index is not None and folders[index].lower() == path.stem.lower():
            del folders[index]  # locales/en/en.json: the folder repeats the language, it is not a namespace
        return path.stem, "/".join(folders) or "."
    code, name = coded_name(path.stem) if read_name else (None, path.stem)
    if index is not None:
        if code is None or code.lower() != folders[index].lower():
            name = path.stem  # locales/en/home.en.json repeats the language; locales/en/how-to.json does not
        return folders[index], "/".join(folders[:index] + folders[index + 1:] + [name])
    if code is not None:
        return code, "/".join(folders + [name])
    return rel.parent.name or ".", path.stem


# Plural categories (Unicode CLDR 48, common/supplemental/plurals.xml and ordinals.xml; in Node:
# ``new Intl.PluralRules(lang).resolvedOptions().pluralCategories``). A cardinal language that is not
# listed has "one" and "other"; an ordinal one has only "other".
CARDINAL_CATEGORIES = {
    "other": "bm bo cmn dz id ig ii ja jv km ko lo ms my sg su th to vi wo yo yue zh",
    "one many other": "ca es fr it pt",
    "one few other": "bs hr ro sr",
    "one two other": "he iu se",
    "zero one other": "cv lv",
    "one two few other": "gd sl",
    "one few many other": "be cs lt pl ru sk uk",
    "one two few many other": "br ga gv mt",
    "zero one two few many other": "ar cy kw",
}
ORDINAL_CATEGORIES = {
    "one other": "fil fr ga hu hy lo ms ne ro sv tl vi",
    "few other": "be tk uk",
    "many other": "it kk sc",
    "one many other": "ka kw sq",
    "one two few other": "ca en gd mr",
    "one two many other": "mk",
    "one few many other": "az",
    "one two few many other": "as bn gu hi or",
    "zero one two few many other": "cy",
}
# One plural form of a message: i18next ``item_one`` and ``place_ordinal_two``, nested ``item.one``.
PLURAL_FORM = re.compile(r"^(?P<stem>.+?(?:(?P<ordinal>_ordinal)?_|\.))(?P<category>zero|one|two|few|many)$")


def plural_categories(language: str, ordinal: bool = False) -> set[str]:
    code = re.split(r"[-_]", language.lower())[0]
    for categories, languages in (ORDINAL_CATEGORIES if ordinal else CARDINAL_CATEGORIES).items():
        if code in languages.split():
            return set(categories.split())
    return {"other"} if ordinal else {"one", "other"}


def is_other_language_plural(key: str, language: str, base_keys: set[str]) -> bool:
    """True when ``key`` is a plural form that ``language`` does not have, so it is not missing there.

    The base must hold the ``other`` form too: ``step_one`` and ``step_two`` alone are ordinary keys.
    """
    form = PLURAL_FORM.match(key)
    return bool(form) and form.group("stem") + "other" in base_keys and (
        form.group("category") not in plural_categories(language, bool(form.group("ordinal"))))


def is_own_plural(key: str, language: str, base_keys: set[str]) -> bool:
    """True when ``key`` is a plural form that ``language`` has and the base language may lack.

    i18next accepts ``_zero`` in every language.
    """
    form = PLURAL_FORM.match(key)
    return bool(form) and form.group("stem") + "other" in base_keys and (
        form.group("category") in plural_categories(language, bool(form.group("ordinal"))) | {"zero"})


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
# A letter of any alphabet ("Página", "Olá"). The text must also not start with a lowercase letter, which
# ``re`` cannot say for every alphabet: check_hardcoded_strings tests it.
_LETTER = r"[^\W\d_]"
_UI_TEXT = _LETTER + r"(?:" + _LETTER + r"|[\s\d!?.,:;()&'-]){2,80}"
_MARKUP_PATTERNS = (
    re.compile(r">\s*(" + _LETTER + _UI_TEXT + r")\s*</"),
    re.compile(r"(?:title|placeholder|label|alt|aria-label)=[\"'](" + _UI_TEXT + r")[\"']"),
)
HARDCODED_PATTERNS = {
    "jsx": _MARKUP_PATTERNS,
    "vue": _MARKUP_PATTERNS,
    "python": (
        re.compile(r"\bflash\s*\(\s*[\"'](" + _LETTER + r"[^\"']{4,100})[\"']"),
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
    * Inside a locale folder, a JSON below a locale code (``locales/en/common.json``,
      ``locales/en/auth/login.json``) counts.
    * Any other JSON of a locale folder counts only when there is no locale layout in that folder, above it
      or below it; next to ``en.json`` or ``en/``, a ``config.json`` is not a language.
    """
    found = set()
    candidates: List[Tuple[Path, bool]] = []
    for path in walk_files(root, path_filter):
        if path.suffix == ".po":
            found.add(path)
        elif path.suffix.lower() in UNREAD_SUFFIXES:
            folders = path.relative_to(root).parts[:-1]
            if any(part.lower() in LOCALE_DIRS for part in folders) and not is_test_file(path.relative_to(root)) and (
                    is_locale_code(path.stem) or language_folder(folders) is not None):
                found.add(path)
        elif path.suffix == ".json":
            parts = {part.lower() for part in path.relative_to(root).parts[:-1]}
            candidates.append((path, bool(parts & LOCALE_DIRS)))
    locale_named: Dict[Path, int] = {}  # folder -> how many locale-named JSON files it holds
    layouts: set = set()  # folders that hold a locale layout: en.json, or en/ with JSON below it
    others: List[Path] = []
    for path, in_locale_dir in candidates:
        if is_locale_code(path.stem):
            locale_named[path.parent] = locale_named.get(path.parent, 0) + 1
        if in_locale_dir:
            folders = path.relative_to(root).parts[:-1]
            index = language_folder(folders)
            if is_locale_code(path.stem):
                layouts.add(path.parent)
            elif index is not None:
                layouts.add(root.joinpath(*folders[:index]))
                found.add(path)
            else:
                others.append(path)
    for path, in_locale_dir in candidates:
        if is_locale_code(path.stem) and (in_locale_dir or locale_named[path.parent] >= 2):
            found.add(path)
    for path in others:
        folder = path.parent
        if not any(folder == layout or layout in folder.parents or folder in layout.parents for layout in layouts):
            found.add(path)
    return sorted(found)


def _entries(value: Any, prefix: str) -> Iterator[Tuple[str, Any]]:
    """(key, value) below ``value``. A list of objects (``faq: [{ q, a }]``) is read as an object, by index: ``faq.0.q``."""
    for key, child in value.items() if isinstance(value, dict) else ():
        if isinstance(child, list) and (not child or any(isinstance(item, dict) for item in child)):
            child = {str(index): item for index, item in enumerate(child)}
        yield f"{prefix}.{key}" if prefix else str(key), child


def flatten_keys(value: Any, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    for name, child in _entries(value, prefix):
        if isinstance(child, dict):
            keys.update(flatten_keys(child, name))
        else:
            keys.add(name)
    return keys


def empty_keys(value: Any, prefix: str = "") -> set[str]:
    """The keys whose text is empty."""
    keys: set[str] = set()
    for name, child in _entries(value, prefix):
        if isinstance(child, dict):
            keys |= empty_keys(child, name)
        elif isinstance(child, str) and not child.strip():
            keys.add(name)
    return keys


def parent_locales(language: str, languages: Sequence[str]) -> List[str]:
    """The broader locales of ``languages`` that ``language`` falls back to: ``zh-Hant-HK`` -> ``zh-Hant``, ``zh``."""
    by_tag = {re.sub("_", "-", name).lower(): name for name in languages}
    tags = re.split(r"[-_]", language.lower())
    broader = ("-".join(tags[:length]) for length in range(len(tags) - 1, 0, -1))
    return [by_tag[tag] for tag in broader if tag in by_tag]


def check_locale_completeness(locale_files: list[Path], root: Path) -> dict[str, Any]:
    if not locale_files:
        return {"status": "not_applicable", "files": 0, "languages": [], "issues": [], "notes": ["No locale files found."]}

    locales: dict[str, dict[str, set[str]]] = {}
    issues: list[dict[str, str]] = []
    # "app_it" is Italian next to "app_en"; alone, as "how-to", it is only a name. A dot ("app.it") leaves no doubt.
    codes: Dict[Tuple[Path, str], set] = {}
    empty: dict[str, dict[str, set[str]]] = {}
    for path in locale_files:
        code, name = coded_name(path.stem)
        codes.setdefault((path.parent, name), set()).add(code)
    for path in locale_files:
        if path.suffix != ".json":
            continue
        try:
            content = json.loads(path.read_text("utf-8-sig"))
        except (OSError, ValueError) as exc:  # ValueError: invalid JSON or invalid UTF-8
            issues.append({"severity": "high", "file": path.relative_to(root).as_posix(), "issue": f"Invalid locale JSON: {exc}"})
            continue
        read_name = "." in path.stem or len(codes[(path.parent, coded_name(path.stem)[1])]) > 1
        language, namespace = locale_identity(path, root, read_name)
        locales.setdefault(language, {})[namespace] = flatten_keys(content)
        empty.setdefault(language, {})[namespace] = empty_keys(content)

    # A name without a code (the messages.json that Angular extracts, a config.json) is no language next to files
    # that have one, and the folder locales/ itself never is; i18n/english/ and i18n/spanish/ are compared.
    coded = {language for language in locales if is_locale_code(language)}
    unnamed = [language for language in sorted(locales)
               if language not in coded and (coded or language.lower() in LOCALE_DIRS)]
    notes = [f"{language}/{namespace}" for language in unnamed for namespace in sorted(locales.pop(language))]
    notes = [f"SKIPPED (no locale code in the name, not compared: {', '.join(notes[:8])}{', ...' if len(notes) > 8 else ''})"] if notes else []

    languages = sorted(locales)
    if len(languages) >= 2:
        english = [lang for lang in languages if lang.lower().split("-")[0].split("_")[0] == "en"]
        # ``en`` itself, else the English variant (or, without English, the language) with the most keys
        base = next((lang for lang in english if lang.lower() == "en"), None) or max(
            english or languages, key=lambda lang: sum(len(keys) for keys in locales[lang].values()))
        namespaces = set().union(*(set(locales[lang]) for lang in languages))
        parents = {lang: parent_locales(lang, languages) for lang in languages}
        inherited: Dict[str, int] = {}
        for namespace in sorted(namespaces):
            base_keys = locales[base].get(namespace, set())
            for language in languages:
                if language == base:
                    continue
                keys = locales[language].get(namespace, set())
                missing = sorted(key for key in base_keys - keys if not is_other_language_plural(key, language, base_keys))
                fallback = set().union(*(locales[parent].get(namespace, set()) for parent in parents[language]))
                inherited[language] = inherited.get(language, 0) + len(fallback.intersection(missing))
                missing = [key for key in missing if key not in fallback]
                extra = sorted(key for key in keys - base_keys if not is_own_plural(key, language, base_keys))
                if missing:
                    # a variant of the base's own language (en-GB next to a base en-US) shows the base text: no blocker
                    severity = "medium" if language in english and base in english else "high"
                    issues.append({"severity": severity, "file": f"{namespace} [{language}]", "issue": f"Missing {len(missing)} key(s) present in {base}: {', '.join(missing[:8])}"})
                # What an extractor (i18next-parser) writes for a key it adds: the screen shows nothing.
                blank = sorted(empty[language].get(namespace, set()) & base_keys - empty[base].get(namespace, set()))
                if blank:
                    issues.append({"severity": "medium", "file": f"{namespace} [{language}]", "issue": f"{len(blank)} key(s) without a translation (empty text): {', '.join(blank[:8])}"})
                if extra:
                    issues.append({"severity": "medium", "file": f"{namespace} [{language}]", "issue": f"Has {len(extra)} extra key(s) not in {base}"})
        notes += [f"{language}: {count} key(s) fall back to {' or '.join(parents[language])} (they are missing in a library "
                  "without this fallback, such as next-intl or react-intl)" for language, count in sorted(inherited.items()) if count]

    unread = sorted({path.suffix.lower() for path in locale_files} - {".json"})
    po_files = sum(path.suffix != ".json" for path in locale_files)
    return {
        "status": "skipped" if po_files == len(locale_files) else "checked",
        "files": len(locale_files),
        "languages": languages,
        "issues": issues,
        "notes": ([f"SKIPPED ({', '.join(unread)} files not validated)"] if po_files else []) + notes,
    }


def iter_code_files(root: Path, path_filter: Optional[PathFilter] = None):
    for path in walk_files(root, path_filter):
        if path.suffix.lower() in CODE_TYPES and not is_test_file(path.relative_to(root)):
            yield path


def read_source(path: Path) -> str:
    """The text of a source file: UTF-8, or UTF-16 by its byte order mark. A byte that does not decode (Latin-1) is
    dropped, as it always was: a U+FFFD in its place is no letter, and the text around it would not be read as text."""
    data = path.read_bytes()  # one read: as ``audit_common.read_text``, but for the byte that does not decode
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return data.decode(encoding, errors="ignore").replace("\r\n", "\n").replace("\r", "\n")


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
            content = read_source(path)
        except OSError:
            continue
        if any(pattern.search(content) for pattern in I18N_PATTERNS):
            return True
    return False


def without_messages(content: str) -> str:
    """JSX without its comments and without the text of ``<Trans>``, which is the message (react-i18next, Lingui)."""
    content = strip_comments(content)
    out, index = [], 0
    for start, _, end in _tag_spans(content, "Trans"):
        close = content.find("</Trans", end)
        if start < index or content.endswith("/>", start, end) or close == -1:
            continue
        out += (content[index:end], re.sub(r"[^\n]", " ", content[end:close]))
        index = close
    return "".join(out) + content[index:]


def check_hardcoded_strings(root: Path, code_files: list[Path], enforce: bool) -> dict[str, Any]:
    if not enforce:
        return {"status": "not_applicable", "files_checked": 0, "files_using_i18n": 0, "issues": [], "notes": ["No i18n framework or locale files detected."]}

    issues: list[dict[str, Any]] = []
    files_using_i18n = 0
    checked = 0
    for path in code_files[:MAX_CODE_FILES]:
        try:
            content = read_source(path)
        except OSError:
            continue
        checked += 1
        has_i18n = any(pattern.search(content) for pattern in I18N_PATTERNS)
        if has_i18n:
            files_using_i18n += 1  # still read: fixed text hides in half-translated files
        file_type = CODE_TYPES[path.suffix.lower()]
        if file_type == "jsx":
            content = without_messages(content)
        elif file_type == "vue":
            content = strip_comments(content, markup=True)
        for pattern in HARDCODED_PATTERNS[file_type]:
            for match in pattern.finditer(content):
                value = match.group(1).strip()
                if value[0].islower():
                    continue
                if value.lower().startswith("http") or value.lower() in ("error", "warning"):
                    continue
                line = content.count("\n", 0, match.start()) + 1
                issues.append({
                    "severity": "medium",
                    "file": path.relative_to(root).as_posix(),
                    "line": line,
                    "issue": "Likely user-facing hard-coded string",
                    "text": value[:100],
                })
                if len(issues) >= MAX_STRINGS:
                    break
            if len(issues) >= MAX_STRINGS:
                break
        if len(issues) >= MAX_STRINGS:
            break
    notes = []
    if len(issues) >= MAX_STRINGS:
        notes.append(f"The search for hard-coded strings stopped at the first {MAX_STRINGS} strings, after {checked} of {len(code_files)} code files.")
    if len(code_files) > MAX_CODE_FILES:
        notes.append(f"Found {len(code_files)} code files; only the first {MAX_CODE_FILES} were checked for hard-coded strings.")
    return {"status": "checked", "files_checked": checked, "files_using_i18n": files_using_i18n, "issues": issues, "notes": notes}


def audit(root: Path, strict: bool = False, path_filter: Optional[PathFilter] = None) -> dict[str, Any]:
    path_filter = path_filter if path_filter is not None else PathFilter(root, extra_dirs=SKIP_DIRS)
    locale_files = find_locale_files(root, path_filter)
    # ``locales/en.ts`` holds texts, not code that shows them
    texts = set(locale_files)
    code_files = [path for path in iter_code_files(root, path_filter) if path not in texts]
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
    reason = ""
    if not report["applicable"]:
        reason = "no i18n framework or locale files detected"
    elif report["locale_check"]["status"] == "skipped" and not report["code_check"]["files_checked"]:
        reason = report["locale_check"]["notes"][0][len("SKIPPED ("):-1]  # nothing else to check
    if reason:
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
        for note in locale["notes"] + code["notes"]:
            print(note)
        found = locale["issues"] + code["issues"]
        for item in found[:200]:
            line = f":{item['line']}" if "line" in item else ""
            print(f"[{item['severity'].upper()}] {item['file']}{line} - {item['issue']}")
        if len(found) > 200:
            print(f"... and {len(found) - 200} more (--json lists all of them)")
        print("[PASS] No blocking i18n issues." if report["summary"]["passed"] else "[FAIL] Blocking i18n issues found.")
    return EXIT_PASS if report["summary"]["passed"] else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
