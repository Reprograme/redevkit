#!/usr/bin/env python3
"""
UX Audit Script - Full Frontend Design Coverage

Analyzes code for compliance with:

1. CORE PSYCHOLOGY LAWS:
   - Hick's Law (nav items, form complexity)
   - Fitts' Law (target sizes, touch targets)
   - Miller's Law (chunking, memory limits)
   - Von Restorff Effect (primary CTA visibility)
   - Serial Position Effect (important items at start/end)

2. EMOTIONAL DESIGN (Don Norman):
   - Visceral (first impressions, gradients, animations)
   - Behavioral (feedback, usability, performance)
   - Reflective (brand story, values, identity)

3. TRUST BUILDING:
   - Security signals (SSL, encryption on forms)
   - Social proof (testimonials, reviews, logos)
   - Authority indicators (certifications, awards, media)

4. COGNITIVE LOAD MANAGEMENT:
   - Progressive disclosure (accordion, tabs, "Advanced")
   - Visual noise (too many colors/borders)
   - Familiar patterns (labels, standard conventions)

5. PERSUASIVE DESIGN (Ethical):
   - Smart defaults (pre-selected options)
   - Anchoring (original vs discount price)
   - Social proof (live indicators, numbers)
   - Progress indicators (progress bars, steps)

6. TYPOGRAPHY SYSTEM (9 sections):
   - Font Pairing (max 3 families)
   - Line Length (45-75ch)
   - Line Height (proper ratios)
   - Letter Spacing (uppercase, display text)
   - Weight and Emphasis (contrast levels)
   - Responsive Typography (clamp())
   - Hierarchy (sequential headings)
   - Modular Scale (consistent ratios)
   - Readability (chunking, subheadings)

7. VISUAL EFFECTS (10 sections):
   - Glassmorphism (blur + transparency)
   - Neomorphism (dual shadows, inset)
   - Shadow Hierarchy (elevation levels)
   - Gradients (usage, overuse)
   - Border Effects (complexity check)
   - Glow Effects (text-shadow, box-shadow)
   - Overlay Techniques (image text readability)
   - GPU Acceleration (transform/opacity vs layout)
   - Performance (will-change usage)
   - Effect Selection (purpose over decoration)

8. COLOR SYSTEM (7 sections):
   - PURPLE BAN (default of the frontend-design skill; a color is purple by its hue, written as hex, rgb(),
     hsl(), oklch(), oklab(), a CSS name, a Tailwind class or its color variable. The source does not tell a primary or accent
     color from a minor one, so every strong purple fails; a purple hex color declared in the project's
     DESIGN.md turns the finding into a warning)
   - 60-30-10 Rule (dominant, secondary, accent)
   - Color Scheme Patterns (monochromatic, analogous)
   - Dark Mode Compliance (no pure black/white)
   - WCAG Contrast (low-contrast detection)
   - Color Psychology Context (food + blue = bad)
   - HSL/OKLCH-Based Palettes (recommended approach; oklch(), lab(), color-mix() count)

9. ANIMATION GUIDE (6 sections):
   - Duration Appropriateness (50ms minimum, 1s max transitions)
   - Easing Functions (ease-out for entry, ease-in for exit)
   - Micro-interactions (hover/focus feedback)
   - Loading States (skeleton, spinner, progress)
   - Page Transitions (fade/slide for routing)
   - Scroll Animation Performance (no layout properties)

10. MOTION GRAPHICS (7 sections):
   - Lottie Animations (reduced motion fallbacks)
   - GSAP Memory Leaks (useGSAP, or kill/revert on unmount; component files only)
   - SVG Animation Performance (stroke-dashoffset sparingly)
   - 3D Transforms (perspective parent, mobile warning)
   - Particle Effects (mobile fallback)
   - Scroll-Driven Animations (JS scroll code: throttle with rAF; CSS timelines need none)
   - Motion Decision Tree (functional vs decorative)

11. ACCESSIBILITY:
   - Alt text for images
   - Reduced motion checks
   - Form labels

Usage:
    python ux_audit.py <project_path_or_file> [--json] [--exclude PATTERN] [--no-gitignore]

Files: .tsx/.jsx/.html/.vue/.svelte/.css and PHP views (.php/.phtml with markup;
their PHP blocks are masked first). Paths follow the shared exclusion policy
(``audit_common.PathFilter``) plus ``ui/`` (generated component libraries).
With no such file the audit is SKIPPED.
"""
from __future__ import annotations

import argparse
import colorsys
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Iterator, List, Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import (  # noqa: E402
    PathFilter, add_exclusion_arguments, holds_jsx, is_test_file, path_filter_from_args, read_markup_source, read_text, views_not_read,
)
# JSX-aware tag reading (``onClick={() => go()}`` does not end the tag) and comment removal.
from accessibility_checker import (  # noqa: E402
    MARKUP_SUFFIXES, MAX_LISTED, SERVER_ATTRIBUTES, SPREAD, _has_any, _opening_tag_attributes, _word, field_needs_label,
    is_never_seen, lower_html_tags,
    strip_comments, tag_attributes,
)


EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
EXTENSIONS = {'.tsx', '.jsx', '.js', '.html', '.htm', '.vue', '.svelte', '.astro', '.css', '.scss', '.sass', '.less', '.php', '.phtml'}
THEME_FILE = re.compile(r'tailwind\.config\.[cm]?[jt]s\Z')
COMPONENT_EXTENSIONS = {'.tsx', '.jsx', '.vue', '.svelte'}
# Banned purple family, as Tailwind classes; the other notations are read by _purple_colors.
_PURPLE_CLASS = re.compile(
    r"\b(?:bg|text|from|via|to|border|ring|fill|stroke|outline|decoration|accent|caret|divide|shadow|placeholder)"
    r"-(?:purple|violet|fuchsia)-\d{2,3}\b", re.IGNORECASE)
# Tailwind 4 has a CSS variable for each color: ``var(--color-violet-600)``, ``bg-(--color-violet-600)``.
_PURPLE_VARIABLE = re.compile(r"(?:\bvar\(\s*|-[(\[])--(color-(?:purple|violet|fuchsia)-(?:50|[1-9]00|950))(?![\w-])")
_PALE_PURPLE = re.compile(r"#(?:ddd6fe|ede9fe)|[a-z]+-(?:purple|violet|fuchsia)-(?:50|100|200)|lavender", re.IGNORECASE)
_HEX_COLOR = re.compile(r"#([0-9a-fA-F]{6})(?:[0-9a-fA-F]{2})?\b")
# CSS color names count only as the value of a color: "Color: purple" in the text of a page is copy, and the
# ``color: 'purple'`` of a data object is the color of a product. ``indigo`` is left out: in the palettes of the
# component libraries it is a blue.
_PURPLE_NAME = re.compile(
    r"(?<![\w.-])(?:purple|violet|fuchsia|magenta|lavender|rebeccapurple|blueviolet|darkviolet|darkmagenta|darkorchid"
    r"|mediumorchid|mediumpurple|orchid)(?![\w-])", re.IGNORECASE)
_COLOR_DECLARATION = re.compile(  # CSS, in a style sheet or a style attribute; property names are in lower case
    r"(?<![\w-])(?:--[\w-]+|[$@][\w-]+|(?:[a-z]+-)?(?:color|background|fill|stroke|border|outline|shadow)(?:-[a-z]+)*)"
    r"\s*:\s*([^;{}<>\"'`]{1,300})(?=[;}\"'`])")
_COLOR_STRING = re.compile(  # ``backgroundColor: "purple"``, ``<rect fill="purple">``, ``style={{ color: 'purple' }}``
    r"(?:(?<![\w-])(?:(?:background|border|outline|accent|caret|shadow|fill|stroke|stop|primary|brand)Color|background|fill|stroke)\s*:"
    r"|(?<![\w-])(?:fill|stroke|stop-color|stopColor|bgcolor)\s*=\s*\{?"
    r"|\b(?:style|sx|css)\s*=\s*\{\{[^{}]{0,600}?(?<![\w-])color\s*:)\s*([\"'`][a-zA-Z]+[\"'`])")
_HEX_VALUE = re.compile(
    r"(?<![\w&/-])(?:(#[0-9a-f]{6})([0-9a-f]{2})?\b"
    # three or four digits: only where a value ends, and only in the value of a color (see _is_color_value)
    r"|(#[0-9a-f]{3,4})(?=\s*(?:!important\s*)?[;,)}\"'`\]]))", re.IGNORECASE)
# What stands before the "#a0f" of a color; ``querySelector('#cafe')``, ``trigger: "#cafe"`` and ``:is(#dad, #mum)`` hold an id.
_COLOR_WORD = (r"(?<![\w$-])[\"']?[\w$-]*(?:colou?r|palette|swatch|background|(?<![a-z])bg|fill|stroke|border|outline|shadow|gradient"
               r"|primary|secondary|accent|brand|purple|violet)[\w$-]*[\"']?")
_BEFORE_COLOR = re.compile(
    r"(?:(?<![\w.#&-])(?:--[\w-]+|[$@][\w-]+|(?:[a-z]+-)?(?:color|background|fill|stroke|border|outline|shadow)(?:-[a-z]+)*"
    r"|(?:-webkit-)?(?:filter|backdrop-filter|column-rule|text-decoration|text-emphasis|text-stroke|mask))"
    r"\s*:[^;{}<>\"'`]*"  # a CSS declaration
    r"|gradient\([^;{}<>\"'`]*"
    r"|-\["  # bg-[#a0f]
    # ``primary: "#a0f"``, ``fill='#a0f'``, ``color={on ? '#a0f' : '#fff'}``, ``border: '1px solid #a0f'``
    r"|(?i:" + _COLOR_WORD + r"|(?<![\w$-])[\"']?(?:main|light|dark|default|hex|\d{2,3})[\"']?)\s*[:=]\s*\{?"
    r"(?:[^:=,;(){}\[\]<>?]{0,100}\?[^:=,;(){}\[\]<>?]{0,100}:)?[^:=,;(){}\[\]<>]{0,100}[\"'`][^:=;{}\[\]<>\"'`]{0,100}"
    # ``colors: ['#fff', '#a0f']``, ``new THREE.Color('#a0f')``, ``addColorStop(0, '#a0f')``
    r"|(?i:" + _COLOR_WORD + r")(?:\s*:\s*\w+\[\])?\s*[:=]?\s*[\[(][^:=;(){}\[\]<>]*[\"'`]"
    r"|Color\]\s*=\s*useState(?:<\w+>)?\(\s*[\"'`]"
    r"|theme-color[\"']\s+content\s*=\s*[\"'])\Z")
