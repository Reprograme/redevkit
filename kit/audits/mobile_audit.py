#!/usr/bin/env python3
"""
Mobile UX Audit Script - Full Mobile Design Coverage

Analyzes React Native / Flutter code for compliance with:

1. TOUCH PSYCHOLOGY (touch-psychology.md):
   - Touch Target Sizes (44pt iOS, 48dp Android, 44px WCAG)
   - Touch Target Spacing (8px minimum gap)
   - Thumb Zone Placement (primary CTAs at bottom)
   - Gesture Alternatives (visible buttons for swipe)
   - Haptic Feedback Patterns
   - Touch Feedback Timing (<50ms)
   - Touch Accessibility (motor impairment support)

2. MOBILE PERFORMANCE (mobile-performance.md):
   - ScrollView vs FlatList (CRITICAL)
   - React.memo for List Items (without React Compiler)
   - useCallback for renderItem (without React Compiler)
   - Stable keyExtractor (NOT index)
   - useNativeDriver for Animations
   - Memory Leak Prevention (each useEffect that subscribes returns a cleanup)
   - Console.log Detection
   - Inline Function Detection
   - Animation Performance (no layout properties)

3. MOBILE NAVIGATION (mobile-navigation.md):
   - Tab Bar Max Items (5)
   - Custom Back Handling
   - Deep Link Support
   - Navigation Structure

4. MOBILE TYPOGRAPHY (mobile-typography.md):
   - System Font Usage
   - Text Scaling (Dynamic Type) Turned Off
   - Line Height Written as a Ratio (React Native reads dp)
   - Font Size Limits

5. MOBILE COLOR SYSTEM (mobile-color-system.md):
   - Saturated Colors (OLED power)
   - Dark Mode Support
   - Contrast Ratios

6. PLATFORM iOS (platform-ios.md):
   - iOS Navigation Patterns
   - iOS Haptic Types

7. PLATFORM ANDROID (platform-android.md):
   - Android Navigation Patterns
   - Ripple Effects

8. MOBILE BACKEND (mobile-backend.md):
   - Secure Storage (NOT AsyncStorage)
   - Offline Handling
   - Push Notification Support
   - API Response Caching
"""

from __future__ import annotations

import argparse
import bisect
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional, Sequence

sys.dont_write_bytecode = True  # importing the shared helper must not leave __pycache__ behind
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_common import PathFilter, add_exclusion_arguments, is_test_file, path_filter_from_args  # noqa: E402
# JSX-aware opening tags, and strings, template literals and regex literals read as units.
from accessibility_checker import _balanced_tag_end, _tag_spans  # noqa: E402


EXIT_PASS, EXIT_FAIL, EXIT_USAGE, EXIT_SKIPPED = 0, 1, 2, 3
EXTENSIONS = {'.tsx', '.ts', '.jsx', '.js', '.dart'}
# A size property and a two-digit value below 48 (10-47), not the start of "100" or "30%".
SMALL_TARGET = re.compile(r'(?<![\w-])(width|height|size):\s*([1-3]\d|4[0-7])(?![\d.%])')
MIN_TARGET = 44  # below it the target fails; from it up to ANDROID_TARGET it is an Android warning
ANDROID_TARGET = 48

# The touch-target rule applies only to what can be touched (an icon, an avatar or a spacer may be small):
# React Native touchables and the styles they use or that are named for a control, and Flutter tap widgets
# with their own size, the SizedBox/Container that wraps them or the box that is their child (see flutter_targets).
RN_TOUCHABLE = 'Pressable|Touchable(?:Opacity|Highlight|WithoutFeedback|NativeFeedback)|IconButton'
RN_STYLE_REFERENCE = re.compile(r'\b(?:\w*[sS]tyles?|s)\.(\w+)')
RN_CONTROL_STYLE = re.compile(r'\b\w*(?:button|btn|touchable|pressable)(\w*)\s*:\s*\{((?:[^{}]|\{[^{}]*\})*)\}', re.IGNORECASE)
# A part inside a control, by the word after the control's name: buttonIcon, buttonDivider (not iconButton,
# which is the control, nor buttonWithIcon).
PRIMARY_ACTION_ID = re.compile(
    r'\b(?:testID|nativeID|id)\s*=\s*\{?\s*["\'`](?:[^"\'`]*(?:(?i:primary|submit|confirm)|CTA|Cta)|(?:[^"\'`]*[^A-Za-z"\'`])?cta(?![a-z]))')
CONTROL_PART = re.compile(r'(?!with).*(?:icon|image|logo|text|label|title|divider|spacer|separator|badge|spinner|loader'
                          r'|indicator|arrow|chevron)', re.IGNORECASE)
# Boxes that cannot be touched, unless they carry a handler (or spread props, which may hold one), and the
# wrappers that make their only child the target.
RN_BOX = r'(?:Animated\.)?View|SafeAreaView|ImageBackground|Image|Text'
RN_BOX_IS_TOUCHED = re.compile(r'\bon(?:Long)?Press|\bonTouch|Responder|\{\s*\.\.\.')
RN_WRAPPER = RN_TOUCHABLE + '|GestureDetector|TapGestureHandler'
_FLUTTER_TAP = (r'(?:IconButton|InkWell|InkResponse|GestureDetector|TextButton|ElevatedButton|OutlinedButton'
                r'|FilledButton|MaterialButton|CupertinoButton|FloatingActionButton)')
_DART_TOKEN = re.compile(r'[(\[{]|[)\]}]|,')
_DART_CALLEE = re.compile(r'\b([A-Z]\w*)(?:\.\w+)?\s*\Z')
_DART_LABEL = re.compile(r'\s*(\w+)\s*:')
_DART_WIDGET = re.compile(r'\s*(?:(?:const|new)\s+)?[A-Z]\w*(?:\.\w+)?\s*\(')
_DART_SIZE = re.compile(r'\s*([1-3]\d|4[0-7])(?:\.0+)?(?![\w.%])')  # also ``24.0``


def hit_slop(tag: str) -> Optional[tuple[float, float]]:
    """(width, height) that ``hitSlop`` adds to the target, (0, 0) without it, None when it cannot be read."""
    attribute = re.search(r'\bhitSlop\s*=\s*\{\s*', tag)
    if not attribute:
        return 0, 0
    number = re.compile(r'(\d+(?:\.\d+)?)\s*\}').match(tag, attribute.end())
    if number:
        return 2 * float(number.group(1)), 2 * float(number.group(1))
    rect = re.compile(r'\{([^{}]*)\}\s*\}').match(tag, attribute.end())
    if not rect:
        return None  # a constant
    sides = {}
    for part in filter(None, (part.strip() for part in rect.group(1).split(','))):
        side = re.fullmatch(r'(top|bottom|left|right|horizontal|vertical)\s*:\s*(\d+(?:\.\d+)?)', part)
        if not side:
            return None
        sides[side.group(1)] = float(side.group(2))
    return (sides.get('left', 0) + sides.get('right', 0) + 2 * sides.get('horizontal', 0),
            sides.get('top', 0) + sides.get('bottom', 0) + 2 * sides.get('vertical', 0))


def plain_box_styles(content: str) -> set[str]:
    """Styles that the file uses only on boxes that cannot be touched, whatever their name says.

    ``radioButton`` on the ``View`` of a row that is the ``Pressable``. A box right below a touchable that has no
    style and no ``hitSlop`` of its own is the target itself.
    """
    child = re.compile(r'\s*(?:\{\s*(?:\([^()]*\)|\w+)\s*=>\s*(?:\{\s*return\b\s*)?\(?\s*)?')  # or ({ pressed }) => (<View ...
    wrappers = set()  # where the child of such a touchable starts
    for _, name_end, end in _tag_spans(content, RN_WRAPPER):
        if not re.search(r'\bstyle\s*=|\bhitSlop\b', content[name_end:end]):
            wrappers.add(child.match(content, end).end())
    uses = {}  # style -> uses on a plain box
    for start, name_end, end in _tag_spans(content, RN_BOX):
        tag = content[name_end:end]
        if start not in wrappers and not RN_BOX_IS_TOUCHED.search(tag):
            for name in RN_STYLE_REFERENCE.findall(tag):
                uses[name] = uses.get(name, 0) + 1
    from collections import Counter
    everywhere = Counter(RN_STYLE_REFERENCE.findall(content))
    return {name for name, count in uses.items() if count == everywhere[name]}


def _dart_calls(code: str) -> dict[int, tuple[str, dict[str, tuple[int, int]]]]:
    """Open parenthesis -> (widget, {named argument: (start, start of its value)}) of each call of the masked ``code``.

    Read once with a stack, so that ``onTap: () { ... }`` and ``padding: EdgeInsets.all(8)`` end no argument list.
    """
    calls, opened = {}, []
    for token in _DART_TOKEN.finditer(code):
        kind, start = token.group(), token.start()
        if kind in '([{':
            callee = _DART_CALLEE.search(code, max(0, start - 80), start) if kind == '(' else None
            opened.append([start, callee.group(1) if callee else '', token.end(), {}])
            continue
        if not opened:
            continue
        position, name, argument, named = opened[-1]
        label = _DART_LABEL.match(code, argument, start) if name else None
        if label:
            named[label.group(1)] = (label.start(1), label.end())
        opened[-1][2] = token.end()
        if kind != ',':
            opened.pop()
            if name:
                calls[position] = (name, named)
    return calls


