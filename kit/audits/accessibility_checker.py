#!/usr/bin/env python3
"""Lightweight static accessibility audit for HTML, JSX, TSX and PHP views.

This checker intentionally limits itself to findings that can be inferred from
source. Component names such as ``<Button>`` and ``<InputGroup>`` are not
mistaken for native HTML elements.

Comments (HTML ``<!-- -->``, JSX ``{/* */}``, JS ``/* */`` and ``//``) are
removed before any check, so a tag mentioned in a comment is never a finding.
``//`` in the text of an element (``<p>a // b</p>``) is not a comment, and in an HTML file or a PHP view it is
one only inside a <script> or a <style>.
JSX expressions such as ``tabIndex={1}`` are recognised. In ``.php`` and
``.phtml`` views every PHP block is replaced by a dynamic-value marker first
(see ``audit_common``); PHP files without markup (controllers, models) are not
pages and are ignored. Checks that need a whole document (``<html lang>``, skip
link) only run on files that contain that element, so partial views never
trigger them.

Paths follow the shared exclusion policy (``audit_common.PathFilter``).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from bisect import bisect_left
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import (  # noqa: E402
    PathFilter, add_exclusion_arguments, holds_jsx, is_server_template_suffix, is_test_file, path_filter_from_args,
    read_markup_source, views_not_read,
)

EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
SUFFIXES = {".html", ".htm", ".jsx", ".tsx", ".js", ".vue", ".svelte", ".astro", ".php", ".phtml"}
# Inputs whose accessible name comes from value/alt or the browser default.
SELF_LABELLED_INPUTS = {"submit", "reset", "button", "image"}

# Comments and the strings that may hold a comment mark, read in one pass: ``accept="image/*"``,
# ``import.meta.glob("./*.svg")`` and ``"see // here"`` open no comment, and a quote inside a comment opens
# no string. A ``/*`` glued to a word, ``*``, ``.``, ``\`` or ``[`` is text or a regex (``accept=image/*``,
# ``/\/*$/``). A // comment starts at line start or after a delimiter; "http://" and ``url(//cdn...)`` never match. A quote after
# a word character is an apostrophe ("Don't"). Only an attribute value or a template literal spans lines.
_COMMENT_OR_STRING = re.compile(
    r"(?P<html><!--)|(?P<block>(?<![\w*.\\\[])(?<!:/)/\*)|(?P<line>(?:(?<=[\s;{}(),])|\A)(?<!url\()//[^\n]*)"
    r"|(?P<template>(?<!\\)`(?:[^`\\]|\\.)*`)"
    r"|=\s*(?:\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')"
    r"|(?<![\w\\>])(?:\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')",
    re.DOTALL,
)
# Inside a template literal (CSS-in-JS, an HTML string) a comment starts after a space or a delimiter; it never
# goes past the end of the literal.
_COMMENT_IN_TEMPLATE = re.compile(r"(?P<html><!--)|(?P<block>(?<=[\s;{}`])/\*)")
_COMMENT_CLOSERS = {"html": "-->", "block": "*/"}
# What decides, on one line, whether a ``//`` is text or code: a tag that opens (group 1 when it closes itself) or
# closes an element, and a brace. ``useState<string>()`` holds no tag.
_LINE_TOKEN = re.compile(
    r"(?<![\w$])<[A-Za-z!](?:\"[^\"\n]*\"|'[^'\n]*'|\{(?:[^{}\n]|\{[^{}\n]*\})*\}|[^<>{}\"'\n])*?(/)?>|</[A-Za-z][^<>\n]*>|[{}]")
# A regex that looks for an attribute in a whole file starts with ``(?<![\w-])``: a hyphen is part of an attribute
# name, so ``data-role=`` is not ``role=``. The attributes of one tag are read with ``tag_attributes``.
NAVIGATION_BLOCK = re.compile(r"<(?:nav|header)|(?<![\w-])role\s*=\s*[\"']navigation[\"']", re.IGNORECASE)
SKIP_LINK = re.compile(r"(?<![\w-])href\s*=\s*[\"']#(?:main|main-content|maincontent|content|primary)[\"']", re.IGNORECASE)
# A component that renders the link; <SkipForward /> and <SkipBack /> are media player icons.
SKIP_LINK_COMPONENT = re.compile(r"<Skip(?:Link|Nav|To|Content|Main)")
SKIP_LINK_TEXT = re.compile(r"\b(?:skip|jump to|pular|saltar|ir (?:para|ao|al)|aller au|zum inhalt)\b", re.IGNORECASE)
SKIP_LINK_CLASS = re.compile(r"(?<![\w-])class(?:name)?\s*=\s*[\"'][^\"']*\bskip")
IN_PAGE_HREF = re.compile(r"(?<![\w-])href\s*=\s*(?:\{\s*)?[\"'`]#[^\"'`\s]")
# The next attribute name of a tag (group 1) and its ``=`` (group 2), or the start of a value on its own.
_ATTRIBUTE = re.compile(r"([^\s\"'`<>/={}]+)(\s*=\s*)?|[\"'`{]")
_UNQUOTED_VALUE = re.compile(r"[^\s>]*")
# Keys of ``tag_attributes`` for attributes that the source does not show. SPREAD may carry any of them: the
# ``{...props}`` of JSX and Svelte, ``v-bind="$attrs"``, Blade's ``{{ $attributes }}``, and a value that could not
# be read to its end. SERVER_ATTRIBUTES is a PHP block, masked as ``{...}``, or a ``{% tag %}``: it may print
# attributes, or only decide about the ones around it.
SPREAD, SERVER_ATTRIBUTES = "{...props}", "{...}"
_SHORTHAND = re.compile(r"\{\s*([a-z_$][\w$]*)\s*\}", re.IGNORECASE)  # Svelte: ``{alt}`` is ``alt={alt}``
_EMPTY_VALUE = re.compile(r"(?:\{\s*)?([\"'`])\s*\1(?:\s*\})?")
_LITERAL_WORD = re.compile(r"(?:\{\s*)?([\"'`])\s*([a-z]+)\s*\1(?:\s*\})?|([a-z]+)/?")
_FALSE = re.compile(r"\{\s*false\s*\}")
# A script fills an element that has one of these, or one of the attributes that set its content (Angular, Vue,
# Alpine, Solid, Thymeleaf; ``th:text`` is read as ``text``). The ``data-`` attributes of an icon library (Lucide,
# Feather, Iconify, Eva, Font Awesome) put an image there, and those of a test put nothing.
_FILLED_BY_SCRIPT = re.compile(
    r"(?<![\w-])(?:id|ref|data-(?!(?:lucide|feather|icon|eva|fa|test|testid|cy)(?![a-z]))[\w-]+|(?:x|v|ng)-[\w-]+|:[\w-]+)\s*=")
_CONTENT_ATTRIBUTES = (
    "dangerouslysetinnerhtml", "innerhtml", "innertext", "textcontent", "x-text", "x-html", "v-text", "v-html", "html", "text", "utext")
_LABEL_END = re.compile(r"</[Ll]abel\b")
# A control that is not shown (the hidden submit button of a form, a file input that a visible button opens)
# needs no name. The classes are those of Tailwind and Bootstrap; ``md:hidden`` hides on some screens only, and
# so does ``hidden md:block``.
_NOT_DISPLAYED = re.compile(
    r"\bdisplay\s*:\s*[\"']?none\b|\bvisibility\s*:\s*[\"']?hidden\b"
    r"|(?<![\w-])aria-hidden\s*=\s*(?:\{\s*)?[\"']?true\b")
_HIDDEN_CLASS = re.compile(r"(?<![\w:/-])(?:hidden|d-none)(?![\w:/-])")
_SHOWN_AGAIN = re.compile(r":!?(?:block|flex|grid|table|contents|inline)\b|(?<![\w-])d-(?:sm|md|lg|xl|xxl)-(?!none)")
_OPENS_FILE_DIALOG = re.compile(r"\.\s*(?:click|showPicker)\s*\(")
# Material UI's Tooltip gives its title to the control inside as aria-label.
_NAMING_WRAPPER = re.compile(r"<\w*Tooltip\s[^<>]*\btitle\s*=[^<>]*>\s*\Z")
_BUTTON_TAG = re.compile(r"<(/?)button(?![\w-])")
_BUTTON_WRAPPERS = frozenset({"span", "i", "div", "picture", "source"})
# The event of a handler attribute: ``onClick``, ``@click`` (Vue, Alpine), ``(click)`` (Angular) and ``click``, as
# ``x-on:click``, ``wire:click`` and ``v-on:click`` are read. Group 2 holds the modifiers (``.prevent``).
_HANDLER = re.compile(r"(?:on|@|\()?(click|keydown|keyup|keypress)((?:\.[\w-]+)*)\)?")
_KEY_EVENTS = ("keydown", "keyup", "keypress")
_ELSEWHERE = frozenset({"outside", "away", "window", "document"})  # the click is not on the element itself
# ARIA widget roles that make an element with a click handler a real control (given tabindex and a key handler).
INTERACTIVE_ROLES = frozenset({
    "button", "link", "menuitem", "menuitemcheckbox", "menuitemradio", "tab", "option", "checkbox", "radio",
    "switch", "treeitem",
})
# Focus stays on the element with ``aria-activedescendant`` (ARIA APG: combobox, listbox), which has the key handler.
_MANAGED_ROLES = frozenset({"option", "treeitem", "menuitem"})
POSITIVE_NUMBER = re.compile(r"(?:\{\s*)?[\"'`]?\s*\+?[1-9]")  # the start of an attribute value
TABINDEX_WRITE = re.compile(r"\.tabIndex\s*=\s*\+?[1-9]")  # ``element.tabIndex = 2``
# Navigation that comes after one of these does not stand before the content.
CONTENT_START = re.compile(r"<(?:main|footer)(?![\w-])|(?<![\w-])role\s*=\s*[\"'](?:main|contentinfo)[\"']")
MAX_LISTED = 200  # files printed one by one; the JSON summary names them all


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


_OPEN_TAG = re.compile(r"(?<![\w$])<[A-Za-z]")


class _LineReader:
    """Tells whether a ``//`` is in the text of an element that opens on its line. Each line is read once."""

    def __init__(self, content: str):
        self.content, self.position, self.open = content, 0, []

    def in_text(self, index: int) -> bool:
        line = self.content.rfind("\n", self.position, index) + 1
        if line:
            self.position, self.open = line, []
        while True:
            token = _LINE_TOKEN.search(self.content, self.position, index)
            if token is None:
                if not self.open or self.open[-1] != "<" or _OPEN_TAG.search(self.content, self.position, index):
                    return False  # code, or among the attributes of a tag
                self.position = index
                return True
            self.position, text = token.end(), token.group()
            if text == "{":
                self.open.append(text)
            elif text == "}" or text.startswith("</"):
                if self.open and (self.open[-1] == "{") == (text == "}"):
                    self.open.pop()
            elif not token.group(1) and not text.startswith("<!"):
                self.open.append("code" if re.match(r"<(?:script|style)\b", text, re.IGNORECASE) else "<")


