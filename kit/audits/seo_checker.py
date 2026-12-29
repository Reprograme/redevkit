#!/usr/bin/env python3
"""
SEO Checker - Search Engine Optimization Audit.
Checks HTML/JSX/TSX pages for SEO best practices.

WHAT IT CHECKS:
    - <title> element and meta description on layout/document files
    - Open Graph tags
    - No more than one H1 shown at a time: those of alternative branches (one ``return``
      each, ``a ? b : c``, ``{a && b}{!a && c}``, ``if``/``else`` of a PHP, Blade or ``{% %}``
      template) count as one. A page without an H1 is not reported: a template or an app shell has none.
    - Image alt attributes (a missing alt fails; alt="" is valid for decorative
      images, except as the only content of a link)

Discovery uses one directory walk with the shared exclusion policy
(``audit_common.PathFilter``) plus the SEO-specific directories below (tests,
docs, examples, error and e-mail templates). Non-page files are recognised by
whole words of the file name, not substrings (``capital.tsx`` is not an "api"
file). Error pages (``error_404.php``, ``errors/``) are not indexable and are
skipped. ``.php``/``.phtml`` views are checked like ``.html`` once their PHP
blocks are masked; PHP files without markup are not pages. Head checks
(title, description, Open Graph) run only on files that contain a ``<head>``,
so partial views never trigger them, and not on a file whose framework writes the
head from somewhere else (Next.js Metadata API, ``_document`` and ``_app``, the ``<Head>``
of an Inertia page, whose defaults are in the root template or in a layout), nor on a
``<head>`` with an injection point (``<Meta />``, ``%sveltekit.head%``, ``wp_head()``;
see ``head_is_injected``): a SKIPPED note says that these heads were not judged. The page title counts only when a real ``<title>`` element
with content exists: a ``title=`` attribute or the ``<title>`` of an SVG is not a page
title. The description (not an empty one) and Open Graph count only in a ``<meta>``; one whose name comes
from an expression may be any of them. Every page is analyzed, and the ``findings`` of
the JSON summary name the problems of each file. With no page files the audit is SKIPPED.

Usage:
    python seo_checker.py <project_path> [--exclude PATTERN] [--no-gitignore]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Collection, Dict, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import (  # noqa: E402
    PathFilter, add_exclusion_arguments, holds_jsx, is_server_template_suffix, path_filter_from_args, read_markup_source, read_text, views_not_read,
)
# JSX-aware tag reading (``onLoad={() => ...}`` does not end the tag) and comment removal.
from accessibility_checker import (  # noqa: E402
    MARKUP_SUFFIXES, MAX_LISTED, OWNERSHIP_FILE, SERVER_ATTRIBUTES, SPREAD, _CONTENT_ATTRIBUTES, _EMPTY_VALUE, _balanced_tag_end,
    is_never_seen,
    _has_any, _has_text, _opening_tag_attributes, _opening_tag_end, _tag_spans, strip_comments, tag_attributes,
)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3

# SEO-specific directories, on top of the shared exclusion defaults.
SKIP_DIRS = {
    ".github", "test", "tests", "__tests__", "spec", "docs", "documentation", "examples",
    "errors", "email", "emails",
}

# Whole words of a file name that mark non-page modules (and non-indexable error pages).
SKIP_WORDS = {
    "config", "setup", "util", "utils", "helper", "helpers", "hook", "hooks", "context",
    "api", "lib", "constant", "constants", "type", "types",
    "interface", "interfaces", "mock", "mocks", "test", "spec",
    "error", "exception", "404", "500",
}
# The same in an ``.html`` file, where only a test or an error page is no page: ``api.html`` and ``setup.html`` are.
HTML_SKIP_WORDS = {"mock", "mocks", "test", "spec", "error", "exception", "404", "500"}
# Words that mark a module only in a component file (a state store, a service, a Storybook story);
# ``services.html`` or ``our-story.php`` are real pages.
COMPONENT_SKIP_WORDS = {"store", "service", "services", "story", "stories"}
OPEN_GRAPH, DESCRIPTION = re.compile(r"og:"), re.compile(r"description\Z")  # the name of a <meta>
PAGE_DIRS = {"pages", "app", "routes", "views", "screens"}
PAGE_WORDS = {
    "page", "index", "home", "about", "contact", "blog", "post", "article", "product",
    "landing", "layout", "document",
}
PAGE_SUFFIXES = {".html", ".htm", ".jsx", ".tsx", ".js", ".vue", ".svelte", ".astro", ".php", ".phtml"}

# <head> or the Next.js <Head> component; never <header>, <Header> or a custom element (<head-banner>).
HEAD_ELEMENT = re.compile(r"<head(?![\w-])", re.IGNORECASE)
H1_ELEMENT = re.compile(r"<h1(?![\w-])", re.IGNORECASE)
# The page head is written elsewhere, so a <head> in this file is not the place for the title, the description
# and Open Graph. Next.js: a layout or page that exports ``metadata`` or ``generateMetadata`` (the docs say not
# to add <title> and <meta> by hand there); ``pages/_document`` (``next/document``; <title> is an error in it)
# and ``pages/_app`` (``{...pageProps}``), whose <Head> every page shares. ``<NextSeo />`` writes to that <Head>.
# Inertia: the <Head> of a page (``<Head title="Users" />``) adds to the defaults of the layout and the root template.
HEAD_WRITTEN_ELSEWHERE = re.compile(
    r"\bexport\s+(?:const|let|var|function|async\s+function)\s+(?:metadata|generateMetadata)\b"
    r"|\bexport\s*\{[^{}]*\b(?:metadata|generateMetadata)\b[^{}]*\}"
    r"|[\"']next/document[\"']|\{\s*\.\.\.\s*pageProps\b|<(?:\w*Seo|SEO)\b"
    r"|\bfrom\s*[\"']@inertiajs/"
    r"|[\"']expo-router/html[\"']"  # Expo Router: ``+html.tsx``; each route sets its own with <Head> or generateMetadata
)

# --- A <head> with an injection point ---
# The framework replaces a marker inside the <head> with the tags of the page: SvelteKit ``%sveltekit.head%``, React
# Router and Remix ``<Meta />``, TanStack ``<HeadContent />``, Gatsby ``{props.headComponents}``, SolidStart
# ``{assets}``, Inertia ``@inertiaHead``, ``<x-inertia::head />`` and ``{{ inertia_head }}``, WordPress
# ``wp_head()``, Vite SSR ``<!--app-head-->``, a layout's ``{children}``, ``@yield('meta')``, ``{% block head %}``
# or ``include 'head.php'``. All of them are something that is not a literal tag and whose name speaks of the head
# (or of content from another file); one for styles or scripts only (``@stack('scripts')``) is not one of them.
_HEAD_NAME = r"(?:head(?!er)|helmet|seo\b|(?<!import\.)meta|title)"
_HEAD_EXPRESSION = re.compile(
    _HEAD_NAME + r"|\b(?:children|slot|yield|block|section|stack|include(?:_once|if|when|first)?|require(?:_once)?"
    r"|get_template_part|rendersection|content_for_header)\b|^\{\s*(?:props\.)?assets\s*\}$", re.IGNORECASE)
_COMPONENT = re.compile(r"(?!MetaPixel)[A-Z]|x-")
_INJECTING_TAGS = {"slot", "jdoc:include"}  # a layout's slot, Joomla
_STYLES_OR_SCRIPTS = re.compile(r"styles?\b|(?<!de)scripts?\b|\b(?:css|js)\b", re.IGNORECASE)
# ``if ($title):`` and ``$title = ...`` print nothing.
_CONTROL_FLOW = re.compile(r"(?:\{%?-?\s*)?(?:(?:if|else\w*|end\w*|for\w*|while|switch|case|isset|empty|unless|set)\b|\$\w+\s*=[^>])")
_HEAD_PLACEHOLDER = re.compile(r"<!--\s*(?:[\w.:-]*[-_:.])head(?:[-_:.][\w.:-]*)?\s*-->", re.IGNORECASE)
_HEAD_TOKEN = re.compile(r"<(/?)([A-Za-z][\w.:-]*)|\{|@(\w+(?:\s*\([^()\n]*\))?)|%[\w.\[\]]+%")
_RAW_TEXT = {"title", "style", "script", "noscript"}
_BLADE_COMMENT = re.compile(r"\{\{--.*?--\}\}", re.DOTALL)
_PHP_BLOCK = re.compile(r"<\?(?:php\b|=)?(.*?)(?:\?>|\Z)", re.DOTALL | re.IGNORECASE)


_PHP_COMMENT_OR_MARK = re.compile(r"/\*.*?\*/|(?:(?<!:)//|#)[^\n]*|[{}<>\"'`]", re.DOTALL)


def _php_as_expressions(source: str) -> str:
    """PHP source with each block written as ``{ code }``, so that a call in the <head> is seen as in JSX."""
    return _PHP_BLOCK.sub(lambda block: "{" + _PHP_COMMENT_OR_MARK.sub(" ", block.group(1)) + "}",
                          _BLADE_COMMENT.sub("", source))


def head_is_injected(source: str, markup: bool = False) -> bool:
    """True when a <head> (or <Head>) of the source has an injection point among its children."""
    source = strip_comments(_HEAD_PLACEHOLDER.sub("{head}", source), markup=markup)
    position = 0
    for head in HEAD_ELEMENT.finditer(source):
        if head.start() < position:
            continue  # inside the one that was just read
        position = _opening_tag_end(source, head.end())
        if source[position - 2:position] == "/>":
            continue
        while True:
            token = _HEAD_TOKEN.search(source, position)
            if token is None:
                return False
            text, position = token.group(), token.end()
            closing, tag, directive = token.groups()
            if tag and closing:
                if tag.lower() == "head":
                    break
            elif tag:
                if tag in _INJECTING_TAGS or (_COMPONENT.match(tag) and re.search(_HEAD_NAME, tag, re.IGNORECASE)):
                    return True
                position = _opening_tag_end(source, position)
                if tag.lower() in _RAW_TEXT and source[position - 2:position] != "/>":
                    closer = re.compile(rf"</{tag}\s*>", re.IGNORECASE).search(source, position)
                    position = closer.end() if closer else len(source)
            else:
                if text == "{":
                    end = _balanced_tag_end(source, token.start(), "}")
                    if end == -1:
                        return True  # what the head holds cannot be read
                    text = source[token.start():end]
                    if "<" in text:
                        continue  # markup in an expression: read tag by tag
                    position = end
                text = directive or text
                if (_HEAD_EXPRESSION.search(text) and not _STYLES_OR_SCRIPTS.search(text)
                        and not _CONTROL_FLOW.match(text)):
                    return True
    return False


# --- Headings that are never shown together ---
# Read from left to right with a stack of frames: the function a ``return`` belongs to, a ``condition ? a : b`` with
# markup, a ``{condition && b}`` and an ``if`` of a server template. The value of a frame is that of its fullest branch.
_SERVER_BLOCKS = frozenset({"if", "ifchanged", "unless", "isset", "auth", "guest", "for", "foreach", "forelse", "while", "switch"})
_SERVER_WORD = r"(?:" + "|".join(sorted(_SERVER_BLOCKS)) + r"|else ?if|else|elif|case|default|end\w+)"
_BRANCH_TOKEN = re.compile(
    r"(?P<h1><h1(?![\w-]))"
    # ``{ if (...): }`` (PHP, see _php_as_expressions), ``{% if ... %}`` and ``@if`` (Blade, Angular)
    r"|(?P<server>\{%?-?\s*" + _SERVER_WORD + r"\b[^{}<>]*\}|(?<![\w@])@" + _SERVER_WORD + r"\b)"
    r"|(?P<blank>\{\s*\})"
    r"|(?P<bracket>[{}()])"
    r"|(?P<return>\breturn\b)(?=\s*(?:[(<;]|[^;<>{}\n]{1,200}\?))"
    r"|(?P<then>\?)(?=\s*(?:\(\s*)?<)"
    r"|(?P<colon>:)"
    r"|(?P<end>;)"
    r"|&#?\w+;|(?<![\w\\>])(?P<string>\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')",
    re.IGNORECASE)
_NOT_A_FUNCTION = frozenset({"if", "for", "while", "switch", "catch", "with", "foreach", "elseif"})
_BEFORE_STATEMENT = re.compile(r"(?:[{};:)\n]|\belse)\s*\Z")  # not the "return" of a sentence
# ``{a && ...}`` and ``{!a && ...}``, whatever other conditions follow: at most one of the two is shown.
_GUARD = re.compile(r"\{\s*((?:!\s*)*)([\w$]+(?:\??\.[\w$]+)*)\s*&&")
_BEFORE_FUNCTION_BODY = re.compile(r"=>\s*\Z|\)\s*(?::\s*[\w.<>\[\]|&, ]{1,200})?\Z")


class _Frame:
    def __init__(self, kind: str, depth: int):
        self.kind, self.depth = kind, depth
        self.always = self.branch = self.fullest = 0  # H1s outside the branches, of this branch, of the fullest one
        self.branches = kind not in ("function", "guard")  # a function has one from its first ``return`` on
        self.guard = ("", 0)  # of a ``guard``: its condition, and 1 when it is negated
        self.guards: Dict[str, List[int]] = {}  # condition -> H1s of this branch when it is true, when it is not

    def add(self, count: int) -> None:
        if self.branches:
            self.branch += count
            self.fullest = max(self.fullest, self.branch)
        else:
            self.always += count

    def add_guard(self, guard: "_Frame") -> None:
        name, negated = guard.guard
        counts = self.guards.setdefault(name, [0, 0])
        before = max(counts)
        counts[negated] += guard.always + guard.fullest
        self.add(max(counts) - before)

    def next_branch(self) -> None:
        self.branches, self.branch, self.guards = True, 0, {}


_LOCAL_COMPONENT = re.compile(
    r"\bfunction\s+([A-Z]\w*)\s*(?:<[^<>()]*>\s*)?\(|\bconst\s+([A-Z]\w*)\s*(?::[^=\n]+)?=\s*(?:(?:React\.)?(?:memo|forwardRef)\(\s*)?\(")


def _components(source: str) -> List[Tuple[str, int, int]]:
    """(name, start, end) of each component that the source defines and whose body can be read, the last one first."""
    found, unread = [], 0
    for match in list(_LOCAL_COMPONENT.finditer(source))[::-1]:
        end = _component_end(source, _close(source, match.end()))
        if end != -1:
            found.append((match.group(1) or match.group(2), match.start(), end))
            continue
        unread += 1
        if unread == 20:
            break  # a broken file: each one is read to its end
    return found


def _inline_components(source: str) -> str:
    """The source with the H1 of each component of the file moved to where the file uses it (``return <Empty />``)."""
    done, moved = set(), True
    while moved:  # what is moved changes the positions of the others
        moved = False
        for name, start, end in _components(source):
            if name in done:
                continue
            done.add(name)
            inside, uses = source[start:end], re.compile(rf"<{name}(?![\w.-])|(?<==)\{{\s*{name}\s*\}}")  # also header={Header}
            count = _count_h1(inside) if H1_ELEMENT.search(inside) and uses.search(source) else 0
            if count:
                source = source[:start] + H1_ELEMENT.sub("<xx", inside) + source[end:]
                source = uses.sub(lambda use, tags="<h1 " * count: tags + ("/>" if use.group(0)[0] == "{" else "/"), source)
                moved = True
                break
    return source


def _close(source: str, start: int) -> int:
    depth = 1
    for token in re.compile(r"[()]").finditer(source, start):
        depth += 1 if token.group() == "(" else -1
        if not depth:
            return token.end()
    return len(source)


_SVELTE_BLOCK = re.compile(r"(?<!\{)\{(?:#(?P<open>if|await|each)|(?P<next>:(?:else|then|catch))|/(?P<close>if|await|each))\b(?:[^{}]|\{[^{}]*\})*\}")
_VOID_ELEMENTS = {"area", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_WHITE_SPACE = re.compile(r"\s*")
_VUE_BRANCH = re.compile(r"<([A-Za-z][\w.-]*)(?=[\s/>])(?:[^<>\"']|\"[^\"]*\"|'[^']*')*?\sv-(if|else-if|else)(?=[\s=/>])")


def _element_end(source: str, start: int, name: str) -> int:
    """Index after the element whose opening tag starts at ``start``."""
    end, depth = _opening_tag_end(source, start + 1 + len(name)), 1
    if source[end - 2:end] == "/>" or name.lower() in _VOID_ELEMENTS:
        return end
    for tag in re.compile(rf"<(/?){re.escape(name)}(?![\w.-])").finditer(source, end):
        close = _opening_tag_end(source, tag.end())
        depth += -1 if tag.group(1) else 0 if source[close - 2:close] == "/>" else 1
        if not depth:
            return close
    return end


def _component_branches(source: str) -> str:
    """The branches of Svelte (``{#if}{:else}{/if}``) and Vue (``v-if``, ``v-else``) written as those of ``{% if %}``."""
    def svelte(block: "re.Match[str]") -> str:
        if block.group("next"):
            return "{% else %}"
        word = "for" if "each" in (block.group("open"), block.group("close")) else "if"
        return f"{{% {word} x %}}" if block.group("open") else f"{{% end{word} %}}"

    source = _SVELTE_BLOCK.sub(svelte, source)
    if "v-else" not in source:
        return source
    marks, chained = [], set()  # chained: where the next branch of a chain starts
    for match in _VUE_BRANCH.finditer(source):
        start, end = match.start(), _element_end(source, match.start(), match.group(1))
        following = _VUE_BRANCH.match(source, _WHITE_SPACE.match(source, end).end())
        goes_on = following is not None and following.group(2) != "if"
        if start in chained or goes_on:
            marks.append((start, 1, "{% else %}" if start in chained else "{% if x %}"))
            if goes_on:
                chained.add(following.start())
            else:
                marks.append((end, 0, "{% endif %}"))
    pieces, copied = [], 0
    for position, _, text in sorted(marks):
        pieces += (source[copied:position], text)
        copied = position
    return "".join(pieces) + source[copied:]


# From the arguments of a component to its body: ``: JSX.Element | null {``, `` => (`` or `` => <h1>``.
_COMPONENT_BODY = re.compile(r"\s*(?::\s*[\w.<>\[\]|, ]{1,200}?)?\s*(?:=>\s*(?=[{(<])|(?=\{))")


def _component_end(source: str, arguments_end: int) -> int:
    """Index after the body of the component whose arguments end at ``arguments_end``, -1 when it cannot be read."""
    body = _COMPONENT_BODY.match(source, arguments_end)
    if body is None:
        return -1
    start = body.end()
    if source[start] == "{":
        return _balanced_tag_end(source, start, "}")
    if source[start] == "(":
        return _close(source, start + 1)
    tag = re.compile(r"<([A-Za-z][\w.-]*)").match(source, start)
    return _element_end(source, start, tag.group(1)) if tag else source.find("</>", start)


def h1_shown_together(source: str, used: Collection[str] = ()) -> int:
    """As _count_h1, with the components that the file defines and uses.

    One that it only exports is not shown with the others, unless its name is in ``used`` (by the page that imports it).
    """
    if not H1_ELEMENT.search(source):
        return 0
    source, alone = _inline_components(_component_branches(source)), 0
    for name, start, end in _components(source):
        inside = source[start:end]
        if name not in used and H1_ELEMENT.search(inside):
            alone = max(alone, _count_h1(inside))
            source = source[:start] + H1_ELEMENT.sub("<xx", inside) + source[end:]
    return max(alone, _count_h1(source))


def _count_h1(source: str) -> int:
    """How many H1s of the source one page shows at most. Where the branches cannot be read, all of them count."""
    frames, depth = [_Frame("function", 0)], 0
    callers: List[str] = []  # the word before each open parenthesis
    caller = ""  # that of the parenthesis closed last

    def close_down_to(size: int) -> None:
        while len(frames) > max(size, 1):
            done = frames.pop()
            if done.kind == "guard":
                frames[-1].add_guard(done)
            else:
                frames[-1].add(done.always + done.fullest)

    def innermost(*kinds: str) -> int:
        """Index of the innermost open frame of one of the kinds, or 0."""
        return next((i for i in range(len(frames) - 1, 0, -1) if frames[i].kind in kinds), 0)

    for token in _BRANCH_TOKEN.finditer(source):
        kind, text = token.lastgroup, token.group()
        if kind == "h1":
            frames[-1].add(1)
        elif kind == "string":
            for _ in H1_ELEMENT.finditer(text):
                frames[-1].add(1)
        elif kind == "server":
            word = re.sub(r"\W*(\w+).*", r"\1", text, flags=re.DOTALL).lower()
            if word in _SERVER_BLOCKS:
                frames.append(_Frame(word, depth))
            elif word.startswith("end"):
                close_down_to(innermost(word[3:]) or len(frames))
            elif frames[-1].kind not in ("function", "ternary", "guard"):
                frames[-1].next_branch()
        elif kind == "blank":  # the ``}`` of a PHP block
            if frames[-1].kind not in ("function", "ternary", "guard"):
                close_down_to(len(frames) - 1)
        elif kind == "bracket":
            if text == "(":
                before = re.search(r"([\w$]+)\s*\Z", source[max(0, token.start() - 60):token.start()])
                callers.append(before.group(1).lower() if before else "")
                depth += 1
            elif text == "{":
                before = _BEFORE_FUNCTION_BODY.search(source, max(0, token.start() - 220), token.start())
                depth += 1
                if before and (before.group()[0] == "=" or caller not in _NOT_A_FUNCTION):
                    frames.append(_Frame("function", depth))
                else:
                    guard = _GUARD.match(source, token.start())
                    if guard:
                        frames.append(_Frame("guard", depth))
                        frames[-1].guard = (guard.group(2), guard.group(1).count("!") % 2)
            else:
                if text == ")":
                    caller = callers.pop() if callers else ""
                depth = max(0, depth - 1)
                while len(frames) > 1 and frames[-1].depth > depth:
                    close_down_to(len(frames) - 1)
        elif kind == "return":
            function = innermost("function")
            if function and _BEFORE_STATEMENT.search(source, max(0, token.start() - 200), token.start()):
                close_down_to(function + 1)
                frames[-1].next_branch()
        elif kind == "then":
            frames.append(_Frame("ternary", depth))
        elif kind == "colon":
            if frames[-1].kind == "ternary" and frames[-1].depth == depth and re.search(
                    r"[>)]\s*\Z", source[max(0, token.start() - 200):token.start()]):
                frames[-1].next_branch()
        elif kind == "end":
            while frames[-1].kind == "ternary" and frames[-1].depth == depth:
                close_down_to(len(frames) - 1)
    close_down_to(1)
    return frames[0].always + frames[0].fullest


# <a ...><img alt=""></a> with nothing else inside the link (group 1 = the link's attributes).
LINKED_EMPTY_ALT_IMAGE = re.compile(
    r"<a(?![\w-])([^<>]*)>\s*<img(?![\w-])[^<>]*(?<![\w-])alt\s*=\s*(?:\"\"|''|\{\s*(?:\"\"|'')\s*\})[^<>]*>\s*</a\s*>",
    re.IGNORECASE,
)


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def name_words(name: str) -> List[str]:
    """Split a file name into lowercase words: 'userProfile.test' -> user, profile, test."""
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return [word.lower() for word in re.split(r"[^A-Za-z0-9]+", spaced) if word]


def is_page_file(file_path: Path, root: Optional[Path] = None) -> bool:
    """Check if this file is likely a public-facing page."""
    words = name_words(file_path.name)
    if words and re.fullmatch(r"4[0-5]\d|50\d|511", words[0]):  # 422.html, 406-unsupported-browser.html: what the server answers with
        return False
    if any(word in (HTML_SKIP_WORDS if file_path.suffix.lower() in {".html", ".htm"} else SKIP_WORDS) for word in words):
        return False
    if file_path.suffix.lower() in {".jsx", ".tsx"} and any(word in COMPONENT_SKIP_WORDS for word in words):
        return False
    if file_path.suffix.lower() in {".html", ".htm", ".php", ".phtml"}:
        return True  # markup documents (PHP: only views with markup, see find_pages)
    try:
        rel_dirs = file_path.relative_to(root).parts[:-1] if root else file_path.parts[:-1]
    except ValueError:
        rel_dirs = file_path.parts[:-1]
    if any(part.lower() in PAGE_DIRS for part in rel_dirs):
        return True
    return any(word in PAGE_WORDS for word in name_words(file_path.stem))


def seo_filter(project_path: Path, args=None) -> PathFilter:
    if args is not None:
        return path_filter_from_args(project_path, args, extra_dirs=SKIP_DIRS)
    return PathFilter(project_path, extra_dirs=SKIP_DIRS)


def find_pages(project_path: Path, path_filter: Optional[PathFilter] = None,
               paths: Optional[Sequence[Path]] = None) -> List[Path]:
    """Every page file."""
    path_filter = path_filter if path_filter is not None else seo_filter(project_path)
    files: List[Path] = []
    for path in (paths if paths is not None else path_filter.walk(project_path)):
        if path.suffix.lower() not in PAGE_SUFFIXES or not is_page_file(path, project_path) or OWNERSHIP_FILE.fullmatch(path.name):
            continue
        if path.suffix.lower() == ".js" and not holds_jsx(path):
            continue
        if is_server_template_suffix(path):
            try:
                if read_markup_source(path) is None:
                    continue  # controller, model, config: no markup
            except OSError:
                continue
        files.append(path)
    return files


def _has_title(content: str) -> bool:
    """True when a <title> with content, or whose content a script writes, stands outside of an <svg>."""
    svg_end = 0
    for start, name_end, end in _tag_spans(content, "title|Title|TITLE|svg"):
        if start < svg_end:
            continue
        self_closed = content[end - 2:end] == "/>"
        if content[start + 1:name_end] == "svg":
            closer = -1 if self_closed else content.find("</svg", end)
            svg_end = end if closer == -1 else closer
        elif (not self_closed and not content[end:].lstrip().startswith("</")) or _has_any(
                tag_attributes(content[name_end:end].lower()), *_CONTENT_ATTRIBUTES, "children", SPREAD, SERVER_ATTRIBUTES):
            return True
    return False


_IMAGE_RESPONSE = re.compile(r"\bfrom\s*[\"'](?:next/og|@vercel/og|satori)[\"']")


def draws_an_image(content: str) -> bool:
    """True for ``opengraph-image.tsx``: its JSX becomes a picture (``ImageResponse``), not a page."""
    return _IMAGE_RESPONSE.search(content) is not None


# --- Next.js App Router: the metadata of a site may be in the root layout or in the pages below it ---
_ROOT_LAYOUT = re.compile(r"layout\.(?:tsx|jsx|js)\Z")
_HEAD_ISSUES = {"Missing <title> tag", "Missing meta description", "Missing Open Graph tags"}
_WRITES_TITLE = re.compile(r"\bexport\s+(?:const|let|var|function|async\s+function)\s+(?:metadata|generateMetadata)\b"
                           r"|\bexport\s*\{[^{}]*\b(?:metadata|generateMetadata)\b[^{}]*\}|<title\b|<(?:\w*Seo|SEO)\b"
                           r"|\bexport\s*\*\s*from\b")  # what that file exports is not known here


_METADATA_WRITER = re.compile(r"\bexport\s+(?:const|let|var|function|async\s+function)\s+(?:metadata|generateMetadata)\b"
                              r"|\bexport\s*\{[^{}]*\b(?:metadata|generateMetadata)\b|\bexport\s*\*\s*from\b")
_METADATA_LITERAL = re.compile(r"\bexport\s+const\s+metadata\b[^=;{}]{0,100}=\s*(?=\{)")


def metadata_gaps(project_path: Path, layout: Path, path_filter: PathFilter) -> Optional[List[str]]:
    """What no ``metadata`` of the App Router site of ``layout`` sets, or only sets to an empty text.

    None when it cannot be told: ``generateMetadata``, a spread or an object that another file exports.
    """
    objects, image = [], False
    for path in path_filter.walk(project_path):
        if layout.parent not in path.parents:
            continue
        image = image or path.name.startswith("opengraph-image.")
        if path.stem not in {"layout", "page"} or path.suffix.lower() not in {".tsx", ".jsx", ".ts", ".js", ".mdx"}:
            continue
        try:
            source = strip_comments(read_text(path))
        except OSError:
            continue
        for writer in _METADATA_WRITER.finditer(source):
            literal = _METADATA_LITERAL.match(source, writer.start())
            end = _balanced_tag_end(source, literal.end(), "}") if literal else -1
            if literal is None or end == -1 or "..." in source[literal.end():end]:
                return None
            text, inner = source[literal.end() + 1:end - 1], 1
            while inner:  # only the keys of the object itself: ``openGraph: { description }`` is not the description
                text, inner = re.subn(r"\{[^{}]*\}", "0", text)
            objects.append(text)

    def is_set(name: str) -> bool:
        return any(re.search(rf"\b{name}\s*(?:[,}}]|\Z|:(?!\s*([\"'`])\s*\1))", text) for text in objects)

    return [name for name in ("title", "description", "openGraph") if not (is_set(name) or (name == "openGraph" and image))]


def unread_heads(project_path: Path, results: List[dict], elsewhere: List[str], path_filter: PathFilter) -> List[str]:
    """What this audit did not check in the heads that a framework writes, one note for each case."""
    notes, elsewhere = [], list(elsewhere)
    for result in results:
        path = project_path / result["file"]
        if not _ROOT_LAYOUT.fullmatch(path.name) or "app" not in Path(result["file"]).parts:
            continue
        try:
            layout_text = strip_comments(read_text(path))
        except OSError:
            continue
        if not re.search(r"<html(?![\w-])", layout_text):
            continue
        if result["file"] in elsewhere:
            elsewhere.remove(result["file"])
        if any(issue.startswith("No page metadata") for issue in result["issues"]):
            continue
        gaps = metadata_gaps(project_path, path, path_filter)
        if gaps != []:
            notes.append(f"description and Open Graph not judged: the Next.js Metadata API writes them below {result['file']}"
                         + (f"; no metadata there sets {', '.join(gaps)}" if gaps else ""))
    if elsewhere:
        notes.append(f"title, description and Open Graph not checked where a framework or a template writes the head: {', '.join(elsewhere[:3])}"
                     + (f" and {len(elsewhere) - 3} more file(s)" if len(elsewhere) > 3 else ""))
    return notes


def judge_root_layouts(project_path: Path, results: List[dict], path_filter: PathFilter,
                       paths: Optional[Sequence[Path]] = None) -> None:
    """Judge the head of each App Router root layout (one with ``<html>``) with the files of its folder."""
    sources = None
    for result in results:
        path = project_path / result["file"]
        if not _ROOT_LAYOUT.fullmatch(path.name) or "app" not in Path(result["file"]).parts:
            continue
        try:
            source = strip_comments(read_text(path))
        except OSError:
            continue
        if not re.search(r"<html(?![\w-])", source) or _WRITES_TITLE.search(source):
            continue
        if sources is None:
            sources = {}
            for item in (paths if paths is not None else path_filter.walk(project_path)):
                if item.suffix.lower() in {".tsx", ".jsx", ".ts", ".js", ".mdx", ".md"} and "app" in item.relative_to(project_path).parts:
                    try:
                        sources[item] = strip_comments(read_text(item))
                    except OSError:
                        continue
        below = {item: text for item, text in sources.items() if path.parent in item.parents and item != path}
        writers = [item for item, text in below.items() if _WRITES_TITLE.search(text)]
        pages = [item for item in below if item.stem == "page"]
        covered = [page for page in pages if any(
            writer.parent == page.parent or (writer.stem == "layout" and writer.parent in page.parents) for writer in writers)]  # a page's metadata is its own
        if pages and len(covered) == len(pages):
            result["issues"] = [issue for issue in result["issues"] if issue not in _HEAD_ISSUES]
        elif not writers and not _HEAD_ISSUES.intersection(result["issues"]):
            result["issues"].append("No page metadata: neither this root layout nor a file below it exports metadata or writes a <title>")


_LITERAL_NAME = re.compile(r"(?:\{\s*)?([\"'`])([^{}]*)\1(?:\s*\})?|([^{}\"'`]+)")


def _has_meta(metas: List[dict], pattern: "re.Pattern[str]", *names: str) -> bool:
    """True when one of the attributes ``names`` of a <meta> matches, or is only known at run time (``property={key}``)."""
    for meta in metas:
        if SPREAD in meta or SERVER_ATTRIBUTES in meta:
            return True
        for value in filter(None, map(meta.get, names)):
            literal = _LITERAL_NAME.fullmatch(value)
            if literal is None or pattern.match((literal.group(2) or literal.group(3) or "").strip()):
                return True
    return False


def _is_empty_description(meta: dict) -> bool:
    """True for ``<meta name="description" content="">``, unless an ``id`` or a ``data-`` attribute lets a script fill it."""
    return (meta.get("name", "").strip("\"'") == "description" and _EMPTY_VALUE.fullmatch(meta.get("content", "")) is not None
            and not any(name == "id" or name.startswith("data-") for name in meta))


def _head_is_elsewhere(content: str, source: str, markup: bool) -> bool:
    """True when the <head> of the (comment free) ``content`` is not where its tags are written."""
    return HEAD_WRITTEN_ELSEWHERE.search(content) is not None or head_is_injected(source, markup)


def check_content(content: str, head_source: Optional[str] = None, markup: bool = False) -> List[str]:
    """Return SEO issues for one page source.

    ``head_source`` is the same page with its server code readable (``_php_as_expressions``): in ``content`` every
    PHP block is masked. ``markup``: see ``strip_comments``.
    """
    issues: List[str] = []
    source = head_source if head_source is not None else content
    content = strip_comments(content, markup=markup)  # a tag inside a comment is not markup
    is_layout = HEAD_ELEMENT.search(content) is not None and not _head_is_elsewhere(content, source, markup)

    if is_layout:
        metas = [tag_attributes(attributes) for attributes in _opening_tag_attributes(content, "meta|Meta|META")]
        if not _has_title(content):
            issues.append("Missing <title> tag")
        if not _has_meta([meta for meta in metas if not _is_empty_description(meta)], DESCRIPTION, "name"):
            issues.append("Missing meta description")
        if not _has_meta(metas, OPEN_GRAPH, "property", "name"):
            issues.append("Missing Open Graph tags")

    if len(H1_ELEMENT.findall(content)) > 1:
        h1_count = h1_shown_together(content if head_source is None else strip_comments(head_source, markup=markup))
        if h1_count > 1:
            issues.append(f"Multiple H1 tags ({h1_count})")

    # An empty alt is how a decorative image is marked (WCAG H67), so it is not an issue; a missing alt is.
    for attributes in () if draws_an_image(content) else _opening_tag_attributes(content, "img|IMG"):
        if is_never_seen(tag_attributes(attributes)):
            continue  # the pixel of an ad network: ``<noscript><img ... style="display:none"></noscript>``
        # ``alt`` without a value is ``alt=""``; a spread or a PHP block may carry the alt: cannot tell.
        if not {"alt", SPREAD, SERVER_ATTRIBUTES} & tag_attributes(attributes).keys():
            issues.append("Image missing alt attribute")
            break
    # The one empty alt that is content: the only thing inside a link, which then has no name and no anchor text.
    for link in LINKED_EMPTY_ALT_IMAGE.finditer(content):
        named = tag_attributes(link.group(1))
        if not (_has_any(named, SPREAD, SERVER_ATTRIBUTES)
                or any(_has_text(named, name) for name in ("aria-label", "aria-labelledby", "title"))):
            issues.append("Linked image has empty alt attribute (the link has no text or accessible name)")
            break
    return issues


def check_page(file_path: Path, root: Optional[Path] = None, elsewhere: Optional[List[str]] = None) -> dict:
    """The issues of one file. ``elsewhere`` receives its name when it has a <head> that a framework writes."""
    display = file_path.relative_to(root).as_posix() if root else file_path.name
    try:
        content = read_markup_source(file_path)
        head_source = _php_as_expressions(read_text(file_path)) if is_server_template_suffix(file_path) else None
    except OSError as exc:
        return {"file": display, "issues": [f"Error: {exc}"]}
    markup = file_path.suffix.lower() in MARKUP_SUFFIXES
    if content is not None:
        from accessibility_checker import lower_html_tags
        content = lower_html_tags(content, file_path)
    if head_source is not None:
        from accessibility_checker import lower_html_tags
        head_source = lower_html_tags(head_source, file_path)
    if elsewhere is not None and content is not None and HEAD_ELEMENT.search(content):
        if _head_is_elsewhere(strip_comments(content, markup=markup), head_source if head_source is not None else content, markup):
            elsewhere.append(display)
    return {"file": display, "issues": check_content(content, head_source, markup) if content is not None else []}


def _pages_in_docs(project_path: Path, args) -> str:
    """Where the pages are when they are only in a folder that this audit leaves out (a site served from ``docs/``)."""
    folders = {"docs", "documentation", "examples"}
    found: Dict[str, int] = {}
    for page in find_pages(project_path, path_filter_from_args(project_path, args)):
        name = next((part for part in page.relative_to(project_path).parts[:-1] if part.lower() in folders), None)
        if name:
            found[name] = found.get(name, 0) + 1
    return "".join(f"; {count} in {name}/ not read: to include them, add !{name}/ to .redevkit/audit-ignore"
                   for name, count in sorted(found.items()))


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Audit page sources for SEO basics")
    parser.add_argument("project", nargs="?", default=".")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        print(json.dumps({"error": f"Directory not found: {project_path}"}))
        return EXIT_USAGE

    print(f"\n{'=' * 60}")
    print("  SEO CHECKER - Search Engine Optimization Audit")
    print(f"{'=' * 60}")
    print(f"Project: {project_path}")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    path_filter = seo_filter(project_path, args)
    print(path_filter.describe())
    print("-" * 60)

    from accessibility_checker import lower_html_tags, strip_comments
    from geo_checker import _is_noindex  # here: geo_checker imports this file
    all_paths = list(path_filter.walk(project_path))
    pages = find_pages(project_path, path_filter, paths=all_paths)
    left_out = []
    for path in pages:
        if path.suffix.lower() in {".html", ".htm"}:
            try:
                if _is_noindex(strip_comments(lower_html_tags(read_text(path), path), markup=True)):
                    left_out.append(path)
            except OSError:
                continue
    left_out_set = set(left_out)
    pages = [path for path in pages if path not in left_out_set]
    not_read = views_not_read(project_path, path_filter, paths=all_paths)
    if left_out:
        names = ", ".join(path.relative_to(project_path).as_posix() for path in left_out[:5])
        print(f"Not judged: {len(left_out)} page(s) marked noindex ({names}{', ...' if len(left_out) > 5 else ''})")
    if not pages:
        print("    Looking for: HTML, JSX, TSX, PHP views in pages/app/routes/views directories")
        print(f"SKIPPED (no page files found{_pages_in_docs(project_path, args)}{'; ' + not_read if not_read else ''})")
        return EXIT_SKIPPED

    print(f"Found {len(pages)} page files to analyze\n")
    elsewhere: List[str] = []
    results = [check_page(f, project_path, elsewhere) for f in pages]
    judge_root_layouts(project_path, results, path_filter, paths=all_paths)
    not_checked = [*unread_heads(project_path, results, elsewhere, path_filter), *([not_read] if not_read else [])]
    all_issues = [result for result in results if result["issues"]]

    print("=" * 60)
    print("SEO ANALYSIS RESULTS")
    print("=" * 60)
    if all_issues:
        issue_counts: dict = {}
        for item in all_issues:
            for issue in item["issues"]:
                issue_counts[issue] = issue_counts.get(issue, 0) + 1
        print("\nIssue Summary:")
        for issue, count in sorted(issue_counts.items(), key=lambda x: -x[1]):
            print(f"  [{count}] {issue}")
        print(f"\nAffected files ({len(all_issues)}):")
        for item in all_issues[:MAX_LISTED]:
            print(f"  - {item['file']}: {'; '.join(item['issues'])}")
        if len(all_issues) > MAX_LISTED:
            print(f"  ... and {len(all_issues) - MAX_LISTED} more files (all of them are in \"findings\" below)")
    else:
        print("\n[OK] No SEO issues found" + (" in what was checked" if not_checked else "!"))
    for note in not_checked:
        print(f"SKIPPED ({note})")

    total_issues = sum(len(item["issues"]) for item in all_issues)
    passed = total_issues == 0
    output = {
        "script": "seo_checker",
        "project": str(project_path),
        "files_checked": len(pages),
        "files_with_issues": len(all_issues),
        "issues_found": total_issues,
        "findings": all_issues,
        "not_checked": not_checked,
        "passed": passed,
    }
    print("\n" + json.dumps(output, indent=2))
    return EXIT_PASS if passed else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
