#!/usr/bin/env python3
"""
API Validator - Checks API endpoints for best practices.
Validates OpenAPI specs, response formats, and common issues.

Usage:
    python api_validator.py <project_path>

Files are found with one directory walk under the shared exclusion policy
(``audit_common.PathFilter``), by path segment, never by substring, so
``app-builder/`` or ``capital.ts`` are not confused with ``build`` or ``api``.
Only files NAMED as OpenAPI/Swagger specs are validated as specs, and all of them
are; route code is sampled (the first ``MAX_FILES`` files, and the output says so).
A YAML spec is only checked for its sections: there is no YAML parser in the
standard library. With no API files the audit is SKIPPED.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import List, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import PathFilter, add_exclusion_arguments, path_filter_from_args, read_text  # noqa: E402

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
CODE_SUFFIXES = {".ts", ".js", ".py"}
UNREAD_SUFFIXES = {".php", ".rb", ".java", ".kt", ".cs", ".go", ".rs", ".ex"}
API_DIRS = {"routes", "controllers", "endpoints", "api"}
SPEC_NAMES = {"swagger.json", "swagger.yaml", "swagger.yml", "openapi.json", "openapi.yaml", "openapi.yml"}
# "api" as a whole word of the file name: api.ts, user-api.ts, api_client.py, apiClient.ts, userApi.service.ts
API_NAME = re.compile(r"(?:^|[._-])api(?=[A-Z._-]|$)|[a-z]Api(?=[A-Z._-]|$)|^Api(?=[A-Z])")
MAX_FILES = 15  # code files; every spec is validated


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def is_spec_file(path: Path) -> bool:
    name = path.name.lower()
    return name in SPEC_NAMES or name.endswith((".openapi.json", ".openapi.yaml", ".openapi.yml"))


def is_api_file(path: Path, root: Path) -> bool:
    name = path.name.lower()
    if is_spec_file(path):
        return True
    if path.suffix.lower() not in CODE_SUFFIXES or name.endswith(".d.ts"):
        return False
    rel_dirs = {part.lower() for part in path.relative_to(root).parts[:-1]}
    if rel_dirs & API_DIRS:
        return True
    return bool(API_NAME.search(path.stem))


def find_api_files(project_path: Path, path_filter: Optional[PathFilter] = None,
                   paths: Optional[Sequence[Path]] = None) -> List[Path]:
    """Find API-related files, never entering node_modules or build output."""
    path_filter = path_filter if path_filter is not None else PathFilter(project_path)
    return [path for path in (paths if paths is not None else path_filter.walk(project_path)) if is_api_file(path, project_path)]


def routes_not_read(project_path: Path, path_filter: PathFilter,
                    paths: Optional[Sequence[Path]] = None) -> str:
    """The files in the folders of an API in a language that this audit does not read (``routes/api.php``), counted."""
    files = [path.relative_to(project_path) for path in (paths if paths is not None else path_filter.walk(project_path))
             if path.suffix.lower() in UNREAD_SUFFIXES and API_DIRS & {part.lower() for part in path.relative_to(project_path).parts[:-1]}]
    counts = {suffix: sum(path.suffix.lower() == suffix for path in files) for suffix in sorted({path.suffix.lower() for path in files})}
    return f"API code that this audit does not read: {', '.join(f'{count} {suffix}' for suffix, count in counts.items())} " \
           f"({', '.join(path.as_posix() for path in files[:3])}{', ...' if len(files) > 3 else ''})" if files else ""


def is_openapi_31(version: object) -> bool:
    """OpenAPI 3.1 or newer: a document needs ``paths``, ``components`` or ``webhooks`` (any one of
    them), and ``responses`` is optional. In 3.0 and Swagger 2.0 ``paths`` and ``responses`` are required."""
    match = re.match(r"\s*(\d+)\.(\d+)", str(version))
    return bool(match) and (int(match.group(1)), int(match.group(2))) >= (3, 1)


def yaml_section(content: str, name: str) -> Optional[str]:
    """Text after a top-level ``name:`` key on its line, or None without the key (a comment is not one)."""
    match = re.search(rf"^[\"']?{name}[\"']?[ \t]*:[ \t]*[\"']?([^\"'\n#]*)", content, re.MULTILINE)
    return match.group(1).strip() if match else None


def check_openapi_spec(file_path: Path) -> dict:
    """Check OpenAPI/Swagger specification."""
    issues = []
    passed = []

    try:
        content = read_text(file_path)

        if file_path.suffix.lower() == '.json' or content.lstrip().startswith('{'):  # YAML may hold JSON
            spec = json.loads(content)
        else:
            # Basic YAML check: the standard library has no YAML parser
            version = yaml_section(content, 'openapi')
            if version is not None or yaml_section(content, 'swagger') is not None:
                passed.append("[OK] OpenAPI/Swagger version defined")
            else:
                issues.append("[X] No OpenAPI version found")

            if yaml_section(content, 'paths') is not None:
                passed.append("[OK] Paths section exists")
            elif is_openapi_31(version):
                if yaml_section(content, 'components') is None and yaml_section(content, 'webhooks') is None:
                    issues.append("[X] No paths, components or webhooks defined")
            else:
                issues.append("[X] No paths defined")

            if yaml_section(content, 'components') is not None or yaml_section(content, 'definitions') is not None:
                passed.append("[OK] Schema components defined")

            return {'file': str(file_path), 'passed': passed, 'issues': issues, 'type': 'openapi',
                    'notes': ["Not validated: YAML operations (only the presence of the sections is checked)"]}

        # JSON OpenAPI checks (the same required parts as the YAML check above, plus the operations)
        if not isinstance(spec, dict):
            issues.append("[X] Not an OpenAPI document (the top level is not an object)")
            return {'file': str(file_path), 'passed': passed, 'issues': issues, 'type': 'openapi'}
        if 'openapi' in spec or 'swagger' in spec:
            passed.append("[OK] OpenAPI version defined")
        else:
            issues.append("[X] No OpenAPI version found")
        openapi_31 = is_openapi_31(spec.get('openapi'))
        if openapi_31:
            if not any(section in spec for section in ('paths', 'components', 'webhooks')):
                issues.append("[X] No paths, components or webhooks defined")
        elif 'paths' not in spec:
            issues.append("[X] No paths defined")

        if 'info' in spec and not isinstance(spec['info'], dict):
            issues.append("[X] 'info' is not an object")
        elif 'info' in spec:
            if 'title' in spec['info']:
                passed.append("[OK] API title defined")
            if 'version' in spec['info']:
                passed.append("[OK] API version defined")
            if 'description' not in spec['info']:
                issues.append("[!] API description missing")

        if 'paths' in spec and not isinstance(spec['paths'], dict):
            issues.append("[X] 'paths' is not an object")
        elif 'paths' in spec:
            # An "x-" key of the paths object is a specification extension, not a path.
            paths = {path: item for path, item in spec['paths'].items() if not path.startswith('x-')}
            passed.append(f"[OK] {len(paths)} endpoints defined")

            # Check each path
            for path, methods in paths.items():
                if not isinstance(methods, dict):
                    issues.append(f"[X] {path}: not an object")
                    continue
                for method, details in methods.items():
                    if method in ['get', 'post', 'put', 'patch', 'delete']:
                        if not isinstance(details, dict):
                            issues.append(f"[X] {method.upper()} {path}: not an object")
                            continue
                        if 'responses' not in details and not openapi_31:
                            issues.append(f"[X] {method.upper()} {path}: No responses defined")
                        if 'summary' not in details and 'description' not in details:
                            issues.append(f"[!] {method.upper()} {path}: No description")

    except Exception as e:
        issues.append(f"[X] Parse error: {e}")
    
    return {'file': str(file_path), 'passed': passed, 'issues': issues, 'type': 'openapi'}

def check_api_code(file_path: Path) -> dict:
    """Check API code for common issues."""
    issues = []
    passed = []
    
    try:
        content = read_text(file_path)

        # Check for error handling
        error_patterns = [
            r'\btry\s*{', r'\btry\s*:', r'\.catch\(',  # not "country:" or "retry {"
            r'\bexcept\s+', r'\bcatch\s*\('
        ]
        has_error_handling = any(re.search(p, content) for p in error_patterns)
        # A warning, like the status-code and validation checks: route registrars (routes/index.ts),
        # framework-handled route handlers and API clients often have no try/catch of their own.
        if has_error_handling:
            passed.append("[OK] Error handling present")
        else:
            issues.append("[!] No error handling found")
        
        # Check for status codes
        status_patterns = [
            r'status\s*\(\s*\d{3}\s*\)', r'statusCode\s*[=:]\s*\d{3}',
            r'HttpStatus\.', r'status_code\s*=\s*\d{3}',
            r'\.status\(\d{3}\)', r'res\.status\('
        ]
        has_status = any(re.search(p, content) for p in status_patterns)
        if has_status:
            passed.append("[OK] HTTP status codes used")
        else:
            issues.append("[!] No explicit HTTP status codes")
        
        # Check for validation
        validation_patterns = [
            r'validate', r'schema', r'zod', r'\bjoi\b', r'\byup\b',  # not "join"
            r'pydantic', r'@Body\(', r'@Query\('
        ]
        has_validation = any(re.search(p, content, re.I) for p in validation_patterns)
        if has_validation:
            passed.append("[OK] Input validation present")
        else:
            issues.append("[!] No input validation detected")
        
        # Check for auth middleware
        auth_patterns = [
            r'auth(?!or(?!i[sz]))', r'jwt', r'bearer', r'token',  # authorize, requireAuth; not author
            r'middleware', r'guard', r'@Authenticated'
        ]
        has_auth = any(re.search(p, content, re.I) for p in auth_patterns)
        if has_auth:
            passed.append("[OK] Authentication/authorization detected")
        
        # Check for rate limiting
        rate_patterns = [r'rateLimit', r'throttle', r'rate.?limit']
        has_rate = any(re.search(p, content, re.I) for p in rate_patterns)
        if has_rate:
            passed.append("[OK] Rate limiting present")
        
        # Check for logging
        log_patterns = [r'console\.log', r'(?<!b)logger\.', r'(?<!b)logging\.', r'\blog\.']  # not blog., dialog.
        has_logging = any(re.search(p, content) for p in log_patterns)
        if has_logging:
            passed.append("[OK] Logging present")
        
    except Exception as e:
        issues.append(f"[X] Read error: {e}")
    
    return {'file': str(file_path), 'passed': passed, 'issues': issues, 'type': 'code'}


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Check API code and OpenAPI specs for best practices")
    parser.add_argument("project", nargs="?", default=".")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        print(json.dumps({"error": f"Directory not found: {project_path}"}))
        return EXIT_USAGE

    print("\n" + "=" * 60)
    print("  API VALIDATOR - Endpoint Best Practices Check")
    print("=" * 60)
    path_filter = path_filter_from_args(project_path, args)
    print(path_filter.describe() + "\n")

    all_paths = list(path_filter.walk(project_path))
    api_files = find_api_files(project_path, path_filter, paths=all_paths)
    not_read = routes_not_read(project_path, path_filter, paths=all_paths)
    if not api_files:
        print("   Looking for: routes/, controllers/, endpoints/, api/, *api*.ts|js|py, openapi/swagger specs")
        print(f"SKIPPED (no API files found{'; ' + not_read if not_read else ''})")
        return EXIT_SKIPPED
    if not_read:
        print(f"SKIPPED ({not_read})")

    # Every spec is validated (only a spec can fail the audit); the limit applies to the advisory code checks.
    specs = [path for path in api_files if is_spec_file(path)]
    code_files = [path for path in api_files if not is_spec_file(path)]
    selected = specs + code_files[:MAX_FILES]
    if len(selected) < len(api_files):
        print(f"Found {len(api_files)} API files; analyzing {len(specs)} OpenAPI/Swagger spec(s) and the first "
              f"{MAX_FILES} of {len(code_files)} code files")

    results = []
    for file_path in selected:
        if is_spec_file(file_path):  # not "openapi" as a substring: openapi-client.ts is code
            result = check_openapi_spec(file_path)
        else:
            result = check_api_code(file_path)
        result["file"] = file_path.relative_to(project_path).as_posix()
        results.append(result)

    total_issues = 0
    total_passed = 0
    for result in results:
        print(f"\n[FILE] {result['file']} [{result['type']}]")
        for note in result.get("notes", []):
            print(f"   {note}")
        for item in result["passed"]:
            print(f"   {item}")
            total_passed += 1
        for item in result["issues"]:
            print(f"   {item}")
            if item.startswith("[X]"):
                total_issues += 1

    print("\n" + "=" * 60)
    print(f"[RESULTS] {total_passed} passed, {total_issues} critical issues")
    print("=" * 60)
    if total_issues == 0:
        print("[OK] API validation passed")
        return EXIT_PASS
    print("[X] Fix critical issues before deployment")
    return EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