# The files whose text is markup, and the elements that hold code in them: elsewhere in them a ``//`` is text.
# Svelte is not one: its markup holds code in braces (``onclick={() => { // ...``), as JSX does.
MARKUP_SUFFIXES = {".html", ".htm", ".php", ".phtml", ".vue"}
_CODE_ELEMENT = re.compile(  # Vue: ``<script setup generic="T extends Record<string, unknown>">``
    r"<(script|style)(?![\w-])(?:[^<>\"']|\"[^\"]{0,2000}\"|'[^']{0,2000}')*>.*?(?:</\1\s*>|\Z)", re.IGNORECASE | re.DOTALL)


def strip_comments(content: str, tokens: "re.Pattern[str]" = _COMMENT_OR_STRING, markup: bool = False,
                   spans: Optional[list[tuple[int, int]]] = None) -> str:
    """Blank out comments while keeping line numbers stable; a comment mark inside a string is not a comment.

    ``markup``: the source is that of a file of MARKUP_SUFFIXES. ``spans``: a list that receives the start and the
    end of each ``/* */`` and ``//`` comment that was blanked (not of ``<!-- -->``), in the order of the source.
    """
    code = [match.span() for match in _CODE_ELEMENT.finditer(content)] if markup else []
    code_idx = 0
    pieces, copied, position = [], 0, 0
    last_closer = {kind: content.rfind(closer) for kind, closer in _COMMENT_CLOSERS.items()}
    lines = _LineReader(content)
    while True:
        match = tokens.search(content, position)
        if match is None:
            break
        kind, position = match.lastgroup, match.end()
        if kind is None:
            continue  # a string
        if kind == "line":
            while code_idx < len(code) and code[code_idx][1] <= match.start():
                code_idx += 1
            if (markup and not (code_idx < len(code) and code[code_idx][0] < match.start())) or lines.in_text(match.start()):
                position = match.start() + 2
                continue  # "a // b" in the text of an element
        if kind == "template":
            inner: Optional[list[tuple[int, int]]] = None if spans is None else []
            clean = strip_comments(match.group(), _COMMENT_IN_TEMPLATE, spans=inner)
            if inner:
                spans += [(match.start() + start, match.start() + end) for start, end in inner]
        else:
            if kind in _COMMENT_CLOSERS:
                if last_closer[kind] < position:
                    continue  # never closed: not a comment
                closer = _COMMENT_CLOSERS[kind]
                position = content.index(closer, position) + len(closer)
            clean = re.sub(r"[^\n]", " ", content[match.start():position])
            if spans is not None and kind != "html":
                spans.append((match.start(), position))
        pieces += (content[copied:match.start()], clean)
        copied = position
    return "".join(pieces) + content[copied:]