def flutter_targets(content: str) -> list[tuple[int, int]]:
    """(position, size) of each width, height or size below 48 that is written on a tap widget, on the box that wraps it
    or, for a GestureDetector or an InkWell, on the box that is its child."""
    if not re.search(r'\b' + _FLUTTER_TAP + r'(?:\.\w+)?\(', content):
        return []
    code, found = mask_source(content), {}
    calls = _dart_calls(code)

    def sizes(named: dict[str, tuple[int, int]]) -> None:
        seen = set()  # a 32 by 32 box is one small target
        for name in ('width', 'height', 'size'):
            size = _DART_SIZE.match(code, named[name][1]) if name in named else None
            if size and size.group(1) not in seen:
                seen.add(size.group(1))
                found[named[name][0]] = int(size.group(1))

    for name, named in calls.values():
        widget = _DART_WIDGET.match(code, named['child'][1]) if 'child' in named else None
        child, inside = calls.get(widget.end() - 1, ('', {})) if widget else ('', {})
        if re.fullmatch(_FLUTTER_TAP, name):
            sizes(named)
            if name in ('InkWell', 'InkResponse', 'GestureDetector') and child in ('SizedBox', 'Container'):
                sizes(inside)
        elif name in ('SizedBox', 'Container', 'ConstrainedBox') and re.fullmatch(_FLUTTER_TAP, child):
            sizes(named)
    return sorted(found.items())


def small_touch_targets(content: str, minimum: int = MIN_TARGET) -> list[str]:
    """Sizes (from 10 up to ``minimum``) set on a touchable widget or on a style a touchable uses; never on any other box.

    ``hitSlop`` counts as part of the target (24 with ``hitSlop={12}`` is 48).
    """
    found = {}  # position -> size, so a style reached twice is counted once
    used_styles = set()  # styles judged with the touchable that uses them, not by their name

    def judge(start: int, text: str, slop: Optional[tuple[float, float]] = (0, 0)) -> None:
        if slop is None:
            return
        # ``shadowOffset: { width: 0, height: 12 }`` is not the size of the target
        text = re.sub(r'\b(?:shadowOffset|textShadowOffset)\s*:\s*\{[^{}]*\}', lambda part: ' ' * len(part.group()), text)
        seen = set()  # a 32 by 32 box is one small target, not two
        for match in SMALL_TARGET.finditer(text):
            size = int(match.group(2))
            extra = {'width': slop[0], 'height': slop[1]}.get(match.group(1), min(slop))
            box = (text.rfind('{', 0, match.start()), text.rfind('}', 0, match.start()), size + extra)
            if size + extra < minimum and box not in seen:
                seen.add(box)
                found.setdefault(start + match.start(), f'{size}px + hitSlop = {size + extra:g}' if extra else str(size))

    for _, name_end, end in _tag_spans(content, RN_TOUCHABLE):
        tag = content[name_end:end]
        slop = hit_slop(tag)
        judge(name_end, tag, slop)
        for name in set(RN_STYLE_REFERENCE.findall(tag)):
            for style in re.finditer(rf'\b{re.escape(name)}\s*:\s*\{{((?:[^{{}}]|\{{[^{{}}]*\}})*)\}}', content):
                used_styles.add(style.start(1))
                judge(style.start(1), style.group(1), slop)
    boxes = plain_box_styles(content)
    for match in RN_CONTROL_STYLE.finditer(content):
        if (match.start(2) not in used_styles and not CONTROL_PART.match(match.group(1))
                and match.group().split(':')[0].strip() not in boxes):
            judge(match.start(2), match.group(2))
    for start, size in flutter_targets(content):
        if size < minimum:
            found.setdefault(start, str(size))
    return [size for _, size in sorted(found.items())]


# --- Reading code: comments, strings and balanced parentheses ---