_URL = re.compile(r"\burl\(\s*[\"']?(?!data:)[^()\"'\s]{0,2000}[\"']?\s*\)", re.IGNORECASE)
_COLOR_FUNCTION = re.compile(r"(?<![\w-])(rgb|hsl|oklch|oklab)a?\(([^()]{5,80})\)", re.IGNORECASE)
# ``--primary: 262.1 83.3% 57.8%``, read as ``hsl(var(--primary))`` (shadcn/ui on Tailwind 3).
_HSL_CHANNELS = re.compile(r"(?<![\w-])--[\w-]+\s*:\s*([\d.]+(?:deg)?\s+[\d.]+%\s+[\d.]+%)\s*(?=[;}])")
# ``--chart-4: oklch(...)`` of the default theme of shadcn/ui, in any notation: a chart series is not an accent.
_CHART_VARIABLE = re.compile(r"(?<![\w-])--(?:color-)?chart-[\w-]+[\"']?\s*:\s*[\"']?(?:var\(\s*|hsl\(\s*)?\Z")
_COLOR_NUMBER = re.compile(r"([-+]?(?:\d+\.?\d*|\.\d+))(%|deg|turn|rad)?")
_ANCHOR = re.compile(r"\bhref\s*=\s*\{?\s*[\"'`]#[^\"'`\s]*")
FAINT = 0.2  # alpha below which a color is a tint
# A negation that governs the color which comes after it, in English, Portuguese or Spanish: "Don't use #...",
# "| Avoid | #... |", "no purple (#...)". In "sem gradiente: #..." and in the Portuguese "no botão" (in the
# button), it says nothing about the color.
_FORBIDS = (r"\b(?:avoid|evit(?:e|ar)|ban(?:ned)?|forbidden|proibid[oa]s?|prohibid[oa]s?|(?:don[’']?t|do not|never)[\s:*]+use"
            r"|(?:não|nunca|jamais)[\s:*]+(?:use|usar)|no (?:use|uses|usar))\b")
_NEGATION = re.compile(
    _FORBIDS + r"(?![^\n]*(?:;|\.\s))"
    r"|\b(?:no|not|never|without|não|nunca|sem|sin)\s+(?:an?\s+|the\s+|o\s+|el\s+)?"
    r"(?:(?:purple|violet|fuchsia|magenta|lavender|roxo|violeta|lil[áa]s|p[úu]rpura|morado)\b)?[\s(:\[`\"']*\Z",
    re.IGNORECASE)
_DESIGN_HEADING = re.compile(r"\s*(?:(#{1,6})\s+(.+)|\*\*([^*]+)\*\*:?\s*)\Z")
_DONTS = re.compile(_FORBIDS + r"|\bdon[’']?t'?s?\b|\bdo not\b|\bnão (?:faça|fazer)\b|\bno hacer\b|\banti-?(?:patterns?|padr)", re.IGNORECASE)
_DOS = re.compile(r"\bdo(?:[’']?s)?\s*(?:and|&|/|e|y|,)|\bfaça\s*(?:e|/|,)", re.IGNORECASE)


def _design_lines(text: str) -> Iterator[str]:
    """The lines of a DESIGN.md, without the sections that list what not to do ("Don'ts", "Evite")."""
    skipped = 0  # level of the heading of the section being skipped
    for line in text.splitlines():
        heading = _DESIGN_HEADING.match(line)
        if heading:
            level = len(heading.group(1) or "") or 7  # a line in bold is a heading below the others
            if not skipped or level <= skipped:
                title = heading.group(2) or heading.group(3)
                skipped = level if _DONTS.search(title) and not _DOS.search(title) else 0
        if not skipped:
            yield line


def _is_purple(red: float, green: float, blue: float) -> bool:
    """True for a color (0 to 1) of the purple family: violet, purple, fuchsia, magenta (not indigo, pink, a pale tint or a neutral)."""
    hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
    return (248 <= hue * 360 <= 310 and saturation > 0.2 and 0.12 < lightness < 0.86
            and max(red, green, blue) - min(red, green, blue) >= 0.15)


def _is_purple_hex(digits: str) -> bool:
    """As _is_purple, for the 6 digits of a hex color."""
    return _is_purple(*(int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)))


def _oklab_to_rgb(lightness: float, a: float, b: float) -> tuple[float, ...]:
    """sRGB (0 to 1, clipped) of an OKLab color (https://bottosson.github.io/posts/oklab/)."""
    long = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    medium = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    linear = (4.0767416621 * long - 3.3077115913 * medium + 0.2309699292 * short,
              -1.2684380046 * long + 2.6097574011 * medium - 0.3413193965 * short,
              -0.0041960863 * long - 0.7034186147 * medium + 1.7076147010 * short)
    return tuple(min(1.0, 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055) for v in (max(0.0, v) for v in linear))


def _color_function(name: str, arguments: str) -> Optional[tuple[tuple[float, ...], float]]:
    """((red, green, blue), alpha) of a color function with literal numbers, else None (``var()``, ``from``, ``none``)."""
    parts = [_COLOR_NUMBER.fullmatch(part) for part in re.split(r"[\s,_/]+", arguments.strip())]
    if len(parts) not in (3, 4) or None in parts:
        return None
    numbers = [(float(part.group(1)), part.group(2)) for part in parts if part]

    def scaled(index: int, percent: float, plain: float) -> float:
        value, unit = numbers[index]
        return value * (percent if unit == "%" else plain)

    def degrees(index: int) -> float:
        value, unit = numbers[index]
        return (value * {"turn": 360, "rad": 180 / math.pi}.get(unit, 1)) % 360

    alpha = scaled(3, 0.01, 1) if len(numbers) == 4 else 1.0
    if name == "rgb":
        color = tuple(min(1.0, max(0.0, scaled(i, 0.01, 1 / 255))) for i in range(3))
    elif name == "hsl":
        color = colorsys.hls_to_rgb(degrees(0) / 360, min(1.0, scaled(2, 0.01, 0.01)), min(1.0, scaled(1, 0.01, 0.01)))
    elif name == "oklab":
        color = _oklab_to_rgb(scaled(0, 0.01, 1), scaled(1, 0.004, 1), scaled(2, 0.004, 1))
    else:
        chroma, hue = scaled(1, 0.004, 1), math.radians(degrees(2))
        color = _oklab_to_rgb(scaled(0, 0.01, 1), chroma * math.cos(hue), chroma * math.sin(hue))
    return color, alpha


def _purple_colors(content: str) -> tuple[list[str], list[str]]:
    """(strong purples, pale tints), as written, in the order of the source."""
    content = _URL.sub("url()", _ANCHOR.sub("", content))  # ``url(purple.png)`` and ``url(#a0f)`` name a file and an id
    found = [(match.start(), match.group(), _PALE_PURPLE.fullmatch(match.group(match.lastindex or 0)) is not None)
             for pattern in (_PURPLE_CLASS, _PURPLE_VARIABLE) for match in pattern.finditer(content)]
    for match in _HEX_VALUE.finditer(content):
        long, alpha, short = match.groups()
        digits = long[1:] if long else "".join(digit * 2 for digit in short[1:4])
        alpha = alpha or (short[4:] * 2 if short else "")
        if short and not _is_purple_hex(digits):
            continue
        # No id starts with a digit: "#80f" is a color wherever it stands ("#808" may be the number of an issue).
        if short and not (short[1].isdigit() and not short[1:].isdigit()) and not _BEFORE_COLOR.search(
                content, max(0, match.start() - 300), match.start()):
            continue
        if _PALE_PURPLE.fullmatch("#" + digits):
            found.append((match.start(), match.group(), True))
        elif _is_purple_hex(digits):
            found.append((match.start(), match.group(), bool(alpha) and int(alpha, 16) / 255 < FAINT))
    for match in _COLOR_FUNCTION.finditer(content):
        color = _color_function(match.group(1).lower(), match.group(2))
        if color and _is_purple(*color[0]):
            found.append((match.start(), match.group(), color[1] < FAINT))
    for match in _HSL_CHANNELS.finditer(content):
        color = _color_function("hsl", match.group(1))
        if color and _is_purple(*color[0]):
            found.append((match.start(1), match.group(1), False))
    for pattern in (_COLOR_DECLARATION, _COLOR_STRING):
        for value in pattern.finditer(content):
            found += [(value.start(1) + name.start(), name.group(), _PALE_PURPLE.fullmatch(name.group()) is not None)
                      for name in _PURPLE_NAME.finditer(value.group(1))]
    found = sorted(item for item in found if not _CHART_VARIABLE.search(content, max(0, item[0] - 60), item[0]))
    return [text for _, text, pale in found if not pale], [text for _, text, pale in found if pale]


def _declared(line: str) -> Iterator[tuple[int, bool]]:
    """(position, whether it is purple) of each hex color and each ``rgb()``, ``hsl()``, ``oklch()`` or ``oklab()`` of the line."""
    for match in _HEX_COLOR.finditer(line):
        yield match.start(), _is_purple_hex(match.group(1))
    for match in _COLOR_FUNCTION.finditer(line):
        color = _color_function(match.group(1).lower(), match.group(2))
        yield match.start(), color is not None and _is_purple(*color[0])


def design_allows_purple(folder: Path) -> bool:
    """True when the project's DESIGN.md (in ``folder`` or a parent, up to the repository root) declares a purple color.

    The signal is a hex value: the unfilled template names purple only in words, to say that it is off. A color
    after a negation on its line ("Don't use #8b5cf6"), or in a section of don'ts, is not declared.
    """
    for parent in (folder, *folder.parents):
        design = parent / "DESIGN.md"
        if design.is_file():
            try:
                text = re.sub(r"<!--.*?-->", "", read_text(design), flags=re.DOTALL)
            except OSError:
                return False
            return any(purple and not _NEGATION.search(line[:start]) for line in _design_lines(text) for start, purple in _declared(line))
        if (parent / ".git").exists() or (parent / ".redevkit").exists():
            return False
    return False


def _line_pattern(*parts: str) -> "re.Pattern[str]":
    """The parts in this order on one line, as ``a.*b``, in linear time on a file that is one long line.

    ``a.*b`` rescans the rest of the line from every ``a``; here the text between ``a`` and ``b`` holds no
    other ``a``, so each stretch is read once. The answer of ``search`` is the same.
    """
    pattern = parts[-1]
    for part in reversed(parts[:-1]):
        pattern = f'(?:{part})(?:(?!{part}).)*?(?:{pattern})'
    return re.compile(pattern)