# HTML ignores the case of a tag name; in JSX, Vue, Svelte and Astro <Input> is a component.
_HTML_SUFFIXES = {".html", ".htm", ".php", ".phtml"}
_UPPER_TAG = re.compile(r"</?[A-Z][\w:-]*(?![\w:.-])")


def lower_html_tags(content: str, path: Path | str) -> str:
    """The source of an HTML or PHP file with its tag names in lower case, except in a script (React in the page)."""
    if Path(path).suffix.lower() not in _HTML_SUFFIXES or not _UPPER_TAG.search(content):
        return content
    pieces, copied = [], 0
    for start, end in [match.span() for match in _CODE_ELEMENT.finditer(content)] + [(len(content), len(content))]:
        opened = min(end, _opening_tag_end(content, start)) if start < end else start  # <SCRIPT> itself is a tag, too
        pieces += (_UPPER_TAG.sub(lambda tag: tag.group().lower(), content[copied:opened]), content[opened:end])
        copied = end
    return "".join(pieces)


# The file that proves to a search engine who owns the site: Google (no markup in it), Yandex and Pinterest.
OWNERSHIP_FILE = re.compile(r"(?:google[0-9a-f]{12,}|yandex_[0-9a-f]{12,}|pinterest-[0-9a-z]{5,})\.html", re.IGNORECASE)


def find_html_files(project_path: Path, path_filter: Optional[PathFilter] = None,
                    paths: Optional[list[Path]] = None) -> list[Path]:
    """Markup files to check; PHP files count only when they hold markup (views)."""
    path_filter = path_filter if path_filter is not None else PathFilter(project_path)
    files = []
    for path in (paths if paths is not None else path_filter.walk(project_path)):
        if path.suffix.lower() not in SUFFIXES or is_test_file(path.relative_to(project_path)) or OWNERSHIP_FILE.fullmatch(path.name):
            continue
        if path.suffix.lower() == ".js" and not holds_jsx(path):
            continue
        if is_server_template_suffix(path):
            try:
                if read_markup_source(path) is None:
                    continue
            except OSError:
                continue
        files.append(path)
    return sorted(files)


