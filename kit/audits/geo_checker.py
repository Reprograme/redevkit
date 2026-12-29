#!/usr/bin/env python3
"""
GEO Checker - Generative Engine Optimization Audit
Checks PUBLIC WEB CONTENT for AI citation readiness.

PURPOSE:
    - Analyze pages that will be INDEXED by AI engines (ChatGPT, Perplexity, etc.)
    - Check for structured data, author info, dates, FAQ sections
    - Help content rank in AI-generated answers

WHAT IT CHECKS:
    - HTML files (actual web pages). Not the template of a component (a fragment such as
      ``button.component.html``, or ``button.html`` next to ``button.ts``), nor the shell
      of an app that JavaScript fills (``<div id="root"></div>``, empty or with a logo or a
      "Loading..." in it): the output names it. A template of a server (``{% %}``, ``{{ }}``,
      ``th:``) counts as a PHP view does, and ``_card.html`` is a partial
    - JSX/TSX files (React page components)
    - NOT markdown files (those are developer docs, not public content)

    - PHP views (.php/.phtml) that render page content: markup after the PHP
      blocks are masked AND an <h1>. Layouts, partials, error and e-mail
      templates are not public pages.

Path rules (app/, pages/, skipped directories) are evaluated on the path
RELATIVE to the project, so the location of the project itself never matters.
The shared exclusion policy (``audit_common.PathFilter``) applies first. ``public/`` is read when it
holds the home page of a static site. Pages in a format that is not read (Vue, Svelte, Astro, MDX, the
routes of React Router) are counted in a SKIPPED note. With no public pages the audit is SKIPPED.

A page needs exactly one <h1>; an article (below ``blog/``, ``articles/``, ``posts/`` or ``news/``) also two
<h2>, an author and a date. These are 70% of the score, and the average of the pages must reach PASS_MARK.

Usage:
    python geo_checker.py <project_path> [--exclude PATTERN] [--no-gitignore]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import (  # noqa: E402
    PathFilter, add_exclusion_arguments, holds_jsx, is_server_template_suffix, is_test_file, path_filter_from_args,
    read_markup_source, read_text, views_not_read,
)
from accessibility_checker import MARKUP_SUFFIXES, OWNERSHIP_FILE, strip_comments  # noqa: E402
from seo_checker import _php_as_expressions, h1_shown_together  # noqa: E402

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
MAX_PAGES = 100
PASS_MARK = 60


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


# Directories that never represent public source content (on top of the shared defaults).
SKIP_DIRS = {
    "node_modules", ".next", "dist", "build", ".git", ".github",
    ".agents", ".claude", ".codex", ".redevkit", "__pycache__", ".vscode", ".idea", "coverage",
    "test", "tests", "__tests__", "spec", "components",
    "errors", "email", "emails", "layouts", "partials", "includes", "_layouts", "_includes",
}

PAGE_SUFFIXES = {".html", ".htm", ".jsx", ".tsx", ".js", ".php", ".phtml"}
TEXT_IMPORT_SUFFIXES = {".tsx", ".ts", ".jsx", ".js", ".mdx", ".md"}  # imports read as page content
ARTICLE_SEGMENTS = {"blog", "blogs", "article", "articles", "post", "posts", "news"}
# Below one of the above, these hold lists of articles, not an article: ``blog/category/[slug]``, ``blog/page/2``.
LISTING_SEGMENTS = {
    "page", "index", "category", "categories", "tag", "tags", "archive", "archives", "author", "authors", "search",
}
# The form that writes an article is none: ``blog/new``, ``posts/[id]/edit``.
FORM_SEGMENTS = {"new", "create", "edit", "update", "delete"}
_DJANGO_VIEW = re.compile(r"_(?:list|form|confirm_delete|archive(?:_\w+)?)$")  # the names of its generic views; ``post_detail`` is the article
_H1 = re.compile(r"<h1(?![\w-])", re.IGNORECASE)
MAX_DEPTH = 3  # how far imports are followed while no <h1> is found
_NAMED_IMPORT = re.compile(r"\bimport\s{1,20}((?:(?!\bimport\b)[^;\"'])*?)\bfrom\s*[\"']([^\"'\n]+)[\"']")
_REEXPORT = re.compile(r"\bexport\s+(\*|\{[^{}]*\})(?:\s+as\s+\w+)?\s*from\s*[\"']([^\"'\n]+)[\"']")
# A page that search engines are told to leave out, always: ``content={isProd ? "index" : "noindex"}``, a tag behind a
# condition and what ``generateMetadata`` returns may be the case of a preview or of a missing record.
_META_TAG = re.compile(r"<meta\b[^<>]{0,1000}>", re.IGNORECASE)
_ROBOTS_NAME = re.compile(r"\bname\s*=\s*\{?\s*[\"']robots[\"']", re.IGNORECASE)
_ROBOTS_NOINDEX = re.compile(r"\bcontent\s*=\s*\{?\s*([\"'])[^\"'{}<>]*\bnoindex\b[^\"'{}<>]*\1", re.IGNORECASE)
# Whether a tag is always there is not worked out from the code around it: anything that may be a condition, and the page is audited.
# In a page: PHP, ERB, Blade, Jinja, Liquid or Handlebars before the tag. In a component: a condition, a loop or a second case.
_CODE_AROUND_TAG = re.compile(
    r"<\?(?!xml\b)|<%|\{%|\{#|\{!!|\{\{|@(?!(?:media|import|charset|font-face|keyframes|supports|page|layer|container|property)\b)[a-z]+\s*\("
    r"|(?<![\w\"'.@])@(?:auth|guest|production|else|php|once|verbatim)\b",
    re.IGNORECASE)
_COMPONENT_CONDITION = re.compile(
    r"\b(?:if|for|while|switch|catch)\s*\(|\bcatch\s*\{|\bfallback\s*=|&&|\|\||\?\?|(?:[{(=]|\breturn\b)(?:[^<>{}\n;]|[<>](?=[\s\d=])){0,200}\?(?![.:?])|\n\s{0,200}\?\s|\.\s*map\s*\(|\{#"
    r"|\s(?:v-(?:if|else|for|show)|when)\b|<(?:Show|If|When|Match)\b")
_APOSTROPHE = re.compile(r"(?<=\w)'(?=\w)")  # Don't
_TEXT_IN_LINE = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")
# A condition written as an attribute: th:if, th:content, v-if, x-show, ng-if, *ngIf, :content.
_CONDITION_ATTRIBUTE = re.compile(r"\s(?:(?:data-)?th[:-]|v-|x-|ng-|\*ng|:|\[)[a-z][\w-]*\]?\s*=", re.IGNORECASE)
_STATIC_METADATA = re.compile(r"(?m)^\s{0,20}export\s+const\s+metadata\b[^=;{}]{0,100}=\s*\{")
_METADATA_NOINDEX = re.compile(r"\brobots\s*:\s*(?:\{[^{}]*\bindex\s*:\s*false\b|([\"'])[^\"'\n]*\bnoindex\b)")
# A page that only sends the visitor elsewhere.
_REDIRECT = re.compile(r"\b(?:permanentRedirect|redirect|notFound)\s*\(")
_RETURNS_MARKUP = re.compile(r"(?:\breturn\b|=>|[?:&|=])\s*\(?\s*<")
_IMPORT = re.compile(r"\b(?:from|import)\s*\(?\s*[\"']([^\"'\n]+)[\"']")  # also ``import("./hero")``
_MARKDOWN_COMMENT = re.compile(r"<!--.*?-->|\{/\*.*?\*/\}", re.DOTALL)
# Searched in lower-cased text. "authorization", "authorize", "authority" and "authoring" name no author;
# authors, authorName, authorId, authorImage and authorInfo do.
_AUTHOR = re.compile(r"author(?!i[sz](?:e|ing|ation|able)|it(?:y|ies|ati|ari)|ing\b)|byline|written-by|contributor")
# Also lower-cased. ``datetime`` is the attribute of <time>, not the end of ``data-datetime``.
_DATE = re.compile(r"datepublished|datemodified|(?<![\w-])datetime\s*=|pubdate|article:published")


def _lower_parts(file_path: Path, root: Optional[Path] = None) -> List[str]:
    """Lowercase path segments relative to the project root (when given)."""
    if root is not None:
        try:
            file_path = file_path.relative_to(root)
        except ValueError:
            pass
    return [part.lower() for part in file_path.parts]


def is_page_file(file_path: Path, root: Optional[Path] = None) -> bool:
    """Return True only for route entry points, not layouts or components."""
    if file_path.suffix.lower() not in PAGE_SUFFIXES:
        return False
    parts = _lower_parts(file_path, root)
    name = file_path.stem.lower()
    if file_path.suffix.lower() in {".html", ".htm"}:
        return name not in {"404", "500"} and not name.startswith("_") and not OWNERSHIP_FILE.fullmatch(file_path.name)

    if is_server_template_suffix(file_path):
        # A PHP view is a content page when it renders an <h1> (see find_web_pages);
        # partials (_nav.php), layouts and error pages are not.
        return not name.startswith("_") and not _NOT_A_VIEW.search(name)
    if name.endswith((".test", ".spec")) or name.startswith(("test_", "spec_")) or name in {"404", "500"}:
        return False

    # Next.js App Router: only page.tsx/page.jsx is a public route entry.
    if "app" in parts:
        return name == "page"

    # Next.js Pages Router: each source file is a route except framework/API files.
    if "pages" in parts:
        pages_index = parts.index("pages")
        route_parts = parts[pages_index + 1 :]
        if "api" in route_parts or name.startswith("_"):
            return False
        return True

    # Other routers commonly use explicit page/index route entries.
    return "routes" in parts and name in {"page", "index"}


def _is_static_site(public: Path, path_filter: PathFilter) -> bool:
    """True when a ``public/`` holds a home page, or ``!public/`` is among the patterns of the user.

    Else it holds the assets of an app (``offline.html``), also when its home is the shell of the app or a front
    controller without markup (Laravel).
    """
    relative = path_filter.relative(public) or ""
    if any(rule.negate and rule.matches(relative, True) for rule in path_filter._user_rules):
        return True
    homes = [public / name for name in ("index.html", "index.htm", "index.php") if (public / name).is_file()]
    return any(_php_content_page(home) if is_server_template_suffix(home) else _html_kind(home) == "page" for home in homes)


# The pages of a format that this audit does not read, by the folder and the name that make a file a page.
_UNREAD_FORMATS = {".astro": "Astro", ".vue": "Vue", ".svelte": "Svelte", ".mdx": "MDX", ".md": "Markdown"}


def _unread_format(file_path: Path, root: Path) -> str:
    """The format of a page that is found and not read, or ""."""
    parts, name, suffix = _lower_parts(file_path, root)[:-1], file_path.stem.lower(), file_path.suffix.lower()
    if suffix == ".svelte":
        return "Svelte" if name == "+page" else ""
    if suffix in (".md", ".mdx") and "app" in parts and name == "page":
        return _UNREAD_FORMATS[suffix]
    if suffix in _UNREAD_FORMATS:
        # Markdown is a page in ``src/pages/`` (Astro); in another folder it is documentation
        is_page = "pages" in parts and (suffix != ".md" or "src" in parts) or (suffix == ".vue" and "views" in parts)
        return _UNREAD_FORMATS[suffix] if is_page and not name.startswith("_") else ""
    if (suffix in (".tsx", ".jsx", ".js") and "routes" in parts and "api" not in parts and name not in ("layout", "_layout")
            and not name.startswith("__") and not is_test_file(file_path.relative_to(root)) and holds_jsx(file_path)):
        return "React Router or TanStack Router"
    return ""


def geo_filter(project_path: Path, args=None) -> PathFilter:
    if args is not None:
        return path_filter_from_args(project_path, args, extra_dirs=SKIP_DIRS)
    return PathFilter(project_path, extra_dirs=SKIP_DIRS)


def _php_content_page(file_path: Path) -> bool:
    try:
        content = read_markup_source(file_path)
    except OSError:
        return False
    return content is not None and _H1.search(content) is not None


_DOCUMENT = re.compile(r"<!doctype\s+html|<(?:html|body)(?![\w-])", re.IGNORECASE)
_BODY = re.compile(r"<body(?![\w-])[^<>]*>", re.IGNORECASE)
_NOT_CONTENT = re.compile(r"<(script|noscript|style|template)\b[^<>]*>.*?(?:</\1\s*>|\Z)|%sveltekit\.[\w.]+%", re.IGNORECASE | re.DOTALL)
# What a server fills (``<!--app-html-->`` of Vite SSR): the document is a template of its pages, not an empty page.
_FILLED_BY_SERVER = re.compile(r"%sveltekit\.|<!--\s*(?:app|ssr)-(?:html|body|outlet|root)\s*-->", re.IGNORECASE)
# Django, Jinja, Handlebars, EJS, Thymeleaf and the front matter of Jekyll; not in a script (see _NOT_CONTENT).
_TEMPLATE_CODE = re.compile(r"\{\{|\{%|<%|\b(?:th|layout):[a-z]+\s*=|\A\s*---[ \t]*\n")
_NOT_A_VIEW = re.compile(r"(?:^|[._-])(?:error|exception|404|500|layout)(?:[._-]|$)")
_EMPTY_ELEMENT = re.compile(r"<([a-z][\w-]*)\b[^<>]*>\s*</\1\s*>", re.IGNORECASE)
# The container that JavaScript fills, when the body holds nothing else. The Angular CLI adds the <script> of <app-root>.
_APP_ROOT = re.compile(
    r"\s*<(?:(?P<angular>app-root)\b[^<>]*|(?P<tag>div|main)\b[^<>]*?\bid\s*=\s*[\"']?(?:root|app|__next|__nuxt)(?![\w-])[^<>]*)>"
    r"(?P<inside>.*)</(?:app-root|div|main)\s*>\s*", re.IGNORECASE | re.DOTALL)
_PAGE_ELEMENT = re.compile(r"<(?:h[1-6]|a|article|section|form|table)(?![\w-])", re.IGNORECASE)
_LOADING_TEXT = re.compile(
    r"loading|please wait|starting|initiali[sz]ing|carregando|aguarde|iniciando|cargando|espere|chargement|patientez|wird geladen|l[äa]dt"
    r"|caricamento|(?:\.\.\.|…)\s*\Z", re.IGNORECASE)
MAX_LOADING_WORDS = 10


def _is_loading_screen(body: str, content: str) -> bool:
    """True when the body is one app root with only a logo or a short "Loading..." in it."""
    root = _APP_ROOT.fullmatch(body)
    if root is None or not (root.group("angular") or "<script" in content.lower()):
        return False
    inside = root.group("inside")
    words = re.sub(r"<title\b[^<]*</title\s*>|<[^<>]*>", " ", inside, flags=re.IGNORECASE).split()  # <title>: of the svg
    return not _PAGE_ELEMENT.search(inside) and (
        not words or (len(words) <= MAX_LOADING_WORDS and _LOADING_TEXT.search(" ".join(words)) is not None))


def _html_kind(file_path: Path) -> str:
    """``page``, ``shell`` (a document whose content JavaScript writes), ``server`` (one that a server fills) or
    ``template`` (of a component, or of a server: without an <h1> of its own, it is a base or a part of a page)."""
    try:
        source = read_text(file_path)
    except OSError:
        return "page"  # check_page reports it
    content = strip_comments(source, markup=True)
    if "<" not in content and content.strip():
        return "template"  # no markup: ``google-site-verification: google1.html``
    kind = _document_kind(file_path, content)
    if kind == "shell" and _FILLED_BY_SERVER.search(source):
        return "server"
    if kind == "page" and _TEMPLATE_CODE.search(_NOT_CONTENT.sub("", content)):
        name = file_path.stem.lower()
        return "template" if name == "base" or _NOT_A_VIEW.search(name) or not _H1.search(content) else "page"
    return kind


def _document_kind(file_path: Path, content: str) -> str:
    if not _DOCUMENT.search(content):
        is_template = file_path.stem.lower().endswith(".component") or file_path.with_suffix(".ts").is_file()
        return "template" if is_template else "page"
    body, body_end = _BODY.search(content), content.lower().rfind("</body")
    if body is None or body_end < body.end():
        return "page"
    rest, containers = _NOT_CONTENT.sub("", content[body.end():body_end]), 0
    for _ in range(10):  # an element that holds only empty elements (a spinner) is empty, too
        rest, count = _EMPTY_ELEMENT.subn("", rest)
        containers += count
        if not count:
            break
    if not rest.strip():
        return "shell" if containers or "<script" in content.lower() else "page"
    return "shell" if _is_loading_screen(rest, content) else "page"


def _in_a_text(source: str, position: int) -> bool:
    """True inside an open template or an open quote of the line: a sample of code, not a tag or a setting."""
    before = source[:position]
    line = _APOSTROPHE.sub("", before[before.rfind("\n") + 1:])
    return bool(before.count("`") % 2 or line.count('"') % 2 or line.count("'") % 2)


def _is_noindex(source: str, suffix: str = ".html") -> bool:
    page = suffix.lower() in {".html", ".htm", ".php", ".phtml"}
    tag = next((tag for tag in _META_TAG.finditer(source) if _ROBOTS_NAME.search(tag.group()) and _ROBOTS_NOINDEX.search(tag.group())), None)
    if tag is not None and page:
        before = source[:tag.end()].lower()
        return (_CODE_AROUND_TAG.search(before) is None and _CONDITION_ATTRIBUTE.search(before) is None
                and before.rfind("<script") <= before.rfind("</script"))
    if tag is not None and not _in_a_text(source, tag.start()):
        if _COMPONENT_CONDITION.search(_TEXT_IN_LINE.sub('""', _APOSTROPHE.sub("", source))) is None:
            return True
    metadata = None if page else _STATIC_METADATA.search(source)
    if metadata is None or _in_a_text(source, metadata.start()):
        return False
    # A setting of the object itself; one level deeper it is a case: ...(isPreview && { robots: { index: false } })
    setting = _METADATA_NOINDEX.search(source, metadata.end())
    if setting is None or _in_a_text(source, setting.start()):
        return False
    depth = 0
    for bracket in re.compile(r"[{}()\[\]]").finditer(_TEXT_IN_LINE.sub('""', source[metadata.end():setting.start()])):
        depth += 1 if bracket.group() in "{([" else -1
        if depth < 0:
            return False  # after the end of the object
    return depth == 0


def _is_left_out(file_path: Path, root: Path) -> bool:
    """True for a page marked ``noindex`` (itself or by a layout above it) and for one that only redirects."""
    try:
        source = strip_comments(read_text(file_path))
        if _is_noindex(source, file_path.suffix):
            return True
        if file_path.suffix.lower() in {".html", ".htm", ".php", ".phtml"}:
            return False
        if _REDIRECT.search(source) and not _RETURNS_MARKUP.search(source):
            return True
        if re.search(r"\brobots\b", source):
            return False  # the page has a setting of its own, which wins over the one of its layout
        for folder in file_path.parents:  # the nearest layout with a setting wins
            for layout in (folder / "layout.tsx", folder / "layout.jsx", folder / "layout.js"):
                if (folder == root or root in folder.parents) and layout.is_file():
                    source = strip_comments(read_text(layout))
                    if re.search(r"\brobots\b", source):
                        return _is_noindex(source, layout.suffix)
        return False
    except OSError:
        return False


def _scan(project_path: Path, path_filter: Optional[PathFilter] = None,
          paths: Optional[Sequence[Path]] = None) -> Dict[str, List[Path]]:
    """The files of the project that are or may be pages, by kind, each in a deterministic order (no cap).

    ``page``, the kinds of _html_kind, ``left out`` (_is_left_out), ``asset`` (in a public/ that is no site) and one kind
    for each format that is not read (_unread_format).
    """
    path_filter = path_filter if path_filter is not None else geo_filter(project_path)
    found: Dict[str, set] = {}
    sites: Dict[Path, bool] = {}  # each public/ -> _is_static_site
    for file_path in (paths if paths is not None else path_filter.walk(project_path)):
        if not is_page_file(file_path, project_path):
            unread = _unread_format(file_path, project_path)
            if unread:
                found.setdefault(unread, set()).add(file_path)
            continue
        folders = _lower_parts(file_path, project_path)[:-1]
        if "public" in folders and file_path.suffix.lower() in {".html", ".htm", ".php", ".phtml"}:
            public = file_path.parents[len(folders) - 1 - folders.index("public")]
            if public not in sites:
                sites[public] = _is_static_site(public, path_filter)
            if not sites[public] and not (file_path.parent == public and file_path.stem.lower() == "index"):
                found.setdefault("asset", set()).add(file_path)
                continue
        if is_server_template_suffix(file_path) and not _php_content_page(file_path):
            continue
        if file_path.suffix.lower() == ".js" and not holds_jsx(file_path):
            continue
        if _is_left_out(file_path, project_path):
            found.setdefault("left out", set()).add(file_path)
            continue
        kind = _html_kind(file_path) if file_path.suffix.lower() in {".html", ".htm"} else "page"
        found.setdefault(kind, set()).add(file_path)
    return {kind: sorted(files, key=lambda item: item.as_posix()) for kind, files in found.items()}


def find_all_web_pages(project_path: Path, path_filter: Optional[PathFilter] = None) -> list[Path]:
    """Every public-facing route source file, in a deterministic order (no cap)."""
    return _scan(project_path, path_filter).get("page", [])


def find_web_pages(project_path: Path, path_filter: Optional[PathFilter] = None) -> list[Path]:
    """The public pages to check (at most MAX_PAGES)."""
    return find_all_web_pages(project_path, path_filter)[:MAX_PAGES]


@lru_cache(maxsize=256)
def _path_aliases(folder: Path) -> Optional[Tuple[Tuple[str, str, bool, Path], ...]]:
    """(prefix, suffix, has a ``*``, target) of ``compilerOptions.paths`` and ``baseUrl``; None without a config.

    The ``*`` of a target stays in its path. ``extends`` is not followed.
    """
    config = next((folder / name for name in ("tsconfig.json", "jsconfig.json") if (folder / name).is_file()), None)
    if config is None:
        return None
    try:
        # tsconfig.json allows comments and trailing commas.
        data = json.loads(re.sub(r",(\s*[}\]])", r"\1", strip_comments(read_text(config))))
        options = data.get("compilerOptions") or {}
        base = folder / options.get("baseUrl", ".")
        aliases = [(*(pattern.split("*", 1) if "*" in pattern else (pattern, "")), "*" in pattern, base / target)
                   for pattern, targets in (options.get("paths") or {}).items() for target in targets]
        if "baseUrl" in options:
            aliases.append(("", "", True, base / "*"))
    except (OSError, ValueError, AttributeError, TypeError):
        return ()
    return tuple(aliases)


def _import_bases(specifier: str, importer: Path, root: Path) -> List[Path]:
    """Paths, without an extension, that a local import may name; [] for a package."""
    if specifier.startswith(("./", "../")):
        return [importer.parent / specifier]
    folders = [folder for folder in importer.parents if folder == root or root in folder.parents]
    aliases = next((found for found in map(_path_aliases, folders) if found is not None), ())
    bases = []
    for prefix, suffix, wildcard, target in aliases:
        if not wildcard:
            if specifier == prefix:
                bases.append(target)
        elif len(specifier) >= len(prefix) + len(suffix) and specifier.startswith(prefix) and specifier.endswith(suffix):
            bases.append(Path(str(target).replace("*", specifier[len(prefix):len(specifier) - len(suffix)])))
    if specifier.startswith(("@/", "~/")):  # the usual aliases, when no config declares them: the root, then src/
        for folder in reversed(folders):
            bases += [folder / specifier[2:], folder / "src" / specifier[2:]]
    return bases


def _resolve(specifier: str, importer: Path, root: Path) -> Optional[Path]:
    extensions = ("", ".tsx", ".ts", ".jsx", ".js", ".mdx", ".md")
    for base in _import_bases(specifier, importer, root):
        base = base.resolve()
        for candidate in (*(Path(f"{base}{extension}") for extension in extensions),
                          *(base / f"index{extension}" for extension in extensions[1:])):
            # ``import hero from "./hero.png"`` or a stylesheet: not page content
            if candidate.suffix.lower() in TEXT_IMPORT_SUFFIXES and candidate.is_file():
                return candidate
    return None


def _names(clause: str) -> set:
    return set(re.findall(r"[A-Za-z_$][\w$]*", clause)) - {"as", "type"}


def _behind_barrel(module: Path, names: set, root: Path, depth: int = 3,
                   visited: Optional[set] = None) -> List[Path]:
    """The modules that define ``names`` behind an ``index.ts`` that re-exports them; the module itself when it is none."""
    if module.suffix.lower() in {".md", ".mdx"} or not depth or not names:
        return [module]
    seen = set() if visited is None else visited
    if module in seen:
        return []
    next_seen = seen | {module}
    try:
        raw = read_text(module)
    except OSError:
        return []
    source = strip_comments(raw)
    found = []
    for clause, specifier in _REEXPORT.findall(source):
        if clause != "*" and not names & _names(clause):
            continue
        target = _resolve(specifier, module, root)
        if target is None:
            continue
        inner = _behind_barrel(target, names if clause == "*" else _names(clause) | {"default"}, root, depth - 1, next_seen)
        if clause == "*" and inner == [target]:
            try:
                ttext = read_text(target)
            except OSError:
                continue
            if not re.search(
                    r"\bexport\b[^\n=({]*\b(?:" + "|".join(map(re.escape, names)) + r")\b|\bexport\s*\{[^{}]*\b(?:" + "|".join(map(re.escape, names)) + r")\b", ttext):
                continue  # defines none of them
        found += inner
    return found or [module]


def _local_imports(content: str, importer: Path, root: Path, seen: set) -> List[Path]:
    """The local modules that ``content`` imports, read through barrels; ``seen`` grows with them."""
    names = {}
    for clause, specifier in _NAMED_IMPORT.findall(content):
        names.setdefault(specifier, set()).update(_names(clause))
    found = []
    for specifier in dict.fromkeys(_IMPORT.findall(content)):
        target = _resolve(specifier, importer, root)
        for module in _behind_barrel(target, names.get(specifier, set()), root) if target else ():
            if module not in seen:
                seen.add(module)
                found.append(module)
    return found


def _read_route_content(file_path: Path, root: Optional[Path] = None) -> Tuple[List[str], str]:
    """(code of each module, Markdown) of a route and its directly imported local content modules, without comments.

    Next.js route entries often delegate all visible markup to content.tsx or
    localized MDX files. Static analysis must follow those imports (relative, or through a
    path alias such as ``@/``) or it scores a thin wrapper instead of the page users and
    crawlers receive. The primitives of ``components/ui/`` (a ``typography.tsx`` with its own
    <h1>) count only when nothing else has an <h1>. When the route itself has exactly one, those of
    the other modules are renamed so that they do not count: an empty or error state is shown
    instead of the page, not with it.
    """
    if is_server_template_suffix(file_path):
        return [strip_comments(read_markup_source(file_path) or "", markup=True)], ""
    file_path = file_path.resolve()
    root = root.resolve() if root else file_path.parent
    content = strip_comments(read_text(file_path), markup=file_path.suffix.lower() in MARKUP_SUFFIXES)
    resolved_imports = _local_imports(content, file_path, root, {file_path})
    level, seen = resolved_imports, {file_path, *resolved_imports}
    for _ in range(MAX_DEPTH - 1):  # page -> <HomePage /> -> <Hero />: only while no heading was found
        if not level or _H1.search(content) or any(item.suffix.lower() in {".md", ".mdx"} or _H1.search(read_text(item)) for item in resolved_imports):
            break
        level = [found for item in level for found in _local_imports(strip_comments(read_text(item)), item, root, seen)]
        resolved_imports += level

    # A localized wrapper renders one locale at a time. Analyze the canonical
    # English source rather than concatenating four mutually exclusive H1s.
    canonical_locale = [item for item in resolved_imports if ".en." in item.name.lower()]
    code, primitives, markdown = [content], [], []
    for item in canonical_locale or resolved_imports:
        text = read_text(item)
        if item.suffix.lower() in {".md", ".mdx"}:
            markdown.append(_MARKDOWN_COMMENT.sub("", text))
        else:
            (primitives if "/components/ui/" in item.as_posix() else code).append(strip_comments(text))
    if not markdown and not any(_H1.search(text) for text in code):
        code += primitives
    if h1_shown_together(content) == 1:
        code[1:] = [_H1.sub("<module-h1", text) for text in code[1:]]
    return code, "\n".join(markdown)


def _without_quoted_code(source: str) -> str:
    source = re.sub(r"```.*?```", "", source, flags=re.S)
    # An escaped character, or any character but a backtick or a backslash: one way to match each
    # character, so an unclosed backtick is linear (``\.|[^`]`` matched "." both ways: exponential).
    # An escaped backtick opens nothing.
    return re.sub(r"(?<!\\)`(?:\\.|[^`\\])*`", "", source, flags=re.S)


# The body of an article that comes from Markdown, a CMS or a database: its subheadings are not in the source.
_BODY_FROM_ELSEWHERE = re.compile(
    r"dangerouslySetInnerHTML|<\w*(?:Mdx|MDX|Markdown|PortableText|RichText)\w*|<(?:Content|Component|PostBody|ArticleBody)\b")
_SERVER_OUTPUT = re.compile(r"<\?=|\b(?:echo|the_content)\b|\{!!|\{\{|<%[-=]|\bth:u?text\b")


def _body_is_elsewhere(file_path: Path, parts: Sequence[str], content: str) -> bool:
    if any("[" in part for part in parts) or _BODY_FROM_ELSEWHERE.search(content):
        return True  # ``blog/[slug]/page.tsx``: one source for every article
    return file_path.suffix.lower() in {".html", ".htm", ".php", ".phtml"} and _SERVER_OUTPUT.search(read_text(file_path)) is not None


def _is_article(parts: Sequence[str]) -> bool:
    """True for ``blog/[slug]/page.tsx`` and ``blog/my-post.html``, not for the listing (``blog/page.tsx``)."""
    folders = [index for index, part in enumerate(parts[:-1]) if part in ARTICLE_SEGMENTS]
    if not folders:
        return False
    below = [part for part in parts[folders[-1] + 1:-1] if not part.startswith("(")]  # (group): not in the URL
    stem = parts[-1].split(".")[0]  # ``index.blade.php``
    if _DJANGO_VIEW.search(stem):
        return False
    below += [] if stem in {"page", "index"} else [stem]
    return bool(below) and below[0] not in LISTING_SEGMENTS and below[-1] not in FORM_SEGMENTS


def check_page(file_path: Path, project_path: Path | None = None) -> dict:
    """Score a route source file without requiring article metadata on product docs."""
    display = file_path.relative_to(project_path).as_posix() if project_path else file_path.as_posix()
    try:
        modules, markdown = _read_route_content(file_path, project_path)
    except Exception as exc:
        return {"file": display, "passed": [], "issues": [f"Error: {exc}"], "score": 0}

    issues = []
    passed = []
    optional_points = 0
    content = "\n".join([*modules, markdown])
    lower_content = content.lower()
    parts = _lower_parts(file_path, project_path)
    is_article = _is_article(parts)

    prose = _without_quoted_code(markdown)  # a "# command" line of a <pre> in the code is not a heading
    h1_count = len(_H1.findall(prose)) + len(re.findall(r"^#[ \t]+\S", prose, re.M))
    h2_count = len(re.findall(r"<h2\b", prose, re.I)) + len(re.findall(r"^##[ \t]+\S", prose, re.M))
    # The branches of a PHP view are read in the source with its code; the modules are shown together.
    readable = [strip_comments(_php_as_expressions(read_text(file_path)), markup=True)] if is_server_template_suffix(file_path) else modules
    used = set(re.findall(r"<([A-Z]\w*)", "\n".join(modules)))  # two components of one module, both on the page
    h1_count += sum(h1_shown_together(_without_quoted_code(source), used) for source in readable)
    h2_count += sum(len(re.findall(r"<h2\b", _without_quoted_code(source), re.I)) for source in modules)
    required_total = 2 if is_article else 1
    required_passed = 0

    if h1_count == 1:
        passed.append("Single H1 heading (clear topic)")
        required_passed += 1
    elif h1_count == 0:
        issues.append("No H1 heading - page topic unclear")
    else:
        issues.append(f"Multiple H1 headings ({h1_count}) - confusing for AI")

    repeated_heading = h2_count >= 1 and ".map(" in content
    if is_article:  # a login, a contact or a privacy page may need no subheading
        if h2_count >= 2 or repeated_heading:
            detail = "dynamic repeated" if repeated_heading and h2_count < 2 else str(h2_count)
            passed.append(f"{detail} H2 subheadings (good structure)")
            required_passed += 1
        elif _body_is_elsewhere(file_path, parts, content):
            passed.append("The body is written elsewhere (Markdown, CMS): its subheadings are not judged")
            required_passed += 1
        else:
            issues.append("Add at least two H2 subheadings for scannable content")
    elif not required_passed and (h2_count >= 2 or repeated_heading):
        required_passed = 0.5  # subheadings are worth something where the H1 is wrong

    if "application/ld+json" in lower_content:
        passed.append("JSON-LD structured data found")
        optional_points += 10
    if re.search(r'"@type"\s*:\s*"(Organization|Person|Brand|Article|FAQPage)"', content, re.I):
        passed.append("Recognizable schema entity found")
        optional_points += 5

    has_author = _AUTHOR.search(lower_content) is not None
    has_date = _DATE.search(lower_content) is not None
    if is_article:
        required_total += 2
        if has_author:
            passed.append("Author attribution found")
            required_passed += 1
        else:
            issues.append("Article has no author attribution")
        if has_date:
            passed.append("Publication date found")
            required_passed += 1
        else:
            issues.append("Article has no publication date")
    else:
        optional_points += 3 if has_author else 0
        optional_points += 3 if has_date else 0

    optional_checks = (
        (r"<details|faq|frequently.?asked|\"FAQPage\"", "FAQ section detected", 5),
        (r"<(ul|ol)\b", "Structured list content found", 5),
        (r"<table\b", "Comparison table found", 5),
        (r"\d%|according to|data\s+(shows|reveals)|\dx\s+(faster|better|more)", "Data-backed claims found", 5),
        (r"is defined as|refers to|means that|in short,|simply put,|<dfn", "Direct-answer phrasing found", 5),
    )
    for pattern, label, points in optional_checks:
        if re.search(pattern, content, re.I):
            passed.append(label)
            optional_points += points

    base_score = (required_passed / required_total * 70) if required_total else 70
    score = min(100, round(base_score + min(optional_points, 30)))
    return {"file": display, "passed": passed, "issues": issues, "score": score}


def _not_read(found: Dict[str, List[Path]]) -> str:
    """The pages of a format that this audit does not read, counted."""
    formats = [*_UNREAD_FORMATS.values(), "React Router or TanStack Router"]
    return ", ".join(f"{len(found[name])} {name}" for name in formats if name in found)


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Audit public pages for AI citation readiness")
    parser.add_argument("project", nargs="?", default=".")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    target_path = Path(args.project).resolve()
    if not target_path.is_dir():
        print(json.dumps({"error": f"Directory not found: {target_path}"}))
        return EXIT_USAGE

    print("\n" + "=" * 60)
    print("  GEO CHECKER - AI Citation Readiness Audit")
    print("=" * 60)
    print(f"Project: {target_path}")
    path_filter = geo_filter(target_path, args)
    print(path_filter.describe())
    print("-" * 60)

    # Find web pages only
    all_paths = list(path_filter.walk(target_path))
    found = _scan(target_path, path_filter, paths=all_paths)
    all_pages, left_out, not_read = found.get("page", []), found.get("left out", []), _not_read(found)
    views = views_not_read(target_path, path_filter, paths=all_paths)
    pages = all_pages[:MAX_PAGES]
    shell_names, server_names = (
        ", ".join(path.relative_to(target_path).as_posix() for path in found.get(kind, [])) for kind in ("shell", "server"))
    if shell_names:
        print(f"Not scored: {shell_names} (the shell of an app: JavaScript writes its content. An AI crawler that runs"
              " none sees an empty page, unless the app prerenders or server-renders its public pages)")
    if server_names:
        print(f"Not scored: {server_names} (the template that the server of the framework fills; this audit does not read its pages)")

    no_heading = []
    for path in found.get("template", []):
        if path.stem.lower() != "base" and not _NOT_A_VIEW.search(path.stem.lower()):
            try:
                if _TEMPLATE_CODE.search(read_text(path)):
                    no_heading.append(path.relative_to(target_path).as_posix())
            except OSError:
                continue
    if no_heading:
        print(f"SKIPPED ({len(no_heading)} HTML template(s) without an <h1> of their own were not scored: {', '.join(no_heading[:5])})")

    if left_out:
        names = ", ".join(path.relative_to(target_path).as_posix() for path in left_out[:5])
        print(f"Not scored: {len(left_out)} page(s) marked noindex or that only redirect ({names}{', ...' if len(left_out) > 5 else ''})")

    if not pages:
        print("    Looking for: HTML, JSX, TSX files in pages/app directories, PHP views with an <h1>")
        print("    Skipping: tests, components, layouts, partials, error and e-mail templates, node_modules")
        reasons = [f"app shell only: {shell_names}"] if shell_names else []
        reasons += [f"page(s) found and not read by this audit: {not_read}"] if not_read else []
        reasons += [views] if views else []
        if "asset" in found:
            reasons.append(f"{len(found['asset'])} file(s) in a public/ without a home page: to read them, add !public/ to .redevkit/audit-ignore")
        if any(path.suffix.lower() in {".html", ".htm"} for path in found.get("template", [])):
            reasons.append(f"{len(found['template'])} HTML template(s) that are no page of their own")
        print(f"SKIPPED ({'; '.join(['no public web pages found', *reasons])})")
        return EXIT_SKIPPED
    
    if not_read:
        print(f"SKIPPED (page(s) found and not read by this audit: {not_read})")
    if views:
        print(f"SKIPPED ({views})")
    if len(all_pages) > len(pages):
        print(f"Found {len(all_pages)} public pages; analyzing the first {len(pages)}\n")
    else:
        print(f"Found {len(pages)} public pages to analyze\n")

    # Check each page
    results = []
    for page in pages:
        result = check_page(page, target_path)
        results.append(result)
    
    # Print results
    for result in results:
        status = "[OK]" if result['score'] >= PASS_MARK else "[!]"
        print(f"{status} {result['file']}: {result['score']}%")
        if result['issues'] and result['score'] < PASS_MARK:
            for issue in result['issues']:
                print(f"    - {issue}")
    
    # Average score
    # Rounded once, as each page score is: the printed score and the verdict always agree.
    avg_score = round(sum(r['score'] for r in results) / len(results)) if results else 0
    
    print("\n" + "=" * 60)
    print(f"AVERAGE GEO SCORE: {avg_score:.0f}%")
    print("=" * 60)
    
    if avg_score >= 80:
        print("[OK] Excellent - Content well-optimized for AI citations")
    elif avg_score >= PASS_MARK:
        print("[OK] Good - Some improvements recommended")
    elif avg_score >= 40:
        print("[!] Needs work - Add structured elements")
    else:
        print("[X] Poor - Content needs GEO optimization")
    
    # JSON output
    output = {
        "script": "geo_checker",
        "project": str(target_path),
        "pages_checked": len(results),
        "average_score": round(avg_score),
        "passed": avg_score >= PASS_MARK
    }
    print("\n" + json.dumps(output, indent=2))
    
    return EXIT_PASS if avg_score >= PASS_MARK else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