_LIGHT_ON_LIGHT = _line_pattern(r'(?:bg-(?:gray|slate|zinc)-50|bg-white)\b', r'text-(?:gray|slate|zinc)-[12]00\b')
_DARK_ON_DARK = _line_pattern(r'(?:bg-(?:gray|slate|zinc)-9[05]0|bg-black)\b', r'text-(?:gray|slate|zinc)-[89]00\b')
_ENTRY_EASE_IN = (_line_pattern(r'ease-in\s', 'entry'), _line_pattern('fade-in', 'ease-in'))
_EXIT_EASE_OUT = (_line_pattern(r'ease-out\s', 'exit'), _line_pattern('fade-out', 'ease-out'))
_FADE_TO_TRANSPARENT = _line_pattern('gradient', 'transparent')
_ANIMATED_CIRCLE = _line_pattern('<circle', 'animate')
_LINK_TO = _line_pattern('Link', 'to')
_PAGE_TRANSITION = (_line_pattern('transition', 'page'), _line_pattern('fade', 'route'))
_LOTTIE_FALLBACK = (_line_pattern('prefers-reduced-motion', 'lottie'), _line_pattern('lottie', 'isPaused|stop'))
_CANVAS_PARTICLES = (_line_pattern('canvas', 'loop'), _line_pattern('requestAnimationFrame', 'draw'))
_SCROLL_PROGRESS = _line_pattern('scroll', 'progress')
_GSAP_EFFECT_CLEANUP = _line_pattern('useEffect', 'return', 'gsap')


_GSAP_SETUP = re.compile(r'(?:^|;)[ \t]*import\b(?:(?!\bimport\b)[^;\'"])*[\'"][^\'"\n]*[\'"]|\bgsap\s*\.\s*(?:registerPlugin|config|defaults)\([^()]*\)', re.MULTILINE)


def _any(patterns: Sequence["re.Pattern[str]"], content: str) -> bool:
    return any(pattern.search(content) for pattern in patterns)


def _float(value: str) -> Optional[float]:
    try:
        return float(value)
    except ValueError:
        return None


# Fitts' Law. WCAG 2.5.8 (AA, WCAG 2.2) asks for 24x24 CSS px; 44px is the AAA target of 2.5.5. Only a
# height of 10-23px counts (1-9px is a rule or divider, 24px passes), only on a control (a button, link or
# form field: an icon or a divider may be small) and only the real ``height`` / ``min-height`` property or its
# logical form, ``block-size`` / ``min-block-size`` (``line-height: 20px`` and ``max-height`` are not the size of
# a target).
SMALL_TARGET_PX = 24
_SMALL_HEIGHT = re.compile(r'(?<![\w-])(?:min-)?(?:height|block-size)\s*:\s*(?:1\d|2[0-3])px', re.IGNORECASE)
_SMALL_TAILWIND_HEIGHT = re.compile(r'(?<![\w-])h-[1-5](?![\w.\[/-])')  # h-1 .. h-5 = 4px .. 20px; h-6 = 24px
# The lookbehind starts a match only after a brace (or at the start): text without braces is read once, not
# once per character.
_CSS_RULE = re.compile(r'(?<![^{}])([^{}]+)\{([^{}]*)\}')
_CONTROL_SELECTOR = re.compile(
    r'button|btn|\b(?:input|select|textarea|switch|toggle|chip|tab|link)\b'
    r'|(?<![\w-])a(?![\w-])|\[role=["\']?(?:button|link|tab|menuitem)',
    re.IGNORECASE,
)
_CONTROL_TAGS = 'button|a|input|select|textarea|summary|Button|IconButton|Link'


# Its label is the target too: the size of the box says nothing.
_CHECK = re.compile(r'(?<![\w-])(?:type|role)[\s|]*=[\s|]*\{?\s*["\']?(?:checkbox|radio)\b|(?<![\w-])input[.#][\w-]*(?:checkbox|radio)', re.IGNORECASE)
_ATTRIBUTE_OR_ARGUMENTS = re.compile(r'\[[^\[\]]*\]|(?::[\w-]+)?\([^()]*\)')


def _without_details(selector: str) -> str:
    """The selector without what tells nothing of the element: attributes other than ``type`` and ``role``, and the
    arguments of the pseudo-classes other than ``:is`` and ``:where``, whose separators are not those of the selector."""
    def shorten(match: "re.Match[str]") -> str:
        text = match.group(0)
        kept = re.match(r'\[\s*(?:type|role)\b|:(?:is|where)\(', text)
        return re.sub(r'[\s>+~,]+', '|', text).replace('(', '|').replace(')', '|') if kept else ''
    return _ATTRIBUTE_OR_ARGUMENTS.sub(shorten, _ATTRIBUTE_OR_ARGUMENTS.sub(shorten, selector))


_CHECK_PARENT = re.compile(r'\.[\w-]*(?:checkbox|radio)', re.IGNORECASE)  # ``.checkbox input``
_PSEUDO_ELEMENT = re.compile(r'::|:(?:before|after)\b')
_GROWN_TAILWIND = re.compile(r'(?<![\w-])(?:before|after):-inset')
_GROWN_CLASS = re.compile(r'\.([\w-]+)::?(?:before|after)\b')
_NEGATIVE_INSET = re.compile(r'(?<![\w-])inset(?:-block)?\s*:\s*(?:-|calc\()')


def has_small_touch_targets(content: str) -> bool:
    """True when a control is sized below the WCAG 2.5.8 minimum (24x24 CSS px).

    The size of an icon inside the control (``.btn svg``) is not the size of the control, and a pseudo-element with a
    negative ``inset`` extends its hit area.
    """
    rules = _CSS_RULE.findall(content)
    grown = {name for selector, body in rules if _NEGATIVE_INSET.search(body) for name in _GROWN_CLASS.findall(selector)}
    for selector, body in rules:
        if not _SMALL_HEIGHT.search(body):
            continue
        for part in _without_details(selector).split(','):
            subject = (re.split(r'[\s>+~]+', part.strip()) or [''])[-1]
            if _CHECK_PARENT.search(part) and re.match(r'input(?![\w-])(?!.*\[[\s|]*type\b)', subject):
                continue
            if (_CONTROL_SELECTOR.search(subject) and not _CHECK.search(subject) and not _PSEUDO_ELEMENT.search(subject)
                    and not grown.intersection(re.findall(r'\.([\w-]+)', subject))):
                return True
    return any(
        (_SMALL_TAILWIND_HEIGHT.search(attributes) or _SMALL_HEIGHT.search(attributes))
        and not _CHECK.search(attributes) and not _GROWN_TAILWIND.search(attributes)
        and not (grown and grown.intersection(re.findall(r'[\w-]+', attributes)))
        for attributes in _opening_tag_attributes(content, _CONTROL_TAGS)
    )


# What a ``transition`` names, and what the steps of a ``@keyframes`` change. The value is the quoted one of a style
# object, or ends at the quote that closes a ``style`` attribute or a string (no operator before it, no word after it:
# not ``drag ? 'none' : 'width'``), or at the end of the declaration. Bounded: no closing brace is read twice.
_TRANSITION_VALUE = re.compile(r"""(?<![\w-])transition(?:-?[pP]roperty)?\s*:\s*(?:(["'`])([^"'`]*)\1|([^;{}<>"'`]*[^\s;{}<>"'`?|&+:,=(\[])\s*["'`](?!\w)|([^;{}<>]*?)(?=[;{}<>]|,\s*[\w$-]+\s*:|$))""")
_NOT_A_PROPERTY = re.compile(r'[\d.+!-]|(?:ease|linear|steps?|cubic-bezier|allow-discrete|normal|none|calc|var)\b')
_TIME = re.compile(r'(?<![\w.])([\d.]+)m?s\b')
_KEYFRAMES = re.compile(r'@(?:-webkit-)?keyframes\s+[\w-]+\s*\{((?:[^{}]*\{[^{}]*\})*)')
_LAYOUT_PROPERTY = r'(?<![\w-])(?:(?:min|max)-)?(width|height|top|left|right|bottom|margin|padding)(?:-(?:top|left|right|bottom|block|inline)(?:-(?:start|end))?)?'
_LAYOUT_NAME = re.compile(_LAYOUT_PROPERTY + r'(?![\w-])')
_LAYOUT_DECLARATION = re.compile(_LAYOUT_PROPERTY + r'\s*:')


def _transitions_all(value: str) -> bool:
    """True when the value of a ``transition`` names ``all``, or only a time, which means the same. A time of 0 moves nothing."""
    value = value.lstrip('"\'`')
    for _ in range(4):  # ``calc(var(--speed) * 1ms)``: from the inside out
        value = re.sub(r'(?<![\w-])[\w-]*\([^()]*\)', '', value)
    for item in value.split(','):
        names = [word for word in item.split() if not _NOT_A_PROPERTY.match(word)]
        times = _TIME.findall(item)
        timed = any(time.strip('0.') for time in times)
        alone = 'all' in names and all(name == 'all' or name[0] in '$@#' for name in names)  # not a sentence
        if (alone and (timed or not times)) or (not names and timed):
            return True
    return False


def animated_layout_properties(content: str) -> List[str]:
    """The layout properties that a transition or a keyframe of ``content`` (without comments) animates, ``all`` for ``transition: all``.

    ``all`` is a finding by itself: which state of the element changes what is written in another rule, file or
    script, and the ``frontend-design`` skill never uses it.
    """
    found = []
    for match in _TRANSITION_VALUE.finditer(content):
        value = match.group(2) or match.group(3) or match.group(4) or ''
        found += _LAYOUT_NAME.findall(value)
        if any(map(_transitions_all, re.findall(r"""[?:|&]\s*["'`]([^"'`]*)["'`]""", value) or [value])):  # ``open ? 'all .3s' : 'none'``
            found.append('all')
    found += [name for steps in _KEYFRAMES.findall(content) for name in _LAYOUT_DECLARATION.findall(steps)]
    return sorted(set(found))


# Black is right on paper and for who asks for more contrast.
_CONTRAST_BLOCK = re.compile(r'@media[^{}]{0,200}(?:prefers-contrast|forced-colors|print)[^{}]{0,200}\{(?:[^{}]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\})*[^{}]*\}')