MAX_UNBALANCED_TAGS = 20
LONG_TAG = 20_000  # characters


def _tag_spans(content: str, names: str) -> Iterator[tuple[int, int, int]]:
    """(start, end of the name, end of the tag) of every opening tag whose name matches ``names`` (a regex).

    Case-sensitive on purpose: <Input> and <Html> are components, not native elements. A hyphen is part of a
    name (<button-group> is a custom element); a dot is not (<Label.Root> matches ``Label``). Linear on a broken
    file: after MAX_UNBALANCED_TAGS tags whose quotes or braces never balance, or that end more than LONG_TAG
    characters away, a tag ends at its first ``>`` and holds no other tag.
    """
    unbalanced = last_end = 0
    for match in re.finditer(rf"<(?:{names})(?![\w-])", content):
        if unbalanced < MAX_UNBALANCED_TAGS:
            end = _balanced_tag_end(content, match.end())
        elif match.start() < last_end:
            continue
        else:
            end = -1
        if end == -1 or end - match.end() > LONG_TAG:
            unbalanced += 1
        if end == -1:
            end = content.find(">", match.end()) + 1
            if end == 0:  # no ">" is left in the file: this is the last tag
                yield match.start(), match.end(), len(content)
                return
        last_end = end
        yield match.start(), match.end(), end


def _opening_tags(content: str, tag: str) -> list[str]:
    # JSX-aware: the ``>`` of ``onChange={(e) => ...}`` does not end the tag (see _opening_tag_end).
    return [content[start:end] for start, _, end in _tag_spans(content, tag)]


def _opening_tag_end(content: str, start: int) -> int:
    """Index just after the ``>`` that closes the opening tag starting at ``start``.

    JSX-aware: a ``>`` inside a quoted value or inside ``{...}`` (``onClick={() => go()}``) does not close
    the tag. Falls back to the first ``>`` when the quotes or braces never balance.
    """
    end = _balanced_tag_end(content, start)
    if end != -1:
        return end
    first = content.find(">", start)
    return len(content) if first == -1 else first + 1


_TAG_TOKEN = re.compile(r"[\"'`{}/>]")
_TEMPLATE_TOKEN = re.compile(r"\\.|`|\$\{", re.DOTALL)
_STRING_REST = {quote: re.compile(rf"[^{quote}\\]*(?:\\.[^{quote}\\]*)*{quote}", re.DOTALL) for quote in "\"'"}
# A regex literal: on one line, and a ``/`` in a [class] does not end it. The lengths only bound a broken file.
_REGEX_LITERAL = re.compile(r"/(?![*/])(?:[^\\/\[\n]|\\.|\[(?:[^\]\\\n]|\\.){0,200}\]){1,300}/")
# What stands before a regex literal; after a name, a number or a closing bracket, ``/`` divides (or ends a tag).
_BEFORE_REGEX = re.compile(r"(?:[(,=:?!&|\[{;]|=>|\b(?:return|typeof|case))\s*\Z")
_KEYWORD = re.compile(r"\b(?:return|typeof|case|default|else|in|of)\Z")


def _balanced_tag_end(content: str, start: int, closer: str = ">") -> int:
    """As _opening_tag_end, but -1 when the quotes or braces never balance.

    With ``closer="}"``, the index just after the ``}`` that closes the ``{`` at ``start``; with a backtick, the
    same for the template literal at ``start``. Inside braces the text is JavaScript: a quote or a brace in a
    string, in a template literal (``${...}`` is code again) or in a regex literal (``/"/g``) opens nothing, and
    neither does the apostrophe of a word in JSX text (``<b>Don't</b>``).
    """
    nested: list[str] = []  # the open "{" and "`"
    index = start
    while True:
        in_template = bool(nested) and nested[-1] == "`"
        match = (_TEMPLATE_TOKEN if in_template else _TAG_TOKEN).search(content, index)
        if match is None:
            return -1
        token, index = match.group(), match.end()
        if token == "`":
            if in_template:
                nested.pop()
                if closer == "`" and not nested:
                    return index
            else:
                nested.append(token)
        elif in_template:
            if token == "${":
                nested.append("{")
        elif token == "{":
            nested.append(token)
        elif token == "}":
            if nested:
                nested.pop()
            if closer == "}" and not nested:
                return index
        elif token == ">":
            if closer == ">" and not nested:
                return index
        elif token == "/":
            if nested and _BEFORE_REGEX.search(content, max(start, index - 200), index - 1):
                literal = _REGEX_LITERAL.match(content, index - 1)
                index = literal.end() if literal else index
        elif not nested:  # an HTML attribute value: no escapes
            index = content.find(token, index) + 1
            if index == 0:
                return -1
        elif not (token == "'" and content[index - 2].isalpha()
                  and not _KEYWORD.search(content, max(start, index - 12), index - 1)):
            rest = _STRING_REST[token].match(content, index)
            if rest is None:
                return -1
            index = rest.end()