# The third part is a regex literal with what stands before it (``.replace(/}/g``): the braces, parentheses and
# quotes in it are not code.
_COMMENT_OR_STRING = re.compile(
    r"(?<!:)//[^\n]*|/\*.*?(?:\*/|\Z)"
    r"|(?:(?<=[(,=:?!&|\[{;])|(?<==>)|(?<=\breturn))[ \t]*/(?![*/])(?:[^\\/\[\n]|\\.|\[(?:[^\]\\\n]|\\.){0,200}\]){1,300}/"
    r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`", re.DOTALL)


def mask_source(content: str, strings: bool = True) -> str:
    """``content`` with its comments, and its string and regex literals unless ``strings`` is False, blanked.

    The length and the line breaks stay, so a position is the same in both texts.
    """
    out, index, templates = [], 0, True
    while True:
        match = _COMMENT_OR_STRING.search(content, index)
        if not match:
            return ''.join(out) + content[index:]
        end = match.end()
        text = match.group()
        if text == '`':
            end = _balanced_tag_end(content, match.start(), '`') if templates else -1
            if end == -1:  # not a template literal (an odd backtick in JSX text), and no later one closes either
                templates, end = False, match.end()
            text = content[match.start():end]
        out.append(content[index:match.start()])
        out.append(re.sub(r'[^\n]', ' ', text) if strings or text.startswith(('//', '/*')) else text)
        index = end


def _closing_parenthesis(code: str, start: int) -> int:
    """Index of the ``)`` that closes the call whose arguments start at ``start`` (masked code)."""
    depth = 1
    for match in re.compile(r'[()]').finditer(code, start):
        depth += 1 if match.group() == '(' else -1
        if depth == 0:
            return match.start()
    return len(code)


def _parenthesis_pairs(code: str) -> 'dict[int, int]':
    """Index of the ``)`` of each ``(`` that is closed (masked code), read once for all of them."""
    pairs, opened = {}, []
    for match in re.finditer(r'[()]', code):
        if match.group() == '(':
            opened.append(match.start())
        elif opened:
            pairs[opened.pop()] = match.start()
    return pairs


# --- The Animated API of React Native ---

# What an import or a require binds (group 1 or 2) and its package. A statement ends where the next one starts:
# without that, each ``import`` with no ``from`` is read to the end of the file, in quadratic time.
_BINDING = (r'\bimport\s+((?:(?!\bimport\b)[^;\'"])*?)\bfrom\s*[\'"]{0}[\'"]'
            r'|\b(?:const|let|var)\s+((?:(?!\b(?:const|let|var)\b)[^=;])*?)=\s*require\(\s*[\'"]{0}[\'"]')


def uses_react_native_animated(source: str, code: str) -> bool:
    """True when the file uses ``Animated`` of React Native, the one that takes ``useNativeDriver``.

    ``import Animated from 'react-native-reanimated'`` is another library, which has no such option.
    (``source``: no comments, ``code``: no comments or strings.)
    """
    def bound(package: str) -> str:
        return ' '.join(''.join(groups) for groups in re.findall(_BINDING.format(package), source))

    names = re.findall(r'\bAnimated\s*(?:\bas\b|:)\s*([\w$]+)', bound('react-native'))
    if not re.search(r'\bAnimated\b', bound('react-native-reanimated')):
        names.append('Animated')
    return bool(names) and bool(re.search(rf'(?<![\w$])(?:{"|".join(map(re.escape, names))})\s*\.', code))


# --- Effects that subscribe and return no cleanup ---

_SUBSCRIPTION = re.compile(r'\b(?:addEventListener|addListener|subscribe)\s*(?:<[^<>()]*>\s*)?(?:\?\.\s*)?\(')
_EFFECT_SETUP = re.compile(r'\s*(async\b\s*)?(?:\([^()]*\)\s*(?:=>|(:))|function\b[^(]*\([^()]*\)\s*(?::[^{]+)?(?=\{))\s*')
# What React does not call on unmount: no value, a constant, and the subscription object of the React Native
# modules (its cleanup is ``() => subscription.remove()``) or the undefined of the DOM call.
_NOT_A_CLEANUP = re.compile(
    r'[ \t]*(?:[;}\n]|$)|[\s(]*(?:(?:undefined|null|true|false|void)\b'
    r'|(?:AppState|BackHandler|Linking|Dimensions|Keyboard|AccessibilityInfo|window|document|globalThis)\s*\.\s*addEventListener\b'
    r'|(?:Keyboard|DeviceEventEmitter)\s*\.\s*addListener\b)')
_CONTROL_KEYWORDS = {'if', 'for', 'await', 'while', 'switch', 'catch', 'with'}


def _opens_function(code: str, brace: int, parenthesis: int) -> bool:
    """True when the ``{`` at ``brace`` opens a function body; ``parenthesis`` is the last ``(`` that was closed."""
    before = code[max(0, brace - 200):brace].rstrip()
    if before.endswith('=>'):
        return True
    if not re.search(r'\)(?:\s*:\s*[\w$][\w$.<>\[\]|, ]*)?$', before):
        return False  # else, try, an object literal
    word = re.search(r'[\w$]*$', code[max(0, parenthesis - 50):parenthesis].rstrip())
    return word.group() not in _CONTROL_KEYWORDS


def _after_return_type(code: str, start: int) -> int:
    """Index of the body of an arrow function whose return type starts at ``start``, -1 when it cannot be told.

    The type may hold arrows itself: ``(): (() => void) => {``, ``(): void | (() => void) => {``. The arrow of the
    function is outside the parentheses of the type and comes before a ``{``; a body without braces is found
    only after a type that has no arrow outside parentheses.
    """
    depth, arrows = 0, []
    for token in re.compile(r'[(\[{]|[)\]}]|=>\s*').finditer(code, start):
        if token.group()[0] in '([{':
            depth += 1
        elif token.group()[0] in ')]}':
            depth -= 1
        elif depth == 0:
            if code.startswith('{', token.end()):
                return token.end()
            arrows.append(token.end())
    return arrows[0] if len(arrows) == 1 else -1


def _returns_cleanup(setup: str) -> bool:
    """True when the effect (its masked arguments) returns a value React can call on unmount.

    Only a ``return`` of the effect itself counts, inside an ``if`` or not: ``return;`` is an early exit and
    a ``return`` of a nested callback belongs to that callback.
    """
    match = _EFFECT_SETUP.match(setup)
    if not match:
        return True  # a function defined elsewhere: cannot tell
    if match.group(1):
        return False  # an async effect returns a promise
    start = _after_return_type(setup, match.end()) if match.group(2) else match.end()
    if start == -1:
        return True
    body = setup[start:]
    if not body.startswith('{'):
        return not _NOT_A_CLEANUP.match(body)
    nested, parentheses, closed = [], [], 0  # nested: one entry per open brace, True when it opens a function
    for token in re.finditer(r'[{}()]|\breturn\b', body):
        text = token.group()
        if text == '(':
            parentheses.append(token.start())
        elif text == ')':
            closed = parentheses.pop() if parentheses else 0
        elif text == '{':
            nested.append(bool(nested) and _opens_function(body, token.start(), closed))
        elif text == '}':
            nested.pop()
            if not nested:
                break
        elif not any(nested) and not _NOT_A_CLEANUP.match(body, token.end()):
            return True
    return False


def has_leaking_effect(code: str) -> bool:
    """True when a ``useEffect`` of the masked ``code`` subscribes and returns no cleanup."""
    pairs = None
    for effect in re.finditer(r'\buse(?:Layout)?Effect\s*\(|\buseFocusEffect\s*\(\s*(?:React\s*\.\s*)?useCallback\s*\(', code):
        if pairs is None:
            pairs = _parenthesis_pairs(code)
        setup = code[effect.end():pairs.get(effect.end() - 1, len(code))]
        if _SUBSCRIPTION.search(setup):
            if not _returns_cleanup(setup):
                return True
        elif effect.end() - 1 not in pairs:
            return False  # never closed: it held the rest of the file, so no later effect subscribes either
    return False


def without_ios_values(source: str, code: str) -> str:
    """``source`` with what a ``Platform.select({ ios: {...}, android: {...} })`` gives to iOS blanked (``code``: masked)."""
    end = 0
    for select in re.finditer(r'\bPlatform\s*\.\s*select\s*(?:<[^<>()]*>\s*)?\(', code):
        if select.start() < end:
            continue  # inside the previous one
        end = _closing_parenthesis(code, select.end())
        ios = re.compile(r'\bios\s*:\s*(?=\{)').search(code, select.end(), end)
        close = _balanced_tag_end(code, ios.end(), '}') if ios else -1
        if close != -1:
            source = source[:ios.end()] + re.sub(r'[^\n]', ' ', source[ios.end():close]) + source[close:]
    return source


# --- Lists: the index as a key, and .map() that renders ---

# The head of a function with an index parameter: ``(item, i) =>``, ``({ id }: Item, i: number): string =>``,
# ``function (item, i)``. Group 1 is the name of the parameter.
_INDEXED_FUNCTION = (
    r'(?:function\b\s*[\w$]*\s*)?\(\s*(?:\{[^{}]*\}|\[[^\[\]]*\]|[\w$]+)\s*(?::(?:[^,()<>{}]|<[^()<>]*>|\{[^{}]*\})+)?,'
    r'\s*([\w$]+)\s*(?::\s*number\s*)?(?:,[^()]*)?\)\s*(?::\s*[\w$]+\s*)?(?:=>)?')
_INDEXED_MAP = re.compile(r'\.\s*(?:map|flatMap)\s*\(\s*' + _INDEXED_FUNCTION)
# The index and nothing of the item: ``i``, ``String(i)``, ``i.toString()``, ``'row' + i``, `` `row-${i}` ``.
_INDEX_ALONE = (r'(?:String\(\s*{0}\s*\)|(?:{1}\s*\+\s*)?{0}(?:\s*\.\s*toString\(\s*\))?(?:\s*\+\s*{1})?'
                r'|`[^`$]*\$\{{\s*{0}(?:\.toString\(\s*\))?\s*\}}[^`$]*`)').format(r'([\w$]+)', r'(?:\'[^\'\n]*\'|"[^"\n]*")')
_KEY_ALONE = re.compile(r'\bkey\s*=\s*\{\s*' + _INDEX_ALONE + r'\s*\}')
_RETURNS_ALONE = re.compile(r'\s*(?:\{\s*return\b\s*)?(?:\(\s*)?' + _INDEX_ALONE + r'(?!\s*[.+?|&(\[])(?=\s*[;,)}]|[ \t]*(?:[\r\n]|\Z))')
# ``[...Array(3)].map``, ``Array.from({ length: 3 }).map``: placeholders, with no data to take a key from.
_PLACEHOLDERS = re.compile(r'\bArray\s*(?:\(|\.\s*from\s*\(\s*\{\s*length\b)[^().]*\)\s*(?:\.\s*fill\s*\([^()]*\)\s*)?(?:\]\s*)?\??\Z')


def index_parameter_as_key(source: str, code: str) -> bool:
    """True when the index parameter of a ``.map()`` or of a ``keyExtractor``, whatever its name, is the whole key.

    A key that also holds something of the item (``${item.id}-${i}``) passes. (``source``: no comments,
    ``code``: no comments or strings.)
    """
    keys = [(match.start(), ''.join(filter(None, match.groups()))) for match in _KEY_ALONE.finditer(source)]
    names = {name for _, name in keys}
    for match in _INDEXED_MAP.finditer(code):
        if match.group(1) in names and not _PLACEHOLDERS.search(code, max(0, match.start() - 100), match.start()):
            end = _closing_parenthesis(code, match.end())
            if any(match.end() <= start < end and name == match.group(1) for start, name in keys):
                return True
    extractors = '|'.join(sorted({'keyExtractor', *map(re.escape, re.findall(r'\bkeyExtractor\s*=\s*\{\s*(?:this\.)?([\w$]+)\s*\}', code))}))
    extractor = (rf'(?:\bkeyExtractor\s*(?:=\s*\{{|:)\s*|(?<![\w$.])(?:{extractors})\s*(?::[^=\n]+)?=\s*(?:(?:React\s*\.\s*)?useCallback\s*\(\s*)?'
                 rf'|\bfunction\s+(?:{extractors})\s*(?=\())')
    for match in re.finditer(extractor + _INDEXED_FUNCTION, code):
        returned = _RETURNS_ALONE.match(source, match.end())
        if returned and match.group(1) in returned.groups():
            return True
    return False


_JSX_TAG = re.compile(r'(?<![\w$])<(?:[A-Za-z]|>)')
_MAP_OR_BRACKET = re.compile(r'\.map\(|[(){}\[\]]')
_NOT_A_CALL = re.compile(r'(?:^|[^\w$)\]]|(?<![\w$.])(?:return|case|in|of))\s*\Z')  # what stands before a "(" that only groups


_LITERAL_LIST = re.compile(r'\bconst\s+([A-Za-z_$][\w$]*)\s*(?::[^=;]{1,200})?=\s*\[')
_CHANGED_LIST = re.compile(r'(?<![\w$.])([A-Za-z_$][\w$]*)\s*(?:\.\s*(?:push|unshift|splice)\s*\(|\[[^\[\]\n]{0,80}\]\s*=(?!=))')
# Where a name is given again: the parameters of a function, ``const { items } = props``, ``const [items] = useState()``.
_OTHER_NAMES = re.compile(
    r'\bfunction\b[^(){};]{0,80}\(([^()]{0,600})\)|\(([^()]{0,600})\)\s*(?::[^={}();]{0,100})?=>|\b(?:const|let|var)\s*[{\[]([^=;]{0,600})[}\]]\s*=')


def _literal_lists(source: str) -> set[str]:
    """The names of the arrays written in the file, without a spread or a call: a few tabs, not a list that grows.

    Not an empty one, one that the code fills later, nor a name that is also a parameter or a prop in the file."""
    code, names = mask_source(source), set()
    found = list(_LITERAL_LIST.finditer(code))
    ends = _array_ends(code) if found else {}
    for match in found:
        end = ends.get(match.end() - 1, -1)
        if end != -1 and code[match.end():end - 1].strip() + source[match.end():end - 1].strip() and '...' not in code[match.end():end] and re.match(r'\s*(?:as\s+const\s*)?(?:;|\n|\Z)', code[end:end + 40]):
            names.add(match.group(1))
    if names:
        names -= set(_CHANGED_LIST.findall(code))
        for groups in _OTHER_NAMES.findall(code):
            names -= set(re.findall(r'[A-Za-z_$][\w$]*', ''.join(groups)))
    return names


def _array_ends(code: str) -> dict[int, int]:
    """Where the bracket that closes each "[" ends."""
    opened, ends = [], {}
    for token in re.finditer(r'[\[\]]', code):
        if token.group() == '[':
            opened.append(token.start())
        elif opened:
            ends[opened.pop()] = token.end()
    return ends


def _is_short_list(code: str, position: int, literals: set[str]) -> bool:
    """True when the ``.map(`` at ``position`` reads an array that the file writes in full, or placeholders (``Array(3)``)."""
    before = code[max(0, position - 400):position].rstrip().rstrip('?')
    name = re.search(r'(?<![\w$.])([A-Za-z_$][\w$]*)\Z', before)
    if name:
        return name.group(1) in literals
    if _PLACEHOLDERS.search(before):
        return True
    if not before.endswith(']'):
        return False
    depth = 0
    for index in range(len(before) - 1, -1, -1):
        depth += {']': 1, '[': -1}.get(before[index], 0)
        if not depth:
            return '...' not in before[index:] and not re.search(r'[\w$)\]]\s*\Z', before[:index])
    return False


def _rendering_maps(text: str, literals: set[str] = frozenset()) -> list[int]:
    """Where the ``.map()`` calls start whose result is shown: a child in the JSX, or one that returns a tag.

    ``Math.max(...xs.map(f))`` and ``xs.map(f).join(', ')`` are values.
    """
    code, found = mask_source(text), []
    opened: list[tuple[str, int, bool]] = []  # the open brackets: kind, end of the token, "is a child" (of a .map())
    for token in _MAP_OR_BRACKET.finditer(code):
        kind = token.group()
        if kind == '.map(':
            outer = next((entry[0] for entry in reversed(opened[-50:]) if entry[0] not in ('group', '[')), '')
            if _is_short_list(code, token.start(), literals):
                opened.append(('call', token.end(), False))
                continue
            opened.append((kind, token.end(), outer not in ('call', '.map(')))
        elif kind == '(':
            opened.append(('group' if _NOT_A_CALL.search(code, max(0, token.start() - 30), token.start()) else 'call', token.end(), False))
        elif kind in '{[':
            opened.append((kind, token.end(), False))
        else:
            kinds = {')': ('.map(', 'group', 'call'), '}': ('{',), ']': ('[',)}[kind]
            back = next((i for i, entry in enumerate(reversed(opened[-50:]), 1) if entry[0] in kinds), 0)
            if not back:
                continue  # closes nothing: a ")" of the text
            closed, start, child = opened[-back]
            del opened[-back:]
            if closed == '.map(' and not re.match(r'\s*\??\.\s*join\(', code[token.end():token.end() + 40]) and (
                    child or _JSX_TAG.search(code, start, token.start())):
                found.append(start)
    return found + [start for kind, start, child in opened if kind == '.map(' and child]


_SV_OPEN = re.compile(r'<ScrollView\b')
_SV_CLOSE = re.compile(r'</ScrollView\s*>')


def _map_after_scrollview_on_its_line(source: str) -> bool:
    """True when a line has ``ScrollView`` and, after it, ``.map(``: a search for ``ScrollView.*\\.map\\(``, without
    reading the rest of a long line again for each ``ScrollView`` on it."""
    position = 0
    while True:
        name = source.find('ScrollView', position)
        if name == -1:
            return False
        end = source.find('\n', name)
        if end == -1:
            end = len(source)
        if source.find('.map(', name, end) != -1:
            return True
        position = end


def maps_inside_scrollview(source: str) -> bool:
    """True when a ``.map()`` renders inside a ``<ScrollView>``; one in an event handler (``onPress={...}``) or in the
    value of a prop without JSX (``data={xs.map(f)}``) does not."""
    def without_values(text: str) -> str:
        out, index, unbalanced = [], 0, 0
        for prop in re.finditer(r'(?<![\w$.-])[A-Za-z][\w-]*\s*=\s*\{', text):
            if prop.start() < index:
                continue  # inside the previous one
            end = _balanced_tag_end(text, prop.end() - 1, '}')
            if end == -1:
                unbalanced += 1
                if unbalanced == 20:
                    break  # a broken file: each one is read to its end
                continue
            if re.match(r'on[A-Z]', prop.group()) or not _JSX_TAG.search(text, prop.end(), end):
                out.append(text[index:prop.start()])
                index = end
        return ''.join(out) + text[index:]

    literals = _literal_lists(source)
    # Linear scan for <ScrollView>...</ScrollView> pairs (avoids O(n^2) DOTALL regex on unclosed tags).
    pos = 0
    while True:
        opened = _SV_OPEN.search(source, pos)
        if opened is None:
            break
        closed = _SV_CLOSE.search(source, opened.end())
        if closed is None:
            break
        element = source[opened.start():closed.end()]
        if '.map(' in element and _rendering_maps(without_values(element), literals):
            return True
        pos = closed.end()
    if not _map_after_scrollview_on_its_line(source):
        return False
    text = without_values(source)
    maps = _rendering_maps(text, literals)
    names = [found.start() for found in re.finditer('ScrollView', text)] if maps else []
    if not names:
        return False
    breaks = [found.start() for found in re.finditer('\n', text)]
    for start in maps:  # 'ScrollView' between the start of the line and the .map()
        at = bisect.bisect_left(breaks, start)
        first = bisect.bisect_left(names, breaks[at - 1] + 1 if at else 0)
        if first < len(names) and names[first] + len('ScrollView') <= start:
            return True
    return False


# --- Tokens written to AsyncStorage ---

# ``expo-sqlite/kv-store`` is the replacement of AsyncStorage that Expo ships: not encrypted either.
_ASYNC_STORAGE_IMPORT = re.compile(
    r'\bimport\s+(\w+)(?:(?!\bimport\b)[^;\'"])*?\bfrom\s*[\'"](?:@react-native-async-storage/async-storage|expo-sqlite/kv-store)[\'"]')
_IMPORT = re.compile(r'^[ \t]*import\b(?:(?!\bimport\b)[^;\'"])*?\bfrom\s*[\'"][^\'"\n]*[\'"]', re.MULTILINE)
_TOKEN = re.compile(r'token(?!i[sz](?:e|ing|ation))|jwt', re.IGNORECASE)  # not a tokenizer
# Tokens that are no credential: the address of a device for push messages, the design tokens of a theme.
_OTHER_TOKEN = re.compile(
    r'(?:push(?:[ _-]?notifications?)?|device|fcm|apns?|registration|notifications?|design|theme|colou?rs?|spacing)[ _-]?tokens?'
    r'|\btokens\s*\.\s*(?:dark|light|colou?rs?|spacing|theme|fonts?|typography|radi(?:us|i)|sizes?|shadows?)\b'
    r'|\btheme(?:(?!token)[^\n]){0,100}\btokens\b', re.IGNORECASE)
_AUTH_TOKEN = re.compile(r'token\b|jwt|(?:auth|access|refresh|session)_?tokens\b', re.IGNORECASE)
# A written value that is ciphertext (``encryptedToken``, ``await aes.encrypt(token)``), with the key or the
# property it goes to. Group 1 is the name that says so.
_CIPHERTEXT = re.compile(
    r'(?:(?:\A|(?<=\[))[^,()\[\]{}]*,\s*|(?<![\w$.])[\w$]+\s*:\s*|(?<![\w$.]))(?:(?:await\s+|JSON\.stringify\(\s*|String\(\s*))*'
    r'(?:[\w$]+\s*\??\.\s*)*([\w$]*(?:encrypt|cipher)[\w$]*)', re.IGNORECASE)
_NOT_CIPHERTEXT = re.compile(r'(?:un|non|not|is|to|should)_?encrypt|de_?cipher|key$', re.IGNORECASE)
_AFTER_CIPHERTEXT = re.compile(r'(?:\s*\.\s*\w+\s*\([^()]*\))*[\s)!]*(?=[,\]}]|\Z)')
_SECURE_STORE_CALL = re.compile(r'\b\w*(?:SecureStore|Keychain|EncryptedStorage)\w*\s*\.\s*\w+\s*\(')


def _without_ciphertext(source: str, code: str) -> str:
    """The arguments of a write (``source``; ``code`` without strings) with the entries that write ciphertext blanked."""
    position = 0
    for match in _CIPHERTEXT.finditer(code):
        if match.start() < position or _NOT_CIPHERTEXT.search(match.group(1)):
            continue
        call = re.compile(r'\s*\(').match(code, match.end())
        after = _AFTER_CIPHERTEXT.match(code, _closing_parenthesis(code, call.end()) + 1 if call else match.end())
        if after:  # nothing else is written with it (``ok ? encrypt(token) : token``)
            position = after.end()
            source = source[:match.start()] + ' ' * (position - match.start()) + source[position:]
    return source


def stores_token_in_async_storage(source: str, code: str) -> bool:
    """True when a token goes to AsyncStorage (``source``: no comments, ``code``: no comments or strings).

    Judged by what is written (``setItem("token", jwt)``, a key constant that holds "auth_token"), or by a
    store that persists through AsyncStorage in a file that handles auth tokens. The word "token" anywhere
    else (a theme's design tokens) says nothing, nor does the token of a device for push messages.
    A secure store used in the same file does not clear a token that goes to AsyncStorage; ciphertext may go there.
    """
    def is_credential(text: str) -> bool:
        return _TOKEN.search(_OTHER_TOKEN.sub('', text)) is not None

    names = '|'.join(sorted({'AsyncStorage', *_ASYNC_STORAGE_IMPORT.findall(source)}))
    write = rf'\b(?:{names})\s*\.\s*(?:setItem(?:Sync|Async)?|mergeItem|multiSet|multiMerge|setMany)\s*\(|\buseAsyncStorage\s*\('
    end = 0
    for call in re.finditer(write, code):
        if call.start() < end:
            continue  # among the arguments of the previous call, already read
        end = _closing_parenthesis(code, call.end())
        written = _without_ciphertext(source[call.end():end], code[call.end():end])
        key = re.match(r'\s*([\'"`])([^\'"`\n]*)\1\s*,', written)
        if key and _OTHER_TOKEN.search(key.group(2)):  # ``setItem('themeTokens', JSON.stringify(tokens))``: the same ones
            written = re.sub(r'(?<![\w$.])tokens(?![\w$])', '', written)
        if is_credential(written):
            return True
        for member, name in set(re.findall(r'(\.\s*)?\b([A-Za-z_$][\w$]*)', written)):
            declared = (rf'(?<![\w$]){re.escape(name)}\s*:\s*' if member
                        else rf'\b(?:const|let|var)\s+{re.escape(name)}\s*(?::[^=\n]+)?=\s*')
            if any(is_credential(value) for value in re.findall(declared + r'[\'"`]([^\'"`\n]*)', source)):
                return True
    persisted = re.search(rf'\b(?:storage|getStorage)\s*:\s*[^,;]{{0,80}}?\b(?:{names})\b(?!\s*\.)', code)
    if not persisted:
        return False
    if _SECURE_STORE_CALL.search(code):
        # The tokens of the file may be the ones of the secure store: judge the call that creates the persisted store.
        opened = []
        for match in re.compile(r'[()]').finditer(code, 0, persisted.start()):
            if match.group() == '(':
                opened.append(match.end())
            elif opened:
                opened.pop()
        if opened:
            source = source[opened[0]:_closing_parenthesis(code, opened[0])]
    return bool(_AUTH_TOKEN.search(_OTHER_TOKEN.sub('', _IMPORT.sub('', source))))


def stores_token_in_shared_preferences(source: str, code: str) -> bool:
    """Flutter: ``prefs.setString('auth_token', token)``, also in a file that only receives ``prefs``."""
    if re.search(r'encrypted_?shared_?preferences', source, re.IGNORECASE):
        return False
    known = re.search(r'SharedPreferences|shared_preferences', source) is not None
    for call in re.finditer(r'(?P<receiver>\b\w*)\s*(?:\(\s*\)\s*)?[!?]?\.\s*setString(?:List)?\s*\(', code):
        if not known and not re.search(r'pref(?:s|erences)?\Z', call.group('receiver'), re.IGNORECASE):
            continue
        end = _closing_parenthesis(code, call.end())
        key = re.match(r"""\s*(?:'([^']*)'|"([^"]*)")""", source[call.end():end])
        name = (key.group(1) or key.group(2) or '') if key else ''
        if _OTHER_TOKEN.search(name) and not _TOKEN.search(_OTHER_TOKEN.sub('', name)):
            continue  # setString('push_token', token): the key says which token it is
        written = _without_ciphertext(source[call.end():end], code[call.end():end])
        if _TOKEN.search(_OTHER_TOKEN.sub('', written)):
            return True
    return False


def _float(value: str) -> Optional[float]:
    try:
        return float(value)
    except ValueError:
        return None


def utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass

# What makes a file mobile: an import of React Native (or of a package made for it, as those of Expo) or of Flutter, not
# the word. A local file (``../react-native-compat``), the plugin of a build tool (``vite-plugin-react-native-web``), the
# configuration of Expo, its SDK for servers and the HTML page of its web build (``expo-router/html``) do not.
REACT_NATIVE_IMPORT = re.compile(
    r'(?:\bfrom|\bimport|\brequire\s*\(|\bimport\s*\()\s*[\'"]'
    r'(?:(?:@[\w.-]+/)?(?:(?!plugin|config|preset)[^\'"\n/~#])*react-native|@react-navigation/'
    r'|expo(?:-(?!server|build-properties|module-scripts)[\w-]+)?(?=[/\'"])(?!/(?:config|metro-config|html)\b)|@expo/(?:vector-icons|ui)\b)|React\.Native')
FLUTTER_SOURCE = re.compile(r'import\s+[\'"]package:(?:flutter|shared_preferences)|MaterialApp|Widget\.build')
_PREFERENCES = re.compile(r'SharedPreferences|shared_preferences|pref(?:s|erences)?\b', re.IGNORECASE)


def is_flutter_source(content: str, filepath: str) -> bool:
    """Also a Dart file that writes to SharedPreferences and imports neither package: it receives the instance from another file."""
    return FLUTTER_SOURCE.search(content) is not None or (
        filepath.lower().endswith('.dart') and re.search(r'\bsetString(?:List)?\s*\(', content) is not None
        and _PREFERENCES.search(content) is not None)


# "System" is the platform's own font in React Native.
CUSTOM_FONT = re.compile(r'fontFamily:\s*["\'](?!System["\'])[^"\']+')

# Mobile-specific directories (native projects), on top of the shared exclusion defaults.
SKIP_DIRS = {"ios", "android"}

class MobileAuditor:
    def __init__(self, root: Optional[str] = None):
        self.root = root  # findings name the path relative to it (many files share a name)
        self.issues = []
        self.warnings = []
        self.files_checked = 0
        self.mobile_files = 0

    def audit_file(self, filepath: str) -> None:
        try:
            with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read()
        except OSError:
            return

        self.files_checked += 1
        filename = Path(os.path.relpath(filepath, self.root)).as_posix() if self.root else os.path.basename(filepath)

        # Detect framework
        if not (REACT_NATIVE_IMPORT.search(content) or is_flutter_source(content, filepath)):
            return  # Skip non-mobile files
        source = mask_source(content, strings=False)  # without comments
        is_react_native = bool(REACT_NATIVE_IMPORT.search(source))
        is_flutter = is_flutter_source(source, filepath)
        if not (is_react_native or is_flutter):
            return  # named only in a comment
        self.mobile_files += 1
        code = mask_source(content)  # without comments and strings

        # --- 1. TOUCH PSYCHOLOGY CHECKS ---

        # 1.1 Touch Target Size Check
        # Look for small touch targets (only on touchable widgets and their styles)
        small = small_touch_targets(source)
        for size in small:
            self.issues.append(f"[Touch Target] {filename}: Touch target size {size}px < {MIN_TARGET}px minimum (iOS: 44pt, Android: 48dp)")
        if not re.search(r'\.ios\.\w+$', filename):
            for size in sorted(set(small_touch_targets(without_ios_values(source, code), ANDROID_TARGET)) - set(small)):
                self.warnings.append(f"[Android] {filename}: Touchable size {size}px meets iOS's 44pt but is below Android's {ANDROID_TARGET}dp minimum.")

        # 1.2 Touch Target Spacing Check
        # Look for inadequate spacing between touchable elements (React Native values have no unit; 0 is a reset)
        if re.search(r'\b(?:Pressable|Touchable\w*|\w*Button)\b|\b' + _FLUTTER_TAP + r'\b', code):
            for gap in sorted(set(re.findall(r'(?<![\w-])(?:margin|gap|rowGap|columnGap):\s*([1-7])(?![\d.%])', source))):
                self.warnings.append(f"[Touch Spacing] {filename}: Touch target spacing {gap}px < 8px minimum. Accidental taps risk.")

        # 1.3 Thumb Zone Placement Check
        # Primary CTAs should be at bottom (easy thumb reach). Only the id of a control counts, not a data object's.
        primary_buttons = [start for start, name_end, end in _tag_spans(source, r'Pressable|Touchable\w*|\w*Button')
                           if PRIMARY_ACTION_ID.search(source[name_end:end])]
        has_bottom_placement = bool(re.search(r'position:\s*["\']?absolute["\']?|bottom:\s*\d+|style.*bottom|justifyContent:\s*["\']?flex-end', content))
        if primary_buttons and not has_bottom_placement:
            self.warnings.append(f"[Thumb Zone] {filename}: Primary CTA may not be in thumb zone (bottom). Place primary actions at bottom for easy reach.")

        # 1.4 Gesture Alternatives Check
        # Swipe actions should have visible button alternatives
        has_swipe_gestures = bool(re.search(r'Swipeable|onSwipe|PanGestureHandler|swipe', content))
        has_visible_buttons = bool(re.search(r'Button.*(?:delete|archive|more)|TouchableOpacity|Pressable', content))
        if has_swipe_gestures and not has_visible_buttons:
            self.warnings.append(f"[Gestures] {filename}: Swipe gestures detected without visible button alternatives. Motor impaired users need alternatives.")

        # 1.5 Haptic Feedback Check
        # Important actions should have haptic feedback
        has_important_actions = bool(re.search(r'(?:onPress|onSubmit|delete|remove|confirm|purchase)', content))
        has_haptics = bool(re.search(r'Haptics|Vibration|react-native-haptic-feedback|FeedbackManager', content))
        if has_important_actions and not has_haptics:
            self.warnings.append(f"[Haptics] {filename}: Important actions without haptic feedback. Consider adding haptic confirmation.")

        # 1.6 Touch Feedback Timing Check
        # Touch feedback should be immediate (<50ms)
        if is_react_native:
            has_pressable = bool(re.search(r'Pressable|TouchableOpacity', content))
            has_feedback_state = bool(re.search(r'pressed|style.*opacity|underlay', content))
            if has_pressable and not has_feedback_state:
                self.warnings.append(f"[Touch Feedback] {filename}: Pressable without visual feedback state. Add opacity/scale change for tap confirmation.")

        # --- 2. MOBILE PERFORMANCE CHECKS ---

        # 2.1 CRITICAL: ScrollView vs FlatList
        has_scrollview = bool(re.search(r'<ScrollView|ScrollView\.', source))
        if has_scrollview and maps_inside_scrollview(source):
            self.issues.append(f"[Performance CRITICAL] {filename}: ScrollView with .map() detected. Use FlatList for lists to prevent memory explosion.")

        # 2.2 React.memo Check
        if is_react_native:
            has_list = bool(re.search(r'FlatList|FlashList|SectionList', content))
            has_react_memo = bool(re.search(r'React\.memo|memo\(', content))
            if has_list and not has_react_memo:
                self.warnings.append(f"[Performance] {filename}: FlatList without React.memo on list items. Items will re-render on every parent update (React Compiler, when enabled, memoizes them).")

        # 2.3 useCallback Check
        if is_react_native:
            has_flatlist = bool(re.search(r'FlatList|FlashList', content))
            has_use_callback = bool(re.search(r'useCallback', content))
            if has_flatlist and not has_use_callback:
                self.warnings.append(f"[Performance] {filename}: FlatList renderItem without useCallback. New function created every render (React Compiler, when enabled, memoizes it).")

        # 2.4 keyExtractor Check (an index used as the key is CRITICAL)
        if is_react_native:
            has_flatlist = bool(re.search(r'FlatList', content))
            has_key_extractor = bool(re.search(r'keyExtractor', content))
            # "index" inside the key's own braces, not anywhere later on the line (onPress={() => select(index)}).
            # A state such as selectedIndex remounts one element: other names count only as the index parameter of a list.
            uses_index_key = bool(re.search(r'\bkey=\{(?:[^{}]|\{[^{}]*\})*?(?:\{[^{}]*?)?(?<!\w)(?:index|itemIndex|rowIndex)\b|\bkey:\s*index\b', source))
            if has_flatlist and not has_key_extractor:  # the default extractor reads item.key, then item.id
                self.warnings.append(f"[Performance] {filename}: FlatList without keyExtractor. Items without a `key` or `id` fall back to the index, which causes bugs on reorder/delete.")
            if uses_index_key or index_parameter_as_key(source, code):
                self.issues.append(f"[Performance CRITICAL] {filename}: Using index as key. This causes bugs when list changes. Use unique ID from data.")

        # 2.5 useNativeDriver Check
        if is_react_native:
            has_animated = uses_react_native_animated(source, code)
            has_native_driver = bool(re.search(r'useNativeDriver:\s*true', content))
            has_native_driver_false = bool(re.search(r'useNativeDriver:\s*false', content))
            if has_animated and has_native_driver_false:
                self.warnings.append(f"[Performance] {filename}: Animation with useNativeDriver: false. Use true for non-layout properties (transform, opacity, colors, borderRadius...); layout properties (width, height, margin...) need React Native 0.89 or later and cost a layout on each frame.")
            if has_animated and not has_native_driver and not has_native_driver_false:
                self.warnings.append(f"[Performance] {filename}: Animated component without useNativeDriver. Add useNativeDriver: true for 60fps.")

        # 2.6 Memory Leak Check
        if is_react_native:
            if has_leaking_effect(code):
                self.issues.append(f"[Memory Leak] {filename}: useEffect with subscriptions but no cleanup function. Memory leak on unmount.")

        # 2.7 Console.log Detection
        console_logs = len(re.findall(r'console\.log|console\.warn|console\.error|console\.debug', content))
        if console_logs > 5:
            self.warnings.append(f"[Performance] {filename}: {console_logs} console.log statements detected. Remove before production (blocks JS thread).")

        # 2.8 Inline Function Detection
        if is_react_native:
            # JSX props only: the ``onPress: () =>`` of an Alert.alert button is not a prop
            inline_functions = re.findall(r'\b(?:onPress|onPressIn|onPressOut|renderItem)=\{\s*(?:async\s*)?(?:\([^()]*\)|\w+)\s*=>', code)
            if len(inline_functions) > 3:
                self.warnings.append(f"[Performance] {filename}: {len(inline_functions)} inline arrow functions in props. Creates new function every render. Rely on React Compiler when it is enabled; without it, use useCallback.")

        # 2.9 Animation Properties Check
        # Warn if animating expensive properties: the animated value named after a layout property,
        # also when the call spans lines (Animated.timing(\n  widthAnim, {...})).
        animating_layout = bool(re.search(r'Animated\.timing\(\s*[\w.]*?(?:width|height|margin|padding)', source, re.IGNORECASE))
        if animating_layout:
            self.issues.append(f"[Performance] {filename}: Animating layout properties (width/height/margin). Use transform/opacity for 60fps.")

        # --- 3. MOBILE NAVIGATION CHECKS ---

        # 3.1 Tab Bar Max Items Check
        tab_bar_items = len(re.findall(r'Tab\.Screen|createBottomTabNavigator|BottomTab', content))
        if tab_bar_items > 5:
            self.warnings.append(f"[Navigation] {filename}: {tab_bar_items} tab bar items (max 5 recommended). More than 5 becomes hard to tap.")

        # 3.2 Back Handling Check
        has_back_listener = bool(re.search(r'BackHandler|useFocusEffect|navigation\.addListener', content))
        has_custom_back = bool(re.search(r'onBackPress|handleBackPress', content))
        if has_custom_back and not has_back_listener:
            self.warnings.append(f"[Navigation] {filename}: Custom back handling without BackHandler listener. May not work correctly.")

        # 3.3 Deep Link Support Check
        has_linking = bool(re.search(r'Linking\.|Linking\.openURL|deepLink|universalLink', content))
        has_config = bool(re.search(r'apollo-link|react-native-screens|navigation\.link', content))
        if has_linking and not has_config:
            self.warnings.append(f"[Navigation] {filename}: Deep linking detected but may lack proper configuration. Test notification/share flows.")

        # --- 4. MOBILE TYPOGRAPHY CHECKS ---

        # 4.1 System Font Check
        if is_react_native:
            has_custom_font = bool(re.search(r"fontFamily:\s*[\"'][^\"']+", content))
            has_system_font = bool(re.search(r"fontFamily:\s*[\"']?(?:System|San Francisco|Roboto|-apple-system)", content))
            if has_custom_font and not has_system_font:
                self.warnings.append(f"[Typography] {filename}: Custom font detected. Consider system fonts (iOS: SF Pro, Android: Roboto) for native feel.")

        # 4.2 Text Scaling Check (iOS Dynamic Type, Android font size)
        # React Native text follows the user's text size by default: only turning it off is a problem.
        if is_react_native and re.search(r'\ballowFontScaling\s*[=:]\s*\{?\s*false\b', code):
            self.warnings.append(f"[Typography] {filename}: allowFontScaling is off, so the text ignores the user's text size setting. Leave it on; cap it with maxFontSizeMultiplier where a layout breaks.")

        # 4.3 Mobile Line Height Check
        # React Native's lineHeight is in dp (lineHeight: 24 is normal), so a value this small is a CSS ratio.
        if is_react_native:
            for lh in re.findall(r'\blineHeight:\s*(\d*\.?\d+)(?![\d.])(?!\s*\*)', code):
                if 0 < (_float(lh) or 0) < 4:
                    self.warnings.append(f"[Typography] {filename}: lineHeight {lh} is {lh} dp in React Native, not a ratio. Use the size in dp (fontSize x 1.4-1.6 for body text).")

        # 4.4 Font Size Limits
        font_sizes = [fs for fs in re.findall(r'fontSize:\s*([\d.]+)', content) if _float(fs) is not None]
        for fs in font_sizes:
            size = float(fs)
            if size < 11:
                self.warnings.append(f"[Typography] {filename}: fontSize {fs} below the 11 pt/sp minimum for readable text.")
            elif size > 57:  # Material 3 Display Large, the largest size of the two type scales
                self.warnings.append(f"[Typography] {filename}: fontSize {size}px very large. Consider using responsive scaling.")

        # --- 5. MOBILE COLOR SYSTEM CHECKS ---

        # 5.1 Dark Mode Support
        has_color_schemes = bool(re.search(r'useColorScheme|colorScheme|appearance:\s*["\']?dark', content))
        has_dark_mode_style = bool(re.search(r'\?.*dark|style:\s*.*dark|isDark', content))
        if not has_color_schemes and not has_dark_mode_style:
            self.warnings.append(f"[Color] {filename}: No dark mode support detected. Consider useColorScheme for system dark mode.")

        # --- 6. PLATFORM iOS CHECKS ---

        if is_react_native:
            # 6.1 iOS Haptic Types
            has_haptic_import = bool(re.search(r'expo-haptics|react-native-haptic-feedback', content))
            has_haptic_types = bool(re.search(r'ImpactFeedback|NotificationFeedback|SelectionFeedback', content))
            if has_haptic_import and not has_haptic_types:
                self.warnings.append(f"[iOS Haptics] {filename}: Haptic library imported but not using typed haptics (Impact/Notification/Selection).")

            # 6.2 iOS Safe Area
            has_safe_area = bool(re.search(r'SafeAreaView|useSafeAreaInsets|safeArea', content))
            if not has_safe_area:
                self.warnings.append(f"[iOS] {filename}: No SafeArea detected. Content may be hidden by notch/home indicator.")

        # --- 7. PLATFORM ANDROID CHECKS ---

        if is_react_native:
            # 7.1 Ripple Effect
            has_ripple = bool(re.search(r'ripple|android_ripple|foregroundRipple', content))
            has_pressable = bool(re.search(r'Pressable|Touchable', content))
            if has_pressable and not has_ripple:
                self.warnings.append(f"[Android] {filename}: Touchable without ripple effect. Android users expect ripple feedback.")

            # 7.2 Hardware Back Button: no check. React Navigation already handles it.

        # --- 8. MOBILE BACKEND CHECKS ---

        # 8.1 Secure Storage Check
        if is_flutter and stores_token_in_shared_preferences(source, code):
            self.issues.append(f"[Security] {filename}: Storing auth tokens in SharedPreferences (insecure). Use flutter_secure_storage (iOS Keychain / Android Keystore).")
        if stores_token_in_async_storage(source, code):
            self.issues.append(f"[Security] {filename}: Storing auth tokens in AsyncStorage (insecure). Use expo-secure-store or react-native-keychain (iOS Keychain / Android Keystore).")

        # 8.2 Offline Handling Check
        has_network = bool(re.search(r'fetch|axios|netinfo|@react-native-community/netinfo', content))
        has_offline = bool(re.search(r'offline|isConnected|netInfo|cache.*offline', content))
        if has_network and not has_offline:
            self.warnings.append(f"[Offline] {filename}: Network requests detected without offline handling. Consider NetInfo for connection status.")

        # 8.3 Push Notification Support
        has_push = bool(re.search(r'Notifications|pushNotification|Firebase\.messaging|PushNotificationIOS', content))
        has_push_handler = bool(re.search(r'onNotification|addNotificationListener|notification\.open', content))
        if has_push and not has_push_handler:
            self.warnings.append(f"[Push] {filename}: Push notifications imported but no handler found. May miss notifications.")

        # --- 9. EXTENDED MOBILE TYPOGRAPHY CHECKS ---

        # 9.1 iOS Type Scale Check
        if is_react_native:
            # Check if following iOS scale roughly
            font_sizes = [fs for fs in re.findall(r'fontSize:\s*([\d.]+)', content) if _float(fs) is not None]
            ios_scale_sizes = [34, 28, 22, 20, 17, 16, 15, 13, 12, 11]
            matching_ios = sum(1 for size in font_sizes if any(abs(float(size) - ios_size) < 1 for ios_size in ios_scale_sizes))

            if len(font_sizes) > 3 and matching_ios < len(font_sizes) / 2:
                self.warnings.append(f"[iOS Typography] {filename}: Font sizes don't match iOS type scale. Consider iOS text styles for native feel.")

        # 9.2 Android Material Type Scale: no check. React Native has no ``sp`` unit; its unitless fontSize
        # already follows the user's font scale (allowFontScaling, checked in 4.2).

        # 9.3 Modular Scale Check
        # Check if font sizes follow modular scale
        font_sizes = re.findall(r'fontSize:\s*(\d+(?:\.\d+)?)', content)
        if len(font_sizes) > 3:
            sorted_sizes = sorted(set([float(s) for s in font_sizes]))
            ratios = []
            for i in range(1, len(sorted_sizes)):
                if sorted_sizes[i-1] > 0:
                    ratios.append(sorted_sizes[i] / sorted_sizes[i-1])

            # Common ratios: 1.125, 1.2, 1.25, 1.333, 1.5
            common_ratios = {1.125, 1.2, 1.25, 1.333, 1.5}
            for ratio in ratios[:3]:
                if not any(abs(ratio - cr) < 0.03 for cr in common_ratios):
                    self.warnings.append(f"[Typography] {filename}: Font sizes may not follow modular scale (ratio: {ratio:.2f}). Consider consistent ratio.")
                    break

        # 9.4 Line Length Check (Mobile-specific)
        # Mobile text should be 40-60 characters max
        if is_react_native:
            has_long_text = bool(re.search(r'<Text[^>]*>[^<]{40,}', content))
            has_max_width = bool(re.search(r'maxWidth|max-w-\d+|width:\s*["\']?\d+', content))
            if has_long_text and not has_max_width:
                self.warnings.append(f"[Mobile Typography] {filename}: Text without max-width constraint. Mobile text should be 40-60 characters per line for readability.")

        # 9.5 Font Weight Pattern Check
        # Check for font weight distribution
        if is_react_native:
            font_weights = re.findall(r'fontWeight:\s*["\']?(\d+|normal|bold|medium|light)', content)
            weight_map = {'normal': '400', 'light': '300', 'medium': '500', 'bold': '700'}
            numeric_weights = []
            for w in font_weights:
                val = weight_map.get(w.lower(), w)
                try:
                    numeric_weights.append(int(val))
                except ValueError:
                    pass

            # Check if overusing bold (mobile should be regular-dominant)
            bold_count = sum(1 for w in numeric_weights if w >= 700)
            regular_count = sum(1 for w in numeric_weights if 400 <= w < 500)
            if bold_count > regular_count:
                self.warnings.append(f"[Mobile Typography] {filename}: More bold weights than regular. Mobile typography should be regular-dominant for readability.")

        # --- 10. EXTENDED MOBILE COLOR SYSTEM CHECKS ---

        # 10.1 OLED Dark Background: no check. A light background is not a dark one to fix, and the dark one is
        # the platform's own (iOS pure black, Android the Material surface role).

        # 10.2 Saturated Color Detection (Battery)
        # Highly saturated colors consume more power on OLED
        hex_colors = re.findall(r'#([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})', content)
        saturated_count = 0
        for r, g, b in hex_colors:
            # Convert to RGB 0-255
            try:
                r_val, g_val, b_val = int(r, 16), int(g, 16), int(b, 16)
                max_val = max(r_val, g_val, b_val)
                min_val = min(r_val, g_val, b_val)
                # Saturation = (max - min) / max
                if max_val > 0:
                    saturation = (max_val - min_val) / max_val
                    if saturation > 0.8:  # Highly saturated
                        saturated_count += 1
            except ValueError:
                pass

        if saturated_count > 10:
            self.warnings.append(f"[Mobile Color] {filename}: {saturated_count} highly saturated colors detected. Desaturated colors save battery on OLED screens.")

        # 10.3 Outdoor Visibility Check
        # Low contrast combinations fail in outdoor sunlight
        # Check for potential low contrast (light gray on white, dark gray on black)
        potential_low_contrast = bool(re.search(r'#[Ee]{6}\b.*#ffffff|#999999.*#ffffff|#333333.*#000000|#666666.*#000000', content, re.IGNORECASE))
        if potential_low_contrast:
            self.warnings.append(f"[Mobile Color] {filename}: Possible low contrast combination detected. Critical for outdoor visibility. Meet WCAG AA (4.5:1 for text), aim for AAA (7:1).")

        # 10.4 Dark Mode Text Color Check
        # In dark mode, text should not be pure white
        has_dark_mode = bool(re.search(r'dark:\s*|isDark|useColorScheme|colorScheme:\s*["\']?dark', content))
        if has_dark_mode:
            has_pure_white_text = bool(re.search(r'color:\s*["\']?#ffffff|#fff["\']?\}|textColor:\s*["\']?white', content))
            if has_pure_white_text:
                self.warnings.append(f"[Mobile Color] {filename}: Pure white text (#FFFFFF) in dark mode. Use #E8E8E8 or light gray for better readability.")

        # --- 11. EXTENDED PLATFORM IOS CHECKS ---

        if is_react_native:
            # 11.1 SF Pro Font Detection
            has_sf_pro = bool(re.search(r'SF Pro|SFPro|fontFamily:\s*["\']?[-\s]*SF', content))
            has_custom_font = bool(CUSTOM_FONT.search(content))
            if has_custom_font and not has_sf_pro:
                self.warnings.append(f"[iOS] {filename}: Custom font without SF Pro fallback. Consider SF Pro Text for body, SF Pro Display for headings.")

            # 11.2 iOS System Colors Check
            # Check for semantic color usage
            has_label = bool(re.search(r'color:\s*["\']?label|\.label', content))
            has_secondaryLabel = bool(re.search(r'secondaryLabel|\.secondaryLabel', content))

            has_hardcoded_gray = bool(re.search(r'#([78]0)\1\1\b', content))  # #808080, #707070
            if has_hardcoded_gray and not (has_label or has_secondaryLabel):
                self.warnings.append(f"[iOS] {filename}: Hardcoded gray colors detected. Consider iOS semantic colors (label, secondaryLabel) for automatic dark mode.")

            # 11.3 iOS Accent Colors Check
            ios_blue = bool(re.search(r'#007AFF|#0A84FF|systemBlue', content))
            ios_green = bool(re.search(r'#34C759|#30D158|systemGreen', content))
            ios_red = bool(re.search(r'#FF3B30|#FF453A|systemRed', content))

            has_custom_primary = bool(re.search(r'primaryColor|theme.*primary|colors\.primary', content))
            if has_custom_primary and not (ios_blue or ios_green or ios_red):
                self.warnings.append(f"[iOS] {filename}: Custom primary color without iOS system color fallback. Consider systemBlue for consistent iOS feel.")

            # 11.4 iOS Navigation Patterns Check
            has_navigation_bar = bool(re.search(r'navigationOptions|headerStyle|cardStyle', content))
            has_header_title = bool(re.search(r'title:\s*["\']|headerTitle|navigation\.setOptions', content))
            if has_navigation_bar and not has_header_title:
                self.warnings.append(f"[iOS] {filename}: Navigation bar detected without title. iOS apps should have clear context in nav bar.")

        # --- 12. EXTENDED PLATFORM ANDROID CHECKS ---

        if is_react_native:
            # 12.1 Roboto Font Detection
            has_roboto = bool(re.search(r'Roboto|fontFamily:\s*["\']?[-\s]*Roboto', content))
            has_custom_font = bool(CUSTOM_FONT.search(content))
            if has_custom_font and not has_roboto:
                self.warnings.append(f"[Android] {filename}: Custom font without Roboto fallback. Roboto is optimized for Android displays.")

            # 12.2 Material 3 Dynamic Color Check
            has_material_colors = bool(re.search(r'MD3|MaterialYou|dynamicColor|useColorScheme', content))
            has_theme_provider = bool(re.search(r'MaterialTheme|ThemeProvider|PaperProvider', content))
            if not has_material_colors and not has_theme_provider:
                self.warnings.append(f"[Android] {filename}: No Material 3 dynamic color detected. Consider Material 3 theming for personalized feel.")

            # 12.3 Material Elevation Check
            # Check for elevation values (Material 3 uses elevation for depth)
            has_elevation = bool(re.search(r'elevation:\s*\d+|shadowOpacity|shadowRadius|android:elevation', content))
            has_box_shadow = bool(re.search(r'boxShadow:', content))
            if has_box_shadow and not has_elevation:
                self.warnings.append(f"[Android] {filename}: CSS box-shadow detected without elevation. Consider Material elevation system for consistent depth.")

            # 12.4 Android Navigation Patterns Check
            has_top_app_bar = bool(re.search(r'TopAppBar|AppBar|CollapsingToolbar', content))
            has_bottom_nav = bool(re.search(r'BottomNavigation|BottomNav', content))
            has_navigation_rail = bool(re.search(r'NavigationRail', content))

            if has_top_app_bar and not (has_bottom_nav or has_navigation_rail):
                self.warnings.append(f"[Android] {filename}: TopAppBar without bottom navigation. Consider BottomNavigation for thumb-friendly access.")

        # --- 13. MOBILE TESTING CHECKS ---

        # 13.1 Testing Tool Detection
        has_rntl = bool(re.search(r'react-native-testing-library|@testing-library', content))
        has_detox = bool(re.search(r'detox|element\(|by\.text|by\.id', content))
        has_maestro = bool(re.search(r'maestro', content))
        has_jest = bool(re.search(r'jest|describe\(|test\(|it\(', content))

        testing_tools = []
        if has_jest: testing_tools.append('Jest')
        if has_rntl: testing_tools.append('RNTL')
        if has_detox: testing_tools.append('Detox')
        if has_maestro: testing_tools.append('Maestro')

        if len(testing_tools) == 0:
            self.warnings.append(f"[Testing] {filename}: No testing framework detected. Consider Jest (unit) + Detox/Maestro (E2E) for mobile.")

        # 13.2 Test Pyramid Balance Check
        test_files = 1 if re.search(r'\.(?:test|spec)\.(?:tsx|ts|js|jsx|dart)$|_test\.dart$', filepath) else 0
        e2e_tests = len(re.findall(r'detox|maestro|e2e|spec\.e2e', content.lower()))

        if test_files > 0 and e2e_tests == 0:
            self.warnings.append(f"[Testing] {filename}: Unit tests found but no E2E tests. Mobile needs E2E: a real Android device, the iOS simulator and a smoke test on a real iPhone.")

        # 13.3 Accessibility Label Check (Mobile-specific)
        if is_react_native:
            has_pressable = bool(re.search(r'Pressable|TouchableOpacity|TouchableHighlight', content))
            has_a11y_label = bool(re.search(r'accessibilityLabel|aria-label|testID', content))
            if has_pressable and not has_a11y_label:
                self.warnings.append(f"[A11y Mobile] {filename}: Touchable element without accessibilityLabel. Screen readers need labels for all interactive elements.")

        # --- 14. MOBILE DEBUGGING CHECKS ---

        # 14.1 Console Statements Check
        has_console_log = len(re.findall(r'console\.(log|warn|error|debug|info)', content))

        if has_console_log > 10:
            self.warnings.append(f"[Debugging] {filename}: {has_console_log} console.log statements. Remove before production; they block JS thread.")

        # 14.2 Error Boundary Check
        has_error_boundary = bool(re.search(r'ErrorBoundary|componentDidCatch|getDerivedStateFromError', content))
        if not has_error_boundary and is_react_native:
            self.warnings.append(f"[Debugging] {filename}: No ErrorBoundary detected. Consider adding ErrorBoundary to prevent app crashes.")

    def audit_directory(self, directory: str, path_filter: Optional[PathFilter] = None) -> None:
        if path_filter is None:
            path_filter = PathFilter(directory, extra_dirs=SKIP_DIRS)
        for path in path_filter.walk(Path(directory).resolve()):
            if path.suffix.lower() in EXTENSIONS:
                before = len(self.issues)
                self.audit_file(str(path))
                if is_test_file(path.relative_to(Path(directory).resolve())):
                    del self.issues[before:]  # a fake token or a list of a test reaches no user

    def get_report(self):
        return {
            "files_checked": self.files_checked,
            "mobile_files": self.mobile_files,
            "issues": self.issues,
            "warnings": self.warnings,
            "compliant": len(self.issues) == 0
        }


def main(argv: Optional[Sequence[str]] = None) -> int:
    utf8_stdio()
    parser = argparse.ArgumentParser(description="Audit React Native / Flutter sources for mobile UX")
    parser.add_argument("project", nargs="?", default=".", help="Project directory or single file")
    parser.add_argument("--json", action="store_true", dest="as_json")
    add_exclusion_arguments(parser)
    args = parser.parse_args(argv)
    path = args.project
    is_json = args.as_json
    if not os.path.exists(path):
        print(json.dumps({"error": f"Path not found: {path}"}))
        return EXIT_USAGE

    if os.path.isfile(path):
        auditor = MobileAuditor()
        auditor.audit_file(path)
    else:
        auditor = MobileAuditor(root=str(Path(path).resolve()))
        auditor.audit_directory(path, path_filter_from_args(path, args, extra_dirs=SKIP_DIRS))

    report = auditor.get_report()
    if report["mobile_files"] == 0:
        reason = "no React Native or Flutter source files found"
        if is_json:  # --json prints only JSON: the verdict is a value on its own line, which the orchestrators read
            print(json.dumps({**report, "status": "skipped", "reason": reason, "verdict": f"SKIPPED ({reason})"}, indent=2))
        else:
            print(f"SKIPPED ({reason})")
        return EXIT_SKIPPED

    if is_json:
        print(json.dumps(report, indent=2))
    else:
        print(f"\n[MOBILE AUDIT] {report['mobile_files']} mobile files checked ({report['files_checked']} source files read)")
        print("-" * 50)
        for title, found, limit in (("[!] ISSUES", report['issues'], 200), ("[*] WARNINGS", report['warnings'], 15)):
            if found:
                print(f"{title} ({len(found)}):")
            for text in found[:limit]:
                print(f"  - {text}")
            if len(found) > limit:
                print(f"  ... and {len(found) - limit} more (--json lists all of them)")
        status = "PASS" if report['compliant'] else "FAIL"
        print(f"STATUS: {status}")

    return EXIT_PASS if report['compliant'] else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