# Form fields that need a label: not hidden, and not a button-like input (its name is its value or alt).
_UNLABELLED_INPUT_TYPES = frozenset({'hidden', 'submit', 'reset', 'button', 'image'})
# The ``title`` or the ``placeholder`` of another element labels nothing; field_needs_label reads those of the field.
_LABEL_HINT = re.compile(r'<label\b|(?<![\w-])htmlFor\s*=', re.IGNORECASE)
_WHOLE_PAGE = re.compile(r'<(?:html|body|!doctype)\b', re.IGNORECASE)


def needs_form_labels(source: str) -> bool:
    """True when the source has a form field without a name of its own and no <label> at all.

    A field is judged as in ``accessibility_checker.py`` (``field_needs_label``). In a component or a partial
    view, the <label> of a field with an ``id`` may be in another file, and so may the one that wraps a field
    component: a file with only one field, which has a ``name``, and no form.
    """
    fields = []
    for text in _opening_tag_attributes(source, 'input|select|textarea'):
        attributes = tag_attributes(text)
        if _word(attributes, 'type') in _UNLABELLED_INPUT_TYPES:
            continue
        if SPREAD in attributes:
            return False  # ``{...props}`` on a field may carry its label: cannot tell
        if field_needs_label(attributes, text, source):
            fields.append(attributes)
    if not fields or _LABEL_HINT.search(source):
        return False
    if _WHOLE_PAGE.search(source):
        return True
    if len(fields) == 1 and _has_any(fields[0], 'name') and not re.search(r'<form\b', source, re.IGNORECASE):
        return False
    return not all(_has_any(attributes, 'id') for attributes in fields)


_IMAGE_RESPONSE = re.compile(r'\bfrom\s*["\'](?:next/og|@vercel/og|satori)["\']')


def has_img_without_alt(source: str) -> bool:
    """True when a native <img> has no alt attribute; ``{...props}`` or a PHP block may carry one: cannot tell."""
    if _IMAGE_RESPONSE.search(source):
        return False  # opengraph-image.tsx: its JSX becomes a picture
    return any(not {'alt', SPREAD, SERVER_ATTRIBUTES} & tag_attributes(text).keys() and not is_never_seen(tag_attributes(text))
               for text in _opening_tag_attributes(source, 'img'))


# The first font of a font-family declaration, quoted or not: the value ends at ``;``, at the ``}`` of a block
# without a final semicolon, or at the quote or tag that ends a style attribute.
_FIRST_FONT = re.compile(r'font-family:\s*(?:"([^"\n]*)"|\'([^\'\n]*)\'|([^;},"\'<>\n]*))', re.IGNORECASE)
# A Google Fonts URL has one ``family=`` for each family (css2) or one for all of them (css: ``Inter|Lora``).
_GOOGLE_FONT_URL = re.compile(r'fonts\.googleapis\.com[^"\'\s)<>]{0,2000}', re.IGNORECASE)
_GOOGLE_FONT = re.compile(r'(?:[?&]|&amp;)family=([^"\'&)<>\n]+)', re.IGNORECASE)
# CSS-wide keywords, generic families and the fonts of the operating system add no family to the design;
# neither does a value that is only known elsewhere (``var(--font-sans)``, ``ui-*``, an interpolation).
_NOT_A_FONT_CHOICE = frozenset({
    'inherit', 'initial', 'unset', 'revert', 'revert-layer', 'sans-serif', 'serif', 'monospace', 'cursive', 'fantasy',
    'math', 'emoji', 'fangsong', 'system-ui', '-apple-system', 'blinkmacsystemfont', 'arial', 'georgia',
    'times new roman', 'courier new', 'verdana', 'helvetica', 'tahoma',
})


# ``@font-face`` that only adjusts a system font (``src: local(...)``, no ``url()``): the fallback of the swap, not a family.
_FONT_FACE = re.compile(r'@font-face\s*\{([^{}]*)\}', re.IGNORECASE)


def _fallback_faces(content):
    """Names of the metric-adjusted fallbacks a file declares (``next/font`` style)."""
    names = set()
    for body in _FONT_FACE.findall(content):
        if re.search(r'\blocal\(', body, re.IGNORECASE) and not re.search(r'\burl\(', body, re.IGNORECASE):
            names.update(''.join(groups).strip().lower() for groups in _FIRST_FONT.findall(body))
    return names


# Material Icons and Symbols, Font Awesome, bootstrap-icons: they draw icons, not text.
_ICON_FONT = re.compile(r'material symbols|font ?awesome|(?:.*[\s_-])?icons?\b')


# JavaScript scroll code: a scroll listener or handler. A CSS selector (``.scroll-progress``) or copy is not.
_JS_SCROLL_HANDLER = re.compile(r'addEventListener\(\s*["\']scroll["\']|\bon[Ss]croll\s*[=:({]')


# A write to a layout property from JavaScript: ``el.style.left = x``, ``el.style.setProperty("top", x)``.
_LAYOUT_WRITE = re.compile(
    r'\bstyle\s*(?:\.\s*(?:width|height|top|left)|\[\s*["\'](?:width|height|top|left)["\']\s*\])\s*[-+*/]?=(?!=)'
    r'|\bsetProperty\(\s*["\'](?:width|height|top|left)["\']')
# ``onScroll={...}`` and a function ``onScroll``; ``addEventListener('scroll', ...)``; ``window.onscroll = ...`` and
# the HTML attribute ``onscroll="..."``.
_ON_SCROLL = re.compile(
    r'\bonScroll\b(?:=>|[^\n;{}<>]){0,200}\{|(?P<listener>\baddEventListener\()\s*["\']scroll["\']\s*,|(?P<assigned>\bonscroll\s*=(?!=)\s*)')
_ASSIGNED_BLOCK = re.compile(r'(?:=>|[^\n;{}<>]){0,200}\{')
_ARROW_BODY = re.compile(r'[^\n;{}]{0,200}=>\s*\{')


_STRING_OR_BRACKET = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|[{}()]')


def _block_end(text: str, start: int, pair: str = '{}') -> int:
    """Index after the bracket that closes the one opened just before ``start`` (the end of the text when none does)."""
    depth = 1
    for match in _STRING_OR_BRACKET.finditer(text, start):
        depth += {pair[0]: 1, pair[1]: -1}.get(match.group(), 0)
        if depth == 0:
            return match.end()
    return len(text)


_NAMED_HANDLER = re.compile(
    r'\baddEventListener\(\s*["\']scroll["\']\s*,\s*([A-Za-z_$][\w$]*)\s*[,)]|\bonScroll\s*=\s*\{\s*([A-Za-z_$][\w$]*)\s*\}|\.onscroll\s*=\s*([A-Za-z_$][\w$]*)\s*[;\n]')


def named_scroll_handlers(source: str) -> list[str]:
    """The code of the scroll handlers that the file passes by name and defines (``const onMove = () => {``, ``function onMove() {``)."""
    handlers = []
    for name in {''.join(groups) for groups in _NAMED_HANDLER.findall(source)}:
        definition = re.compile(rf'\b(?:function\s+{re.escape(name)}\s*\(|(?:const|let|var)\s+{re.escape(name)}\s*(?::[^=\n]+)?=(?!=))')
        for match in definition.finditer(source):
            brace = re.compile(r'(?:=>|[^\n;{}=]|=(?!>)){0,200}\{').match(source, match.end())
            if brace:
                handlers.append(source[brace.start():_block_end(source, brace.end())])
    return handlers


def scroll_handlers(source: str) -> list[str]:
    """The code of every scroll handler written in place, in the forms of ``_ON_SCROLL``; a named handler is not followed."""
    handlers, position = [], 0
    while True:
        match = _ON_SCROLL.search(source, position)
        if match is None:
            return handlers
        if match.group('listener'):
            position = _block_end(source, match.end(), '()')
            handlers.append(source[match.start():position])
            continue
        if match.group('assigned'):
            block = _ASSIGNED_BLOCK.match(source, match.end())
            quote = source[match.end():match.end() + 1]
            if quote and quote in '"\'':
                position = source.find(quote, match.end() + 1) + 1 or len(source)
            elif block:
                position = _block_end(source, block.end())
            else:  # ``() => bar.style.width = x;``, or a name
                position = next((found.start() for found in re.compile(r'[;\n]').finditer(source, match.end())), len(source))
            handlers.append(source[match.start():position])
            continue
        position = _block_end(source, match.end())
        body = _ARROW_BODY.match(source, position)  # ``const onScroll = ({ target }) => { ... }``: that was the parameter
        if body and '=>' not in source[match.end():position] and not re.match(r'onScroll\s*=\s*\{', match.group()):
            position = _block_end(source, body.end())
        handlers.append(source[match.start():position])


def _is_blue_hex(digits: str) -> bool:
    """True for a 6-digit hex color whose hue is blue (190-250 degrees) and that is not near gray."""
    red, green, blue = (int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4))
    hue, lightness, saturation = colorsys.rgb_to_hls(red, green, blue)
    return 190 <= hue * 360 <= 250 and saturation > 0.3 and 0.1 < lightness < 0.9


# CSS scroll-driven animations run off the main thread: there is nothing to throttle with
# requestAnimationFrame. Only JavaScript scroll code needs that.
_CSS_SCROLL_TIMELINE = re.compile(r'(?:animation-timeline|(?:view|scroll)-timeline(?:-name|-axis|-inset)?)\s*:[^;}]*', re.IGNORECASE)
# The blur needs a background that lets something through; what ``var()`` holds is only known elsewhere.
_TRANSLUCENT_BACKGROUND = re.compile(
    r'background(?:-color)?\s*:[^;{}]{0,1000}?(?:rgba\(|hsla\(|var\(|\btransparent\b'
    r'|(?:rgb|hsl|hwb|lab|lch|oklab|oklch|color)\((?:[^()/]|\([^()]*\)){0,200}/'
    r'|#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{4})(?![0-9a-fA-F]))'
    r'|bg-opacity|bg-[a-z0-9-]+/(?:\d|\[)')
_BACKDROP_BLUR = re.compile(r'backdrop-filter\s*:\s*(?!none|initial|unset|inherit|revert)[^\s;}]', re.IGNORECASE)
# A background of the rule itself; a gradient or an image may let something through.
_PLAIN_BACKGROUND = re.compile(
    r'(?<![\w-])background(?:-color)?\s*:\s*(?!none|initial|unset|inherit|revert|url\(|[\w-]*gradient\()[^\s;}]', re.IGNORECASE)


_TAG_IN_COMMENT = re.compile(r'<[A-Za-z/!]')