def _opening_tag_attributes(content: str, names: str) -> list[str]:
    """Lower-cased attribute text of every native opening tag whose name matches ``names`` (a regex)."""
    return [content[name_end:end].lower() for _, name_end, end in _tag_spans(content, names)]


def _value_end(text: str, start: int) -> int:
    """Index just after the attribute value (quoted, ``{...}`` or a bare word) that starts at ``start``."""
    opener = text[start:start + 1]
    if opener == "{":
        end = _balanced_tag_end(text, start, "}")
        return end if end != -1 else len(text)
    if opener and opener in "\"'`":
        return text.find(opener, start + 1) + 1 or len(text)
    return _UNQUOTED_VALUE.match(text, start).end()  # type: ignore[union-attr]


def tag_attributes(text: str) -> dict[str, str]:
    """Attribute name -> value as written (``""`` for a bare name) of an opening tag's text.

    ``data-id``, ``aria-labelledby`` and ``htmlFor`` are the attributes they are, never ``id`` or ``for``, and
    nothing inside a value is an attribute (``onChange={() => { form.id = 1 }}``, ``src="/i?alt=media"``). A
    binding counts as the attribute it sets: ``:id``, ``v-bind:id``, ``th:id``, ``[id]``, ``[attr.id]``, also in
    the short forms ``:id`` (Vue) and ``{id}`` (Svelte), whose value is ``{id}``. See SPREAD and
    SERVER_ATTRIBUTES for the two extra keys. Names are in lower case.
    """
    attributes: dict[str, str] = {}
    position = 0
    while True:
        match = _ATTRIBUTE.search(text, position)
        if match is None:
            return attributes
        name, equals = match.groups()
        position = match.end()
        if name is None:
            position = _value_end(text, match.start())
            value = text[match.start():position]
            shorthand = _SHORTHAND.fullmatch(value)
            if shorthand:
                attributes.setdefault(shorthand.group(1).lower(), value)
            elif value == SERVER_ATTRIBUTES or value.startswith("{%"):
                attributes[SERVER_ATTRIBUTES] = value
            elif re.match(r"\{\s*\.\.\.|\{\{|\{!!", value) or _is_cut(text, position, value):
                attributes[SPREAD] = value
            continue
        if equals:
            position = _value_end(text, match.end())
        value = text[match.end():position]
        if _is_cut(text, position, value):
            attributes.setdefault(SPREAD, value)
        name = name.lower().rpartition(":")[2]
        if name in ("v-bind", "x-bind") and value:  # an object of attributes (Vue, Alpine)
            attributes.setdefault(SPREAD, value)
        if name.startswith("["):
            name = name.strip("[]").removeprefix("attr.")
        elif not equals and name and match.group(1).startswith((":", "v-bind:")):
            value = f"{{{name}}}"
        attributes.setdefault(name, value)


def _is_cut(text: str, end: int, value: str) -> bool:
    """True when ``value`` is an expression whose braces never balance: it took the attributes after it, too."""
    return end == len(text) and value.startswith("{") and value.endswith(">")


def _has_any(attributes: dict[str, str], *names: str) -> bool:
    """True when one of the attributes is written with a value (``id=...``, not a bare ``id``)."""
    return any(attributes.get(name) for name in names)


def _has_text(attributes: dict[str, str], name: str) -> bool:
    """True when the attribute has a value that is not an empty string."""
    return _has_any(attributes, name) and not _EMPTY_VALUE.fullmatch(attributes[name])


def _handles(attributes: dict[str, str], *events: str) -> bool:
    """True when the element has a handler for one of the events, in any of the notations of ``_HANDLER``."""
    for name, value in attributes.items():
        match = _HANDLER.fullmatch(name) if value else None  # ``@click.stop`` alone runs nothing
        if match and match.group(1) in events and not _ELSEWHERE.intersection(match.group(2).split(".")):
            return True
    return False


def _is_on(attributes: dict[str, str], name: str) -> bool:
    """A boolean attribute: ``{false}`` turns it off; the HTML string "false" does not."""
    return name in attributes and not _FALSE.fullmatch(attributes[name])


def _word(attributes: dict[str, str], name: str) -> str:
    """The value of an attribute that holds one literal word, or "" (absent, or an expression)."""
    match = _LITERAL_WORD.fullmatch(attributes.get(name, ""))
    return (match.group(2) or match.group(3)) if match else ""


def _may_be_named(attributes: dict[str, str]) -> bool:
    """True when the attributes name the element, or may do it (attributes or content that come from elsewhere)."""
    return (_has_any(attributes, *_CONTENT_ATTRIBUTES, SPREAD, SERVER_ATTRIBUTES)
            or any(_has_text(attributes, name) for name in ("aria-label", "aria-labelledby", "title"))
            # ngx-translate writes the text of ``translate="KEY"``; the HTML attribute takes "yes" or "no"
            or (_has_text(attributes, "translate") and _word(attributes, "translate") not in ("yes", "no")))


def may_be_hidden(attributes: dict[str, str], text: str) -> bool:
    """True when the element (``text``: its lower-cased attributes) is not displayed, always or in some state."""
    classes = attributes.get("class") or attributes.get("classname") or ""
    return (_is_on(attributes, "hidden") or _NOT_DISPLAYED.search(text) is not None
            or (_HIDDEN_CLASS.search(classes) is not None and not _SHOWN_AGAIN.search(classes)))


