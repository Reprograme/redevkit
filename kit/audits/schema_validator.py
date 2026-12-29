#!/usr/bin/env python3
"""
Schema Validator - Database schema validation.
Validates Prisma schemas and lists Drizzle schema files.

Usage:
    python schema_validator.py <project_path>

Checks:
    - Naming conventions (PascalCase models and enums)
    - Models without an identifier or a createdAt field
    - Index recommendations for ``...Id`` fields

Files are discovered with one directory walk under the shared exclusion policy
(``audit_common.PathFilter``; node_modules is never entered). Schema issues are advisory: the
audit passes with warnings. Only Prisma schemas are validated: Drizzle files
are listed as "not validated". With no schema files, with Drizzle files
only, or with Prisma files that declare no model or enum (nothing validated), it is SKIPPED.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import PathFilter, add_exclusion_arguments, path_filter_from_args, read_text, text_encoding  # noqa: E402

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
MAX_SCHEMAS = 10


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def walk_files(root: Path, path_filter: Optional[PathFilter] = None):
    path_filter = path_filter if path_filter is not None else PathFilter(root)
    yield from path_filter.walk(root)


# pgTable(...), pgTableCreator(...) of a project that prefixes its tables, snakeCase.table(...), and the tables of
# a named schema: pgSchema("app"), then app.table("users", {...}), maybe in another file
_DRIZZLE_TABLE = re.compile(r"\b(?:(?:pg|mysql|sqlite|singlestore|mssql|cockroach)Table(?:Creator)?|(?:snake|camel)Case\.table"
                            r"|(?:pg|mysql|singlestore|mssql|cockroach)Schema)\s*\("
                            r"|(?<!\bconsole)\.table\s*\(\s*([\"'`])[^\"'`\n]+\1\s*,")


def defines_drizzle_table(path: Path) -> bool:
    """A TypeScript file that defines tables with drizzle-orm, wherever it is (``src/db/schema.ts`` in its guide)."""
    try:
        text = read_text(path)
    except OSError:
        return False
    return "drizzle-orm" in text and _DRIZZLE_TABLE.search(text) is not None


def find_schema_files(project_path: Path, path_filter: Optional[PathFilter] = None) -> List[Tuple[str, Path]]:
    """Find database schema files outside node_modules and build output, the validated kind first.

    Prisma reads every ``.prisma`` file below its schema folder (``prisma/models/post.prisma``).
    """
    schemas: List[Tuple[str, Path]] = []
    for path in walk_files(project_path, path_filter):
        parent = path.parent.name.lower()
        name = path.name.lower()
        folders = {part.lower() for part in path.relative_to(project_path).parts[:-1]}
        if path.suffix == ".prisma" and (name == "schema.prisma" or folders & {"prisma", "schema"}):
            schemas.append(("prisma", path))
        elif path.suffix == ".ts" and (parent in {"drizzle", "schema"} and ("schema" in name or "table" in name)
                                       or defines_drizzle_table(path)):
            schemas.append(("drizzle", path))
    schemas.sort(key=lambda item: item[0] != "prisma")  # stable: validated schemas first
    return schemas


# A block ends at a line that starts with "}": a "}" inside a value (Json @default("{}")) does not end it.
MODEL_BLOCK = re.compile(r"^[ \t]*model\s+(\w+)\s*\{(.*?)^[ \t]*\}", re.MULTILINE | re.DOTALL)
FK_FIELD = re.compile(r"^[ \t]*(\w+Id)[ \t]+(\w[^\n]*)", re.MULTILINE)
ENUM_BLOCK = re.compile(r"^[ \t]*enum\s+(\w+)\s*{", re.MULTILINE)
_STRING_OR_COMMENT = re.compile(r'("(?:\\.|[^"\\\n])*")|//[^\n]*')


def _without_comments(text: str) -> str:
    return _STRING_OR_COMMENT.sub(lambda match: match.group(1) or "", text)


def declares_blocks(path: Path) -> bool:
    """True when the file has a model or an enum, all that this audit checks. An empty or broken schema has none."""
    try:
        text = _without_comments(read_text(path))
    except OSError:
        return True  # validate_prisma_schema reports it
    return bool(MODEL_BLOCK.search(text) or ENUM_BLOCK.search(text))


def _covered_by_index(field: str, attributes: str, model_body: str) -> bool:
    """The field already has an index in this model: its own @id/@unique, or the first place of an
    @@index, @@id or @@unique (a composite index serves queries on its first column)."""
    if re.search(r"(?<!@)@(?:id|unique)\b", attributes):
        return True
    name = re.escape(field) + r"\b"
    return bool(re.search(r"@@(?:index|id|unique)\([^\[\n]*\[\s*" + name, model_body))


def validate_prisma_schema(file_path: Path) -> List[str]:
    """Validate a Prisma schema file."""
    issues: List[str] = []
    try:
        # UTF-8, or UTF-16 by its byte order mark. A byte that does not decode (Latin-1) is dropped, as it always
        # was: the U+FFFD of ``read_text`` is no word character, so ``model Café {`` would not be read as a model.
        with open(file_path, encoding=text_encoding(file_path), errors="ignore") as handle:
            content = handle.read()
    except OSError as exc:
        return [f"Error reading schema: {str(exc)[:80]}"]
    content = _without_comments(content)

    for model_name, model_body in MODEL_BLOCK.findall(content):
        if not model_name[0].isupper():
            issues.append(f"Model '{model_name}' should be PascalCase")
        if not re.search(r"@(?:id|unique)\b", model_body):  # also @@id and @@unique: any of them identifies a record
            issues.append(f"Model '{model_name}' might be missing an @id field")
        if "createdAt" not in model_body and "created_at" not in model_body:
            issues.append(f"Model '{model_name}' missing createdAt field (recommended)")
        for fk, attributes in FK_FIELD.findall(model_body):
            # The index must be in THIS model: an @@index([userId]) of another model does not cover it.
            if not _covered_by_index(fk, attributes, model_body):
                issues.append(f"Consider adding @@index([{fk}]) for better query performance in {model_name}")

    for enum_name in ENUM_BLOCK.findall(content):
        if not enum_name[0].isupper():
            issues.append(f"Enum '{enum_name}' should be PascalCase")
    return issues


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Validate database schema files (Prisma, Drizzle)")
    parser.add_argument("project", nargs="?", default=".")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        print(json.dumps({"error": f"Directory not found: {project_path}"}))
        return EXIT_USAGE

    print(f"\n{'=' * 60}")
    print("[SCHEMA VALIDATOR] Database Schema Validation")
    print(f"{'=' * 60}")
    print(f"Project: {project_path}")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    path_filter = path_filter_from_args(project_path, args)
    print(path_filter.describe())
    print("-" * 60)

    schemas = find_schema_files(project_path, path_filter)
    found = len(schemas)
    schemas = schemas[:MAX_SCHEMAS]
    print(f"Found {found} schema files" + (f"; analyzing the first {MAX_SCHEMAS}" if found > MAX_SCHEMAS else ""))
    if not schemas:
        print("SKIPPED (no Prisma or Drizzle schema files found)")
        return EXIT_SKIPPED

    validated = [path for kind, path in schemas if kind == "prisma"]
    not_validated = [path.relative_to(project_path).as_posix() for kind, path in schemas if kind == "drizzle"]
    for rel in not_validated:
        print(f"Not validated: {rel} (drizzle, no Drizzle rules)")
    if not validated:
        print("SKIPPED (Drizzle schemas found, not validated)")
        return EXIT_SKIPPED

    if not any(declares_blocks(path) for path in validated):
        print("SKIPPED (no model found in the Prisma schema: it is empty or not valid; run the project's own prisma validate)")
        return EXIT_SKIPPED

    all_issues = []
    for file_path in validated:
        rel = file_path.relative_to(project_path).as_posix()
        print(f"\nValidating: {rel} (prisma)")
        issues = validate_prisma_schema(file_path)
        if issues:
            all_issues.append({"file": rel, "type": "prisma", "issues": issues})

    print("\n" + "=" * 60)
    print("SCHEMA ISSUES")
    print("=" * 60)
    if all_issues:
        for item in all_issues:
            print(f"\n{item['file']} ({item['type']}):")
            for issue in item["issues"][:5]:
                print(f"  - {issue}")
            if len(item["issues"]) > 5:
                print(f"  ... and {len(item['issues']) - 5} more issues")
    else:
        print("No schema issues found!")
    if not_validated:
        print(f"\nNot validated: {len(not_validated)} Drizzle schema file(s) (listed above)")

    total_issues = sum(len(item["issues"]) for item in all_issues)
    output = {
        "script": "schema_validator",
        "project": str(project_path),
        "schemas_found": found,
        "schemas_checked": len(validated),
        "files": [path.relative_to(project_path).as_posix() for path in validated],
        "not_validated": not_validated,
        "issues_found": total_issues,
        "passed": True,  # schema issues are advisory warnings
        "issues": all_issues,
    }
    print("\n" + json.dumps(output, indent=2))
    return EXIT_PASS


if __name__ == "__main__":
    raise SystemExit(main())