def with_markup_comments(content: str, source: str, spans: Sequence[tuple[int, int]]) -> str:
    """``source`` (``content`` without its comments) with the ``/* */`` and ``//`` comments of ``spans`` that hold a
    tag read again.

    A ``/*`` in the text of a page (``<p>a /* b</p>``) is no comment, but it reads as one up to the next ``*/``: the
    styles and the scripts between them would not be judged. A comment that does hold a tag is judged, as it was.
    """
    pieces, copied = [], 0
    for start, end in spans:
        if _TAG_IN_COMMENT.search(content, start, end):
            pieces += (source[copied:start], content[start:end])
            copied = end
    return ''.join(pieces) + source[copied:] if pieces else source


def blurs_an_opaque_background(source: str) -> bool:
    """True when a rule with a ``backdrop-filter`` sets an opaque background, or when nothing in the file is translucent.

    The background of the rule decides; one without any (a utility class, another rule of the same element) may
    have it anywhere in the file.
    """
    bodies = [body for _, body in _CSS_RULE.findall(source) if _BACKDROP_BLUR.search(body)]
    return (any(_PLAIN_BACKGROUND.search(body) and not _TRANSLUCENT_BACKGROUND.search(body) for body in bodies)
            or not _TRANSLUCENT_BACKGROUND.search(source))


# ``color-scheme``, ``prefers-color-scheme``, ``print-color-adjust`` and ``(color-gamut: p3)`` declare no color.
_COLOR_VARIABLE = re.compile(r'--color-|color-(?!scheme|adjust|mix|gamut|index|interpolation|rendering)|primary-|secondary-')
# Modern color functions are as good as hsl() for a palette (perceptual spaces, derived tokens).
_PALETTE_COLOR_FUNCTION = re.compile(r'(?<![\w-])(?:hsla?|oklch|oklab|lab|lch|hwb|color-mix|color)\(', re.IGNORECASE)
# View Transitions (CSS ``@view-transition``, ``document.startViewTransition``, the ``viewTransition`` prop
# of a router link, React ``<ViewTransition>``, Astro ``<ClientRouter />``) are page transitions too.
_VIEW_TRANSITION = re.compile(r'view-?transition|\bClientRouter\b|\btransition:(?:animate|name|persist)', re.IGNORECASE)


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass

# UX-specific directories, on top of the shared exclusion defaults.
SKIP_DIRS = {"ui"}