_ONE_PIXEL = re.compile(r"\{?\s*[\"']?\s*[01](?:px)?\s*[\"']?\s*\}?")


def is_never_seen(attributes: dict[str, str]) -> bool:
    """True for the pixel of an ad network: an image of 1x1, or with ``display: none`` in its own style. A class may be taken off."""
    return (re.search(r"\bdisplay[\"']?\s*:\s*[\"'`]?\s*none\b", attributes.get("style", "")) is not None
            or all(_ONE_PIXEL.fullmatch(attributes.get(side, "")) for side in ("width", "height")))


def field_needs_label(attributes: dict[str, str], text: str, content: str) -> bool:
    """True when a form field has no accessible name in its own attributes and none that may come from elsewhere.

    ``aria-labelledby``, ``aria-label``, ``title`` and, last, ``placeholder`` name a field, as browsers compute it
    (HTML-AAM 1.0, 4.1); a <label> is the caller's part. A field that is hidden, or a file input that the code
    opens (``ref.current.click()``) from a visible button, needs none.
    """
    field_type = _word(attributes, "type")
    if field_type == "hidden" or (field_type in SELF_LABELLED_INPUTS and (
            field_type in {"submit", "reset"} or _has_any(attributes, "value", "defaultvalue", "alt"))):
        return False
    if _has_any(attributes, SPREAD, SERVER_ATTRIBUTES) or any(
            _has_text(attributes, name) for name in ("aria-label", "aria-labelledby", "title", "placeholder")):
        return False
    return not (may_be_hidden(attributes, text) or (field_type == "file" and _OPENS_FILE_DIALOG.search(content)))


def _reference(value: str) -> str:
    """The value of an ``id`` or a ``for`` without quotes and braces: ``{id}``, ``{"a"}`` and ``"a"`` can be compared."""
    return re.sub(r"[\s{}\"'`]", "", value)


def _has_skip_link(content: str, navigation: int) -> bool:
    """A link that bypasses the navigation, which starts at the index ``navigation``."""
    if SKIP_LINK.search(content) or SKIP_LINK_COMPONENT.search(content):
        return True
    for start, name_end, end in _tag_spans(content, "a|A|Link"):
        attributes = content[name_end:end].lower()
        if SKIP_LINK_CLASS.search(attributes):
            return True
        # An in-page link is a skip link when it comes before the navigation, or when its text says so.
        if IN_PAGE_HREF.search(attributes) and (
                start < navigation or SKIP_LINK_TEXT.search(content[end:].split("<", 1)[0])):
            return True
    return False


# Packages whose components draw an icon and nothing else (Lucide sets aria-hidden on it), and the modules that hold
# one icon: ``import X from "@lucide/svelte/icons/x"``, ``import DeleteIcon from "@mui/icons-material/Delete"``.
_ICON_IMPORT = re.compile(
    r"\bimport\s*\{([^{}]*)\}\s*from\s*[\"'](?:lucide-(?:react|vue-next|svelte)|@lucide/(?:vue|svelte)|react-icons/\w+"
    r"|@heroicons/(?:react|vue)/[\w/]+|@tabler/icons-(?:react|vue|svelte)|@radix-ui/react-icons|@phosphor-icons/(?:react|vue)"
    r"|react-feather|@mui/icons-material)[\"']")
_ONE_ICON_IMPORT = re.compile(
    r"\bimport\s+([A-Z]\w*)\s+from\s*[\"'](?:(?:lucide-(?:react|svelte)|@lucide/(?:vue|svelte))/(?:dist/esm/)?icons/[\w.-]+"
    r"|@mui/icons-material/\w+)[\"']")


def _icon_components(content: str) -> frozenset[str]:
    return frozenset(_ONE_ICON_IMPORT.findall(content)).union(
        name.split(" as ")[-1].strip() for names in _ICON_IMPORT.findall(content) for name in names.split(","))


def _body_names_nothing(body: str, icons: frozenset[str] = frozenset()) -> bool:
    """True when a button body gives no name: it holds nothing, or only images without a text alternative and empty
    elements (``<i class="fa fa-trash"></i>``, ``<span class="icon"></span>``).

    Text, an expression, a component and an element that a script fills may be a name, so they count as one.
    """
    text, position, svg_depth = [], 0, 0
    for match in re.finditer(r"<(/?)([A-Za-z][\w:.-]*)", body):
        if match.start() < position:
            continue  # inside an attribute of the previous tag
        text.append(body[position:match.start()])
        position = _opening_tag_end(body, match.end())
        name, attributes = match.group(2), body[match.end():position].lower()
        if name == "svg":
            svg_depth += -1 if match.group(1) else 0 if attributes.endswith("/>") else 1
        if match.group(1):
            continue
        named = tag_attributes(attributes)
        if _may_be_named(named):
            return False
        if name == "img":
            if _has_text(named, "alt"):
                return False
        elif name in icons and attributes.endswith("/>"):
            if _has_any(named, "titleaccess"):  # MUI: the <title> of its SVG
                return False
            continue
        elif name != "svg" and (name[0].isupper() if svg_depth else (
                name not in _BUTTON_WRAPPERS or _FILLED_BY_SCRIPT.search(attributes))):
            return False
    text.append(body[position:])
    # {" "} is white space, and { } is what is left of a comment
    return not re.sub(r"\{\s*(?:([\"'])\s*\1\s*)?\}", "", "".join(text)).strip()


_TEMPLATE_CODE = re.compile(r"\{\{|\{%|<app-root|<\?|<%|\{\.\.\.\}|\bth:|\$\{|\[\[|@Html\b")  # Jinja, PHP, EJS, Thymeleaf, Razor


def check_content(content: str, markup: bool = False, static_page: bool = False) -> list[str]:
    """The issues of one source; ``markup``: see ``strip_comments``."""
    issues: list[str] = []
    content = strip_comments(content, markup=markup)

    # Positions of the <label> tags: +1 opens one, -1 closes it. A control inside a label is labelled by its text.
    label_tags = list(_tag_spans(content, "label|Label"))
    labels = sorted([(start, 1) for start, _, end in label_tags if content[end - 2:end] != "/>"]
                    + [(match.start(), -1) for match in _LABEL_END.finditer(content)])

    def inside_label(position: int) -> bool:
        previous = bisect_left(labels, (position,))
        return previous > 0 and labels[previous - 1][1] == 1

    # A complete static page has every <label> it will ever have. A script may still name a field: ``data-``, ``x-``.
    whole_page = static_page and re.search(r"<html(?![\w-])", content, re.IGNORECASE) is not None and not _TEMPLATE_CODE.search(content)
    page_labels = {_reference(tag_attributes(content[after:close].lower()).get("for", "")) for _, after, close in label_tags} - {""} if whole_page else set()

    unnamed_fields = set()  # one finding for each kind of field
    for start, name_end, end in _tag_spans(content, "input|select|textarea"):
        tag, text = content[start + 1:name_end], content[name_end:end].lower()
        if tag in unnamed_fields:
            continue
        attributes = tag_attributes(text)
        # An id lets a <label for> of another file name the input. A name does not label it: accepted all the
        # same, as documented.
        if inside_label(start) or (_has_any(attributes, "id", "name") and not (
                whole_page and _reference(attributes.get("id", "")) not in page_labels)):
            continue
        if field_needs_label(attributes, text, content):
            issues.append(f"Native {tag} without a <label>, aria-label, or aria-labelledby (this complete page has no <label for> with its id)"
                          if whole_page and _has_any(attributes, "id", "name") else f"Native {tag} without id, name, aria-label, or aria-labelledby")
            unnamed_fields.add(tag)

    icons = _icon_components(content)
    labelled_ids: Optional[set[str]] = None  # what the for= of the file's labels name
    for start, name_end, end in _tag_spans(content, "button"):
        attributes, body = content[name_end:end].lower(), ""
        if not attributes.endswith("/>"):  # <button ... /> (JSX) has no body
            boundary = _BUTTON_TAG.search(content, end)
            if boundary is None or not boundary.group(1):
                continue  # never closed: its body is unknown
            body = content[end:boundary.start()]
        named = tag_attributes(attributes)
        if _may_be_named(named) or _has_any(named, "children"):
            continue
        if may_be_hidden(named, attributes) or not _body_names_nothing(body, icons):
            continue
        # A <button> is labelable: a <label> around it, or with its id, names it (the usual markup of a switch).
        if inside_label(start) or _NAMING_WRAPPER.search(content, max(0, start - 300), start):
            continue
        if _has_any(named, "id"):
            if labelled_ids is None:
                parsed = [tag_attributes(content[after:close].lower()) for _, after, close in label_tags]
                labelled_ids = {_reference(label.get("for") or label.get("htmlfor") or "") for label in parsed} - {""}
            if _reference(named["id"]) in labelled_ids:
                continue
        issues.append("Native button without accessible text or label")
        break

    html_tags = _opening_tag_attributes(content, "html")
    # ``<html <?php language_attributes(); ?>>`` (WordPress), ``<html {...props.htmlAttributes}>`` (Gatsby)
    if html_tags and not any(_has_text(tag, "lang") or _has_any(tag, SPREAD, SERVER_ATTRIBUTES)
                             for tag in map(tag_attributes, html_tags)):
        issues.append("Missing lang attribute on <html>")

    # A skip link bypasses repeated blocks (WCAG 2.4.1): required only when the
    # document has navigation or a header before its content.
    navigation, main_start = NAVIGATION_BLOCK.search(content), CONTENT_START.search(content)
    if navigation and main_start and main_start.start() < navigation.start():
        navigation = None
    if navigation and _opening_tags(content, "body") and not _has_skip_link(content, navigation.start()):
        issues.append(SKIP_LINK_ISSUE)

    # Native elements are lowercase; the notations of the handler are those of _HANDLER. A click handler on an
    # element a keyboard cannot reach is the issue: it needs an interactive role (button, menuitem, tab,
    # ...), tabindex and a key handler. ``<li role="none"><button role="menuitem">`` has no click handler
    # on the <li>, so it is never reported.
    lowered = content.lower()
    for text in _opening_tag_attributes(content, "div|span|li|section|article"):
        attributes = tag_attributes(text)
        if not _handles(attributes, "click") or _has_any(attributes, SPREAD):
            continue  # ``{...getItemProps()}`` may carry the role, the tabindex and the key handler
        role = _word(attributes, "role")
        if _word(attributes, "aria-hidden") == "true" or (role in _MANAGED_ROLES and "aria-activedescendant" in lowered):
            continue  # a backdrop beside a close button; an option whose keyboard is that of the combobox
        interactive_role = role in INTERACTIVE_ROLES
        if not (interactive_role and _handles(attributes, *_KEY_EVENTS) and _has_any(attributes, "tabindex")):
            issues.append("Non-interactive element with onClick lacks role, tabIndex, or keyboard handler")
            break

    # Only the attribute: a variable or a parameter called tabIndex is not one.
    if TABINDEX_WRITE.search(content) or (
            "tabindex" in content.lower() and any(
                "tabindex" in text and POSITIVE_NUMBER.match(tag_attributes(text).get("tabindex", ""))
                for text in _opening_tag_attributes(content, r"[A-Za-z][\w.:-]*")
            )):
        issues.append("Avoid positive tabIndex values")

    for text in _opening_tag_attributes(content, "audio|video"):
        attributes = tag_attributes(text)
        # WCAG 1.4.2: the native controls pause it and turn the sound off
        if _is_on(attributes, "autoplay") and not any(_is_on(attributes, name) for name in ("muted", "controls")) and not _has_any(attributes, SPREAD):
            issues.append("Autoplay media should be muted")
            break

    for text in _opening_tag_attributes(content, "div"):
        attributes = tag_attributes(text)
        if _word(attributes, "role") == "button" and not _has_any(attributes, SPREAD) and (
                not _has_any(attributes, "tabindex") or not _handles(attributes, *_KEY_EVENTS)):
            issues.append("role='button' requires tabIndex and a keyboard handler")
            break

    return issues