class UXAuditor:
    def __init__(self, root: Optional[str] = None):
        self.issues = []
        self.warnings = []
        self.files_checked = 0
        self.root = root  # findings name the path relative to it (many files are called page.tsx)
        self.purple_allowed = False  # DESIGN.md declares a purple color (see design_allows_purple)

    def audit_file(self, filepath: str) -> None:
        try:
            content = read_markup_source(filepath)
        except OSError:
            return
        if content is None:
            return  # a PHP file without markup (controller, model): not a view
        content = lower_html_tags(content, filepath)

        self.files_checked += 1
        filename = Path(os.path.relpath(filepath, self.root)).as_posix() if self.root else os.path.basename(filepath)
        # for the tag and color checks: a tag or a color inside a comment is not one of the page
        comments: list[tuple[int, int]] = []
        source = strip_comments(content, markup=os.path.splitext(filepath)[1].lower() in MARKUP_SUFFIXES, spans=comments)
        # for the fonts, will-change and the throttle of a scroll handler, which were read with the comments: a
        # commented-out rule or call is not one of the page, and no text of the page hides one
        written = with_markup_comments(content, source, comments)

        # Pre-calculate common flags
        divs = _opening_tag_attributes(content, 'div')
        has_long_text = (
            bool(re.search(r'<p|article', content, re.IGNORECASE))
            or any('text' in attributes.partition('class=')[2] for attributes in divs)
            or any('text' in attributes for attributes in _opening_tag_attributes(content, 'span')))
        has_form = bool(re.search(r'<form|<input|password|credit|card|payment', content, re.IGNORECASE))
        complex_elements = len(re.findall(r'<input|<select|<textarea|<option', content, re.IGNORECASE))

        # --- 1. PSYCHOLOGY LAWS ---
        # Hick's Law
        nav_items = len(re.findall(r'<NavLink|<Link|<a\s+href|nav-item', content, re.IGNORECASE))
        if nav_items > 7:
            self.warnings.append(f"[Hick's Law] {filename}: {nav_items} nav items (Max 7). Consider grouping into categorized submenus.")

        # Fitts' Law (WCAG 2.5.8 AA: 24x24 CSS px; 44px is the AAA target of 2.5.5)
        if has_small_touch_targets(source):
            self.warnings.append(f"[Fitts' Law] {filename}: Small targets (< {SMALL_TARGET_PX}px, WCAG 2.5.8 minimum)")

        # Miller's Law
        form_fields = len(re.findall(r'<input|<select|<textarea', content, re.IGNORECASE))
        if form_fields > 7 and not re.search(r'step|wizard|stage', content, re.IGNORECASE):
            self.warnings.append(f"[Miller's Law] {filename}: Complex form ({form_fields} fields)")

        # Von Restorff
        if 'button' in content.lower() and not re.search('primary', content, re.IGNORECASE):
            self.warnings.append(f"[Von Restorff] {filename}: No primary CTA")

        # Serial Position Effect - Important items at beginning/end
        if nav_items > 3:
            # Check if last nav item is important (contact, login, etc.)
            # The text of each <NavLink>, <Link> or <a href> (an item without plain text is left out).
            nav_content = [text.strip() for _, text in re.findall(
                r'<(NavLink|Link|a)\b[^<>]*>([^<{]*)</\1\s*>', content, re.IGNORECASE) if re.search(r'\w', text)]
            if nav_content and len(nav_content) > 2:
                last_item = nav_content[-1].lower() if nav_content else ''
                if not any(x in last_item for x in ['contact', 'login', 'sign', 'get started', 'cta', 'button']):
                    self.warnings.append(f"[Serial Position] {filename}: Last nav item may not be important. Place key actions at start/end.")

        # --- 1.5 EMOTIONAL DESIGN (Don Norman) ---

        # Visceral: First impressions (aesthetics, gradients, animations)
        has_hero = bool(re.search(r'hero|<h1|banner', content, re.IGNORECASE))
        if has_hero:
            # Check for visual appeal elements
            has_gradient = bool(re.search(r'gradient|linear-gradient|radial-gradient', content))
            has_animation = bool(re.search(r'@keyframes|transition:|animate-', content))
            has_visual_interest = has_gradient or has_animation

            if not has_visual_interest and not re.search(r'background:|bg-', content):
                self.warnings.append(f"[Visceral] {filename}: Hero section lacks visual appeal. Consider gradients or subtle animations.")

        # Behavioral: Instant feedback and usability
        if 'onClick' in content or '@click' in content or 'onclick' in content:
            has_feedback = re.search(r'transition|animate|hover:|focus:|disabled|loading|spinner', content, re.IGNORECASE)
            has_state_change = re.search(r'setState|useState|disabled|loading', content)

            if not has_feedback and not has_state_change:
                self.warnings.append(f"[Behavioral] {filename}: Interactive elements lack immediate feedback. Add hover/focus/disabled states.")

        # Reflective: Brand story, values, identity
        has_reflective = bool(re.search(r'about|story|mission|values|why we|our journey|testimonials', content, re.IGNORECASE))
        if has_long_text and not has_reflective:
            self.warnings.append(f"[Reflective] {filename}: Long-form content without brand story/values. Add 'About' or 'Why We Exist' section.")

        # --- 1.6 TRUST BUILDING (Enhanced) ---

        # Security signals
        if has_form:
            security_signals = re.findall(r'ssl|secure|encrypt|lock|padlock|https', content, re.IGNORECASE)
            if len(security_signals) == 0 and not re.search(r'checkout|payment', content, re.IGNORECASE):
                self.warnings.append(f"[Trust] {filename}: Form without security indicators. Add 'SSL Secure' or lock icon.")

        # Social proof elements
        social_proof = re.findall(r'review|testimonial|rating|star|trust|trusted by|customer|logo', content, re.IGNORECASE)
        if not social_proof and has_long_text:
            self.warnings.append(f"[Trust] {filename}: No social proof detected. Consider adding testimonials, ratings, or 'Trusted by' logos.")

        # Authority indicators
        has_footer = bool(re.search(r'footer|<footer', content, re.IGNORECASE))
        if has_footer:
            authority = re.findall(r'certif|award|media|press|featured|as seen in', content, re.IGNORECASE)
            if len(authority) == 0:
                self.warnings.append(f"[Trust] {filename}: Footer lacks authority signals. Add certifications, awards, or media mentions.")

        # --- 1.7 COGNITIVE LOAD MANAGEMENT ---

        # Progressive disclosure
        if complex_elements > 5:
            has_progressive = re.search(r'step|wizard|stage|accordion|collapsible|tab|more\.\.\.|advanced|show more', content, re.IGNORECASE)
            if not has_progressive:
                self.warnings.append(f"[Cognitive Load] {filename}: Many form elements without progressive disclosure. Consider accordion, tabs, or 'Advanced' toggle.")

        # Visual noise check
        has_many_colors = len(re.findall(r'#[0-9a-fA-F]{3,6}|rgb|hsl', content)) > 15
        has_many_borders = len(re.findall(r'border:|border-', content)) > 10
        if has_many_colors and has_many_borders:
            self.warnings.append(f"[Cognitive Load] {filename}: High visual noise detected. Many colors and borders increase cognitive load.")

        # Familiar patterns (a hidden or button-like input needs no label)
        if needs_form_labels(source):
            self.issues.append(f"[Cognitive Load] {filename}: Form inputs without labels. Use <label> for accessibility and clarity.")

        # --- 1.8 PERSUASIVE DESIGN (Ethical) ---

        # Smart defaults
        if has_form:
            has_defaults = bool(re.search(r'checked|selected|default|value=["\'].*["\']', content))
            radio_inputs = len(re.findall(r'(?<![\w-])type=["\']radio', content, re.IGNORECASE))
            if radio_inputs > 0 and not has_defaults:
                self.warnings.append(f"[Persuasion] {filename}: Radio buttons without default selection. Pre-select recommended option.")

        # Anchoring (showing original price)
        if re.search(r'price|pricing|cost|\$\d+', content, re.IGNORECASE):
            has_anchor = bool(re.search(r'original|was|strike|del|save \d+%', content, re.IGNORECASE))
            if not has_anchor:
                self.warnings.append(f"[Persuasion] {filename}: Prices without anchoring. Show original price to frame discount value.")

        # Social proof live indicators
        has_social = bool(re.search(r'join|subscriber|member|user', content, re.IGNORECASE))
        if has_social:
            has_count = bool(re.search(r'\d[+kmb]|\d,\d', content))
            if not has_count:
                self.warnings.append(f"[Persuasion] {filename}: Social proof without specific numbers. Use 'Join 10,000+' format.")

        # Progress indicators
        if has_form:
            has_progress = bool(re.search(r'progress|step \d+|complete|%|bar', content, re.IGNORECASE))
            if complex_elements > 5 and not has_progress:
                self.warnings.append(f"[Persuasion] {filename}: Long form without progress indicator. Add progress bar or 'Step X of Y'.")

        # --- 2. TYPOGRAPHY SYSTEM (Complete Coverage) ---

        # 2.1 Font Pairing - Too many font families
        # Google Fonts URLs and the first font of every font-family declaration (@font-face included)
        font_families = {
            family.split(':')[0].strip().lower()
            for url in _GOOGLE_FONT_URL.findall(written) for value in _GOOGLE_FONT.findall(url)
            for family in value.replace('+', ' ').replace('%7C', '|').split('|')}
        for names in _FIRST_FONT.findall(written):
            first_font = re.sub(r'\s*!\s*important$', '', ''.join(names).strip().lower())
            if first_font not in _NOT_A_FONT_CHOICE and not first_font.startswith(('ui-', 'var(', '$', '{', '#{', '@')):
                font_families.add(first_font)
        font_families = {family for family in font_families - _fallback_faces(written) if family and not _ICON_FONT.match(family)}

        if len(font_families) > 3:
            self.issues.append(f"[Typography] {filename}: {len(font_families)} font families detected. Limit to 2-3 for cohesion.")

        # 2.2 Line Length - Character-based width
        if has_long_text and not re.search(r'max-w-(?:prose|[\[\\]?\d+ch[\]\\]?)|max-width:\s*\d+ch', content):
            self.warnings.append(f"[Typography] {filename}: No line length constraint (45-75ch). Use max-w-prose or max-w-[65ch].")

        # 2.3 Line Height - Proper leading ratios
        # Check for text without proper line-height
        has_text_elements = bool(re.search(r'<p|<span|<h[1-6]', content, re.IGNORECASE)) or any('text' in attributes for attributes in divs)
        if has_text_elements and not re.search(r'leading-|line-height:', content):
            self.warnings.append(f"[Typography] {filename}: Text elements found without line-height. Body: 1.4-1.6, Headings: 1.1-1.3")

        # Check for heading-specific line height issues
        if re.search(r'<h[1-6]|text-(?:xl|2xl|3xl|4xl|5xl|6xl)', content, re.IGNORECASE):
            # Extract line-height values
            line_heights = re.findall(r'(?:leading-|line-height:\s*)([\d.]+)', content)
            for lh in line_heights:
                if (_float(lh) or 0) > 1.5:
                    self.warnings.append(f"[Typography] {filename}: Heading has line-height {lh} (>1.5). Headings should be tighter (1.1-1.3).")

        # 2.4 Letter Spacing (Tracking)
        # Uppercase without tracking
        if re.search(r'uppercase|text-transform:\s*uppercase', content, re.IGNORECASE):
            if not re.search(r'tracking-|letter-spacing:', content):
                self.warnings.append(f"[Typography] {filename}: Uppercase text without tracking. ALL CAPS needs +5-10% spacing.")

        # Large text (display/hero) should have negative tracking
        if re.search(r'text-(?:4xl|5xl|6xl|7xl|8xl|9xl)|font-size:\s*[3-9]\dpx', content):
            if not re.search(r'tracking-tight|letter-spacing:\s*-[0-9]', content):
                self.warnings.append(f"[Typography] {filename}: Large display text without tracking-tight. Big text needs -1% to -4% spacing.")

        # 2.5 Weight and Emphasis - Contrast levels
        # Check for adjacent weight levels (poor contrast)
        weights = re.findall(r'font-weight:\s*(\d+)|\bfont-(thin|extralight|light|normal|medium|semibold|bold|extrabold|black)\b|fw-(\d+)', content, re.IGNORECASE)
        weight_values = []
        for w in weights:
            val = w[0] or w[1] or w[2]
            if val:
                # Map named weights to numbers
                weight_map = {'thin': '100', 'extralight': '200', 'light': '300', 'normal': '400', 'medium': '500', 'semibold': '600', 'bold': '700', 'extrabold': '800', 'black': '900'}
                val = weight_map.get(val.lower(), val)
                try:
                    weight_values.append(int(val))
                except: pass

        # Check for adjacent weights (400/500, 500/600, etc.) — deduplicate pairs per file.
        seen_pairs = set()
        for i in range(len(weight_values) - 1):
            diff = abs(weight_values[i] - weight_values[i+1])
            if diff == 100:
                pair = (weight_values[i], weight_values[i+1])
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    self.warnings.append(f"[Typography] {filename}: Adjacent font weights ({pair[0]}/{pair[1]}). Skip at least 2 levels for contrast.")

        # Too many weight levels
        unique_weights = set(weight_values)
        if len(unique_weights) > 4:
            self.warnings.append(f"[Typography] {filename}: {len(unique_weights)} font weights. Limit to 3-4 per page.")

        # 2.6 Responsive Typography - Fluid sizing with clamp()
        has_font_sizes = bool(re.search(r'font-size:|text-(?:xs|sm|base|lg|xl|2xl)', content))
        if has_font_sizes and not re.search(r'clamp\(|responsive:', content):
            self.warnings.append(f"[Typography] {filename}: Fixed font sizes without clamp(). Consider fluid typography: clamp(MIN, PREFERRED, MAX)")

        # 2.7 Hierarchy - Heading structure
        headings = re.findall(r'<(h[1-6])', content, re.IGNORECASE)
        if headings:
            # Check for skipped levels (h1 -> h3)
            for i in range(len(headings) - 1):
                curr = int(headings[i][1])
                next_h = int(headings[i+1][1])
                if next_h > curr + 1:
                    self.warnings.append(f"[Typography] {filename}: Skipped heading level (h{curr} -> h{next_h}). Maintain sequential hierarchy.")

            # Check if h1 exists for main content
            if 'h1' not in [h.lower() for h in headings] and has_long_text:
                self.warnings.append(f"[Typography] {filename}: No h1 found. Each page should have one primary heading.")

        # 2.8 Modular Scale - Consistent sizing
        # Extract font-size values
        font_sizes = re.findall(r'font-size:\s*(\d+(?:\.\d+)?)(px|rem|em)', content)
        size_values = []
        for size, unit in font_sizes:
            if unit == 'rem' or unit == 'em':
                size_values.append(float(size))
            elif unit == 'px':
                size_values.append(float(size) / 16)  # Normalize to rem

        if len(size_values) > 2:
            # Check if sizes follow a modular scale roughly
            sorted_sizes = sorted(set(size_values))
            ratios = []
            for i in range(1, len(sorted_sizes)):
                if sorted_sizes[i-1] > 0:
                    ratios.append(sorted_sizes[i] / sorted_sizes[i-1])

            # Common scale ratios: 1.067, 1.125, 1.2, 1.25, 1.333, 1.5, 1.618
            common_ratios = {1.067, 1.125, 1.2, 1.25, 1.333, 1.5, 1.618}
            for ratio in ratios[:3]:  # Check first 3 ratios
                if not any(abs(ratio - cr) < 0.05 for cr in common_ratios):
                    self.warnings.append(f"[Typography] {filename}: Font sizes may not follow modular scale (ratio: {ratio:.2f}). Consider consistent ratio like 1.25 (Major Third).")
                    break

        # 2.9 Readability - Content chunking
        # Check for very long paragraphs (>5 lines estimated)
        paragraphs = re.findall(r'<p[^<>]*>([^<]+)</p>', content, re.IGNORECASE)
        for p in paragraphs:
            word_count = len(p.split())
            if word_count > 100:  # ~5-6 lines
                self.warnings.append(f"[Typography] {filename}: Long paragraph detected ({word_count} words). Break into 3-4 line chunks for readability.")

        # Check for missing subheadings in long content
        if len(paragraphs) > 5:
            subheadings = len(re.findall(r'<h[2-6]', content, re.IGNORECASE))
            if subheadings == 0:
                self.warnings.append(f"[Typography] {filename}: Long content without subheadings. Add h2/h3 to break up text.")

        # --- 3. VISUAL EFFECTS ---

        # Glassmorphism Check
        if 'backdrop-filter' in content or 'blur(' in content:
            if blurs_an_opaque_background(source):
                self.warnings.append(f"[Visual] {filename}: Blur used without semi-transparent background (Glassmorphism fail)")

        # GPU Acceleration / Performance
        expensive_props = animated_layout_properties(source)
        if expensive_props:
            self.warnings.append(f"[Performance] {filename}: Animating expensive properties ({', '.join(expensive_props)}). Use transform/opacity where possible"
                                 f"{', and name the properties: `transition: all` also animates layout' if 'all' in expensive_props else ''}.")

        # Reduced Motion
        if re.search(r'@keyframes|transition(?:-?[pP]roperty)?:', content) and not re.search(r'prefers-reduced-motion', content):
            self.warnings.append(f"[Accessibility] {filename}: Animations found without prefers-reduced-motion check")

        # Natural Shadows
        shadows = re.findall(r'box-shadow:\s*([^;}]+)', content)
        for shadow in shadows:
            # Check if natural (Y > X) or multiple layers
            if ',' not in shadow and not re.search(r'\d+px\s+[1-9]\d*px', shadow): # Simple heuristic for Y-offset
                 self.warnings.append(f"[Visual] {filename}: Simple/Unnatural shadow detected. Consider multiple layers or Y > X offset for realism.")

        # --- 3.1 NEOMORPHISM CHECK ---
        # Check for neomorphism patterns (dual shadows with opposite directions)
        for shadow in shadows:
            # Neomorphism has two shadows: positive offset + negative offset
            if ',' in shadow and '-' in shadow:
                # Check for inset pattern (pressed state)
                if 'inset' in shadow:
                    self.warnings.append(f"[Visual] {filename}: Neomorphism inset detected. Ensure adequate contrast for accessibility.")

        # --- 3.2 SHADOW HIERARCHY ---
        # Count shadow levels to check for elevation consistency
        shadow_count = len(shadows)
        if shadow_count > 0:
            # Check for shadow opacity levels (should indicate hierarchy)
            opacities = re.findall(r'rgba?\([^()]+,\s*([\d.]+)\)', content)
            shadow_opacities = [v for v in (_float(o) for o in opacities) if v is not None and v < 0.5]
            if shadow_count >= 3 and len(shadow_opacities) > 0:
                # Check if there's variety in shadow opacities for different elevations
                unique_opacities = len(set(shadow_opacities))
                if unique_opacities < 2:
                    self.warnings.append(f"[Visual] {filename}: All shadows at same opacity level. Vary shadow intensity for elevation hierarchy.")

        # --- 3.3 GRADIENT CHECKS ---
        # Check for gradient usage
        has_gradient = bool(re.search(r'gradient|linear-gradient|radial-gradient|conic-gradient', content))
        if has_gradient:
            # Warn about mesh/aurora gradients (can be overused)
            gradient_count = len(re.findall(r'gradient', content, re.IGNORECASE))
            if gradient_count > 5:
                self.warnings.append(f"[Visual] {filename}: Many gradients detected ({gradient_count}). Ensure this serves purpose, not decoration.")

        # --- 3.4 BORDER EFFECTS ---
        # Check for gradient borders or animated borders
        has_border = bool(re.search(r'border:|border-', content))
        if has_border:
            # Check for overly complex borders
            border_count = len(re.findall(r'border:', content))
            if border_count > 8:
                self.warnings.append(f"[Visual] {filename}: Many border declarations ({border_count}). Simplify for cleaner look.")

        # --- 3.5 GLOW EFFECTS ---
        # Check for text-shadow or multiple box-shadow layers (glow effects)
        text_shadows = re.findall(r'text-shadow:\s*([^;}]+)', content)
        for ts in text_shadows:
            # Multiple text-shadow layers indicate glow
            if ',' in ts:
                self.warnings.append(f"[Visual] {filename}: Text glow effect detected. Ensure readability is maintained.")

        # Check for box-shadow glow (multiple layers with 0 offset)
        glow_shadows = [shadow for shadow in shadows if re.search(r'0\s+0\s', shadow)]
        if len(glow_shadows) > 2:
            self.warnings.append(f"[Visual] {filename}: Multiple glow effects detected. Use sparingly for emphasis only.")

        # --- 3.6 OVERLAY TECHNIQUES ---
        # Check for image overlays (for readability)
        has_images = bool(re.search(r'<img|background-image:|bg-\[url', content))
        if has_images and has_long_text:
            has_overlay = bool(re.search(r'overlay|rgba\(0|::after|::before', content) or _FADE_TO_TRANSPARENT.search(content))
            if not has_overlay:
                self.warnings.append(f"[Visual] {filename}: Text over image without overlay. Add gradient overlay for readability.")

        # --- 3.7 PERFORMANCE: will-change ---
        # Check for will-change usage (a commented-out rule is not counted)
        if re.search(r'will-change:', written):
            will_change_props = re.findall(r'will-change:\s*([^;}]+)', written)
            for prop in (name.strip().lower() for value in will_change_props for name in value.split(',')):
                if prop in ['width', 'height', 'top', 'left', 'right', 'bottom', 'margin', 'padding']:
                    self.issues.append(f"[Performance] {filename}: will-change on '{prop}' (layout property). Use only for transform/opacity.")

        # Check for excessive will-change usage
        will_change_count = len(re.findall(r'will-change:', written))
        if will_change_count > 3:
            self.warnings.append(f"[Performance] {filename}: Many will-change declarations ({will_change_count}). Use sparingly, only for heavy animations.")

        # --- 3.8 EFFECT SELECTION ---
        # Check for effect overuse (too many visual effects)
        effect_count = (
            (1 if has_gradient else 0) +
            shadow_count +
            len(re.findall(r'backdrop-filter|blur\(', content)) +
            len(re.findall(r'text-shadow:', content))
        )
        if effect_count > 10:
            self.warnings.append(f"[Visual] {filename}: Many visual effects ({effect_count}). Ensure effects serve purpose, not decoration.")

        # Check for static/flat design (no depth)
        if has_long_text and effect_count == 0:
            self.warnings.append(f"[Visual] {filename}: Flat design with no depth. Consider shadows or subtle gradients for hierarchy.")

        # --- 4. COLOR SYSTEM ---

        # 4.1 PURPLE BAN - the default of the frontend-design skill: no purple as primary or accent color, unless
        # DESIGN.md (where the brand is recorded) asks for it. The role of a color cannot be read in the source, so any
        # strong purple counts. A pale tint is neither: it never blocks.
        self._check_purple(filename, source)

        # 4.2 60-30-10 Rule check
        # Count color usage to estimate ratio
        color_hex_count = len(re.findall(r'#[0-9a-fA-F]{3,6}', content))
        hsl_count = len(re.findall(r'hsl\(', content))
        total_colors = color_hex_count + hsl_count
        if total_colors > 3:
            # Check for dominant colors (should be ~60%)
            bg_declarations = re.findall(r'(?:background|bg-|bg\[)([^;}\s]+)', content)
            text_declarations = re.findall(r'(?:color|text-)([^;}\s]+)', content)
            if len(bg_declarations) > 0 and len(text_declarations) > 0:
                # Just warn if too many distinct colors
                unique_hexes = set(re.findall(r'#[0-9a-fA-F]{6}', content))
                if len(unique_hexes) > 5:
                    self.warnings.append(f"[Color] {filename}: {len(unique_hexes)} distinct colors. Consider 60-30-10 rule: dominant (60%), secondary (30%), accent (10%).")

        # 4.3 Color Scheme Pattern Detection
        # Detect monochromatic (same hue, different lightness)
        hsl_matches = re.findall(r'hsl\((\d+),\s*\d+%,\s*\d+%\)', content)
        if len(hsl_matches) >= 3:
            hues = [int(h) for h in hsl_matches]
            hue_range = max(hues) - min(hues)
            if hue_range < 10:
                self.warnings.append(f"[Color] {filename}: Monochromatic palette detected (hue variance: {hue_range}deg). Ensure adequate contrast.")

        # 4.4 Dark Mode Compliance
        # Check for pure black (#000000) or pure white (#FFFFFF) text (forbidden)
        if re.search(r'(?<![\w-])color:\s*#000(?:000)?\b', _CONTRAST_BLOCK.sub(' ', source), re.IGNORECASE):
            self.warnings.append(f"[Color] {filename}: Pure black (#000000) detected. Use #1a1a1a or darker grays for better dark mode.")
        if re.search(r'background(?:-color)?:\s*#fff(?:fff)?\b', content, re.IGNORECASE) and re.search(r'dark:', content):
            self.warnings.append(f"[Color] {filename}: Pure white background in dark mode context. Use slight off-white (#f9fafb) for reduced eye strain.")

        # 4.5 WCAG Contrast Pattern Check
        # Look for potential low-contrast combinations
        if _LIGHT_ON_LIGHT.search(content) or _DARK_ON_DARK.search(content):
            self.warnings.append(f"[Color] {filename}: Possible low-contrast combination detected. Verify WCAG AA (4.5:1 for text).")

        # 4.6 Color Psychology Context Check
        # Warn if blue used for food/restaurant context
        has_blue = bool(re.search(r'\b(?:bg|text|from)-blue', content)) or any(
            _is_blue_hex(digits) for digits in re.findall(r'#([0-9a-fA-F]{6})\b', content))
        # "menu" is left out: every navigation has one.
        has_food_context = bool(re.search(r'\b(?:restaurants?|food|cooking|recipes?|dish(?:es)?|meals?)\b', content, re.IGNORECASE))
        if has_blue and has_food_context:
            self.warnings.append(f"[Color] {filename}: Blue color in food context. Blue suppresses appetite; consider warm colors (red, orange, yellow).")

        # 4.7 HSL/OKLCH-Based Palette Detection
        # Check if the palette uses a color function that adjusts by hue/lightness (hsl, oklch, lab, color-mix...)
        if _COLOR_VARIABLE.search(content) and not _PALETTE_COLOR_FUNCTION.search(content):
            self.warnings.append(f"[Color] {filename}: Color variables without hsl()/oklch()/color-mix(). Consider HSL or OKLCH for easier palette adjustment (Hue, Saturation/Chroma, Lightness).")

        # --- 5. ANIMATION GUIDE ---

        # 5.1 Duration Appropriateness
        # Check for excessively long or short animations
        durations = re.findall(r'(?:duration|animation-duration|transition-duration):\s*([\d.]+)(s|ms)', content)
        for duration, unit in durations:
            if _float(duration) is None:
                continue
            duration_ms = float(duration) * (1000 if unit == 's' else 1)
            if duration_ms < 50:
                self.warnings.append(f"[Animation] {filename}: Very fast animation ({duration}{unit}). Minimum 50ms for visibility.")
            elif duration_ms > 1000 and 'transition' in content.lower():
                self.warnings.append(f"[Animation] {filename}: Long transition ({duration}{unit}). Transitions should be 100-300ms for responsiveness.")

        # 5.2 Easing Function Correctness
        # Check for incorrect easing patterns
        if _any(_ENTRY_EASE_IN, content):
            self.warnings.append(f"[Animation] {filename}: Entry animation with ease-in. Entry should use ease-out for snappy feel.")
        if _any(_EXIT_EASE_OUT, content):
            self.warnings.append(f"[Animation] {filename}: Exit animation with ease-out. Exit should use ease-in for natural feel.")

        # 5.3 Micro-interaction Feedback Patterns
        # Check for interactive elements without hover/focus states
        interactive_elements = len(re.findall(r'<button|<a\s+href|onClick|@click', content))
        has_hover_focus = bool(re.search(r'hover:|focus:|:hover|:focus', content))
        if interactive_elements > 2 and not has_hover_focus:
            self.warnings.append(f"[Animation] {filename}: Interactive elements without hover/focus states. Add micro-interactions for feedback.")

        # 5.4 Loading State Indicators
        # Check for loading patterns
        has_async = bool(re.search(r'async|await|fetch|axios|loading|isLoading', content))
        has_loading_indicator = bool(re.search(r'skeleton|spinner|progress|loading', content) or _ANIMATED_CIRCLE.search(content))
        if has_async and not has_loading_indicator:
            self.warnings.append(f"[Animation] {filename}: Async operations without loading indicator. Add skeleton or spinner for perceived performance.")

        # 5.5 Page Transition Patterns
        # Check for page/view transitions
        has_routing = bool(re.search(r'router|navigate|useHistory', content) or _LINK_TO.search(content))
        has_page_transition = bool(
            re.search(r'AnimatePresence|motion\.', content) or _any(_PAGE_TRANSITION, content) or _VIEW_TRANSITION.search(content)
        )
        if has_routing and not has_page_transition:
            self.warnings.append(f"[Animation] {filename}: Routing detected without page transitions. Consider fade/slide or View Transitions for context continuity.")

        # 5.6 Scroll Animation Performance
        # Only what the handler does counts: a class such as ``left-0`` next to it, a string literal
        # inside console/logger calls, or a state object with a ``top`` key, writes no layout property.
        # A log call is left as it is when it may hold code that writes: a template literal with a substitution
        # (``${el.style.top = y}``), or ``style`` or ``setProperty`` outside its strings.
        def _strip_log_strings(code: str) -> str:
            str_pat = r"`(?:\\[\s\S]|[^`\\])*`|\"(?:\\[\s\S]|[^\"\\])*\"|'(?:\\[\s\S]|[^'\\])*'"
            def _clean(match: re.Match[str]) -> str:
                body = match.group(0)
                if "${" in body:
                    return body
                stripped = re.sub(str_pat, '""', body)
                if re.search(r"\bstyle\b|setProperty", stripped):
                    return body
                return stripped
            return re.sub(r"\b(?:console|logger)\.\w+\s*\((?:[^()]|\([^()]*\))*\)", _clean, code)

        if any(_LAYOUT_WRITE.search(_strip_log_strings(handler)) for handler in scroll_handlers(source) + named_scroll_handlers(source)):
            self.issues.append(f"[Animation] {filename}: Scroll handler animating layout properties. Use transform/opacity for 60fps.")

        # --- 6. MOTION GRAPHICS ---

        # 6.1 Lottie Animation Checks
        has_lottie = bool(re.search(r'lottie|Lottie|@lottie-react', content))
        if has_lottie:
            # Check for reduced motion fallback
            if not _any(_LOTTIE_FALLBACK, content):
                self.warnings.append(f"[Motion] {filename}: Lottie animation without reduced-motion fallback. Add pause/stop for accessibility.")

        # 6.2 GSAP Memory Leak Risks
        # not useScrollTrigger, a hook of Material UI, nor an import and a registerPlugin(), which animate nothing
        has_gsap = bool(re.search(r'\b(?:gsap|ScrollTrigger)\b', _GSAP_SETUP.sub('', source)))
        # Only a component unmounts: a page that loads GSAP from a <script> has nothing to clean up.
        if has_gsap and os.path.splitext(filepath)[1].lower() in COMPONENT_EXTENSIONS:
            # The useGSAP() hook of @gsap/react reverts what it created when the component unmounts.
            has_gsap_cleanup = bool(re.search(r'\buseGSAP\b|\bkill\w*\(|\brevert\(', source) or _GSAP_EFFECT_CLEANUP.search(source))
            if not has_gsap_cleanup:
                self.issues.append(f"[Motion] {filename}: GSAP animation without cleanup (useGSAP, kill or revert). Memory leak risk on unmount.")

        # 6.3 SVG Animation Performance
        svg_animations = re.findall(r'<animate|<animateTransform|stroke-dasharray|stroke-dashoffset', content)
        if len(svg_animations) > 3:
            self.warnings.append(f"[Motion] {filename}: Multiple SVG animations detected. Ensure stroke-dashoffset is used sparingly for mobile performance.")

        # 6.4 3D Transform Performance
        has_3d_transform = bool(re.search(r'transform3d|perspective\(|rotate3d|translate3d', content))
        if has_3d_transform:
            # Check for perspective on parent
            has_perspective_parent = bool(re.search(r'perspective:\s*\d+px|perspective\s*\(', content))
            if not has_perspective_parent:
                self.warnings.append(f"[Motion] {filename}: 3D transform without perspective parent. Add perspective: 1000px for realistic depth.")

            # Warn about mobile performance
            self.warnings.append(f"[Motion] {filename}: 3D transforms detected. Test on mobile; can impact performance on low-end devices.")

        # 6.5 Particle Effect Warnings
        # Check for canvas/WebGL particle systems
        has_particles = bool(re.search(r'particle|Three\.js', content)) or _any(_CANVAS_PARTICLES, content)
        if has_particles:
            self.warnings.append(f"[Motion] {filename}: Particle effects detected. Ensure fallback or reduced-quality option for mobile devices.")

        # 6.6 Scroll-Driven Animation Performance
        # CSS timelines (animation-timeline: view()/scroll(), view-timeline, scroll-timeline) are not JS scroll code.
        # ``scroll.*progress`` counts only next to a JavaScript scroll handler: a ``.scroll-progress`` selector or copy is not code.
        js_scroll_source = _CSS_SCROLL_TIMELINE.sub('', written)
        # An IntersectionObserver is no scroll handler: it does not run on every frame.
        has_scroll_driven = bool(_JS_SCROLL_HANDLER.search(js_scroll_source) and _SCROLL_PROGRESS.search(js_scroll_source))
        if has_scroll_driven:
            # Check for throttling/debouncing
            has_throttle = bool(re.search(r'throttle|debounce|requestAnimationFrame', written))
            if not has_throttle:
                self.issues.append(f"[Motion] {filename}: Scroll-driven animation without throttling. Add requestAnimationFrame for 60fps.")

        # 6.7 Motion Decision Tree - Context Check
        # Check if animation serves purpose (not just decoration)
        total_animations = (
            len(re.findall(r'@keyframes|transition:|animate-', content)) +
            (1 if has_lottie else 0) +
            (1 if has_gsap else 0)
        )
        if total_animations > 5:
            # Check if animations are functional
            functional_animations = len(re.findall(r'hover:|focus:|disabled|loading|error|success', content))
            if functional_animations < total_animations / 2:
                self.warnings.append(f"[Motion] {filename}: Many animations ({total_animations}). Ensure majority serve functional purpose (feedback, guidance), not decoration.")

        # --- 7. ACCESSIBILITY ---
        if has_img_without_alt(source):
            self.issues.append(f"[Accessibility] {filename}: Missing img alt text")

    def _check_purple(self, filename: str, source: str) -> None:
        strong, pale = _purple_colors(source)
        if strong and not self.purple_allowed:
            self.issues.append(
                f"[Color] {filename}: PURPLE DETECTED ('{strong[0]}'). Off by default as a primary or accent color: use another"
                " accent or, when the brand is purple or the use is intended (a chart series), record its hex color in DESIGN.md.")
        elif strong:
            self.warnings.append(f"[Color] {filename}: Purple ('{strong[0]}'), which DESIGN.md allows. Keep to its tokens.")
        elif pale:
            self.warnings.append(f"[Color] {filename}: Pale purple tint ('{pale[0]}'). Keep purple out of the primary and accent colors unless DESIGN.md asks for it.")

    def audit_colors(self, filepath: str) -> None:
        """The colors of a Tailwind 3 theme (``primary: '#7c3aed'``): ``bg-primary`` does not say that it is purple."""
        try:
            text = read_text(Path(filepath))
        except OSError:
            return
        self.files_checked += 1
        self._check_purple(Path(os.path.relpath(filepath, self.root)).as_posix(), strip_comments(text))

    def audit_directory(self, directory: str, path_filter: Optional[PathFilter] = None,
                        paths: Optional[Sequence[Path]] = None) -> None:
        root = Path(directory).resolve()
        if path_filter is None:
            path_filter = PathFilter(directory, extra_dirs=SKIP_DIRS)
        walked = paths if paths is not None else path_filter.walk(root)
        for path in walked:
            if THEME_FILE.search(path.name):
                self.audit_colors(str(path))
            elif path.suffix.lower() in EXTENSIONS and not is_test_file(path.relative_to(root)) and (
                    path.suffix.lower() != '.js' or holds_jsx(path)):
                self.audit_file(str(path))

    def get_report(self):
        return {
            "files_checked": self.files_checked,
            "issues": self.issues,
            "warnings": self.warnings,
            "compliant": len(self.issues) == 0
        }