SKIP_LINK_ISSUE = "Document body is missing a skip-to-main-content link"
_NATIVE_NAVIGATION = re.compile(r"<(?:nav|header)(?![\w-])|role\s*=\s*[\"']navigation[\"']")


def _renders_skip_link(file_path: Path) -> bool:
    try:
        return _has_skip_link(strip_comments(lower_html_tags(read_markup_source(file_path) or "", file_path)), 0)
    except OSError:
        return False


def check_accessibility(file_path: Path) -> list[str]:
    try:
        content = read_markup_source(file_path)
    except OSError:
        return []
    suffix = file_path.suffix.lower()
    if content is None:
        return []
    return check_content(lower_html_tags(content, file_path), suffix in MARKUP_SUFFIXES, suffix in {".html", ".htm"})


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Static accessibility audit for HTML, JSX, TSX and PHP views")
    parser.add_argument("project", nargs="?", default=".")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    project_path = Path(args.project).resolve()
    if not project_path.is_dir():
        print(json.dumps({"error": f"Directory not found: {project_path}"}))
        return EXIT_USAGE

    print(f"\n{'=' * 60}\n[ACCESSIBILITY CHECKER] WCAG Static Audit\n{'=' * 60}")
    print(f"Project: {project_path}")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n" + "-" * 60)

    path_filter = path_filter_from_args(project_path, args)
    print(path_filter.describe())
    all_paths = list(path_filter.walk(project_path))
    files = find_html_files(project_path, path_filter, paths=all_paths)
    print(f"Found {len(files)} HTML/JSX/TSX/PHP view files")
    not_read = views_not_read(project_path, path_filter, paths=all_paths)
    if not files:
        print(f"SKIPPED (no HTML, JSX, TSX or PHP view files found{'; ' + not_read if not_read else ''})")
        return EXIT_SKIPPED
    if not_read:
        print(f"SKIPPED ({not_read})")
    # Read as it always was: the search for a skip link stops at the first file that has one, and only a file with
    # the issue is read again for its own <nav> or <header>.
    all_issues, skip_link_somewhere = [], any(_renders_skip_link(path) for path in files)
    for file_path in files:
        issues = check_accessibility(file_path)
        if SKIP_LINK_ISSUE in issues and skip_link_somewhere and not _NATIVE_NAVIGATION.search(
                lower_html_tags(read_markup_source(file_path) or "", file_path)):
            issues.remove(SKIP_LINK_ISSUE)  # ``<Header />``: the component may render the link that another file holds
        if issues:
            all_issues.append({"file": file_path.relative_to(project_path).as_posix(), "issues": issues})

    print("\n" + "=" * 60 + "\nACCESSIBILITY ISSUES\n" + "=" * 60)
    if all_issues:
        for item in all_issues[:MAX_LISTED]:
            print(f"\n{item['file']}:")
            for issue in item["issues"]:
                print(f"  - {issue}")
        if len(all_issues) > MAX_LISTED:
            print(f"\n... and {len(all_issues) - MAX_LISTED} more files (all of them are in \"findings\" below)")
    else:
        print("No statically detectable accessibility issues found.")

    total_issues = sum(len(item["issues"]) for item in all_issues)
    output = {
        "script": "accessibility_checker",
        "project": str(project_path),
        "files_checked": len(files),
        "files_with_issues": len(all_issues),
        "issues_found": total_issues,
        "findings": all_issues,
        "not_checked": [not_read] if not_read else [],
        "passed": total_issues == 0,
    }
    print("\n" + json.dumps(output, indent=2))
    return EXIT_PASS if output["passed"] else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