def _print_list(findings: Sequence[str], limit: int) -> None:
    for finding in findings[:limit]:
        print(f"  - {finding}")
    if len(findings) > limit:
        print(f"  ... and {len(findings) - limit} more (--json lists all of them)")


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Audit frontend sources against UX and design principles")
    parser.add_argument("project", nargs="?", default=".", help="Project directory or single file")
    parser.add_argument("--json", action="store_true", dest="as_json")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    path = args.project
    is_json = args.as_json
    not_read = None
    if not os.path.exists(path):
        print(json.dumps({"error": f"Path not found: {path}"}))
        return EXIT_USAGE

    if os.path.isfile(path):
        auditor = UXAuditor()
        auditor.purple_allowed = design_allows_purple(Path(path).resolve().parent)
        auditor.audit_file(path)
    else:
        root = Path(path).resolve()
        auditor = UXAuditor(root=str(root))
        auditor.purple_allowed = design_allows_purple(root)
        path_filter = path_filter_from_args(path, args, extra_dirs=SKIP_DIRS)
        all_paths = list(path_filter.walk(root))
        auditor.audit_directory(path, path_filter, paths=all_paths)
        not_read = views_not_read(root, path_filter, paths=all_paths)

    report = {**auditor.get_report(), "not_checked": [not_read] if not_read else []}
    if report["files_checked"] == 0:
        reason = f"no frontend source files found{'; ' + not_read if not_read else ''}"
        if is_json:  # --json prints only JSON: the verdict is a value on its own line, which the orchestrators read
            print(json.dumps({**report, "status": "skipped", "reason": reason, "verdict": f"SKIPPED ({reason})"}, indent=2))
        else:
            print(f"SKIPPED ({reason})")
        return EXIT_SKIPPED

    if is_json:
        print(json.dumps(report))
    else:
        # Use ASCII-safe output for Windows console compatibility
        print(f"\n[UX AUDIT] {report['files_checked']} files checked")
        if not_read:
            print(f"SKIPPED ({not_read})")
        print("-" * 50)
        if report['issues']:
            print(f"[!] ISSUES ({len(report['issues'])}):")
            _print_list(report['issues'], MAX_LISTED)
        if report['warnings']:
            print(f"[*] WARNINGS ({len(report['warnings'])}):")
            _print_list(report['warnings'], 15)
        status = "PASS" if report['compliant'] else "FAIL"
        print(f"STATUS: {status}")

    return EXIT_PASS if report['compliant'] else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
