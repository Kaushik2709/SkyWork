"""Portable action parser, step planner, and Linux evdev keymap for desktop control.

Converts natural-language requests (typed or reviewed F8 transcripts) into
bounded, typed pointer and keyboard steps without GTK or OS dependencies.
"""
from dataclasses import dataclass
import re

# Linux evdev keycodes from <linux/input-event-codes.h>.
KEY_ESC = 1
KEY_1, KEY_2, KEY_3, KEY_4, KEY_5, KEY_6, KEY_7, KEY_8, KEY_9, KEY_0 = range(2, 12)
KEY_MINUS, KEY_EQUAL, KEY_BACKSPACE, KEY_TAB = 12, 13, 14, 15
KEY_Q, KEY_W, KEY_E, KEY_R, KEY_T, KEY_Y, KEY_U, KEY_I, KEY_O, KEY_P = range(16, 26)
KEY_LEFTBRACE, KEY_RIGHTBRACE, KEY_ENTER, KEY_LEFTCTRL = 26, 27, 28, 29
KEY_A, KEY_S, KEY_D, KEY_F, KEY_G, KEY_H, KEY_J, KEY_K, KEY_L = range(30, 39)
KEY_SEMICOLON, KEY_APOSTROPHE, KEY_GRAVE, KEY_LEFTSHIFT, KEY_BACKSLASH = 39, 40, 41, 42, 43
KEY_Z, KEY_X, KEY_C, KEY_V, KEY_B, KEY_N, KEY_M = range(44, 51)
KEY_COMMA, KEY_DOT, KEY_SLASH, KEY_RIGHTSHIFT = 51, 52, 53, 54
KEY_LEFTALT, KEY_SPACE, KEY_LEFTMETA = 56, 57, 125
KEY_F1, KEY_F2, KEY_F3, KEY_F4, KEY_F5, KEY_F6, KEY_F7, KEY_F8, KEY_F9, KEY_F10 = range(59, 69)
KEY_F11, KEY_F12 = 87, 88
KEY_HOME, KEY_UP, KEY_PAGEUP, KEY_LEFT, KEY_RIGHT = 102, 103, 104, 105, 106
KEY_END, KEY_DOWN, KEY_PAGEDOWN, KEY_INSERT, KEY_DELETE = 107, 108, 109, 110, 111

BTN_LEFT, BTN_RIGHT, BTN_MIDDLE = 0x110, 0x111, 0x112
MAX_TYPE_LENGTH = 500
MAX_STEPS = 5

SPECIAL_KEYS = {
    "enter": KEY_ENTER, "return": KEY_ENTER, "tab": KEY_TAB, "space": KEY_SPACE,
    "esc": KEY_ESC, "escape": KEY_ESC, "backspace": KEY_BACKSPACE, "delete": KEY_DELETE,
    "del": KEY_DELETE, "home": KEY_HOME, "end": KEY_END, "insert": KEY_INSERT,
    "up": KEY_UP, "down": KEY_DOWN, "left": KEY_LEFT, "right": KEY_RIGHT,
    "pageup": KEY_PAGEUP, "pgup": KEY_PAGEUP, "pagedown": KEY_PAGEDOWN, "pgdn": KEY_PAGEDOWN,
    "plus": KEY_EQUAL, "minus": KEY_MINUS, "equal": KEY_EQUAL, "equals": KEY_EQUAL,
    "slash": KEY_SLASH, "backslash": KEY_BACKSLASH, "comma": KEY_COMMA, "dot": KEY_DOT,
    "period": KEY_DOT, "semicolon": KEY_SEMICOLON,
    **{f"f{n}": code for n, code in enumerate(range(KEY_F1, KEY_F10 + 1), 1)},
    "f11": KEY_F11, "f12": KEY_F12,
}
MODIFIERS = {
    "ctrl": KEY_LEFTCTRL, "control": KEY_LEFTCTRL,
    "shift": KEY_LEFTSHIFT,
    "alt": KEY_LEFTALT,
    "super": KEY_LEFTMETA, "meta": KEY_LEFTMETA, "win": KEY_LEFTMETA,
}
CHAR_MAP = {
    " ": (KEY_SPACE, False), "\n": (KEY_ENTER, False), "\t": (KEY_TAB, False),
    "-": (KEY_MINUS, False), "_": (KEY_MINUS, True),
    "=": (KEY_EQUAL, False), "+": (KEY_EQUAL, True),
    "[": (KEY_LEFTBRACE, False), "{": (KEY_LEFTBRACE, True),
    "]": (KEY_RIGHTBRACE, False), "}": (KEY_RIGHTBRACE, True),
    "\\": (KEY_BACKSLASH, False), "|": (KEY_BACKSLASH, True),
    ";": (KEY_SEMICOLON, False), ":": (KEY_SEMICOLON, True),
    "'": (KEY_APOSTROPHE, False), '"': (KEY_APOSTROPHE, True),
    "`": (KEY_GRAVE, False), "~": (KEY_GRAVE, True),
    ",": (KEY_COMMA, False), "<": (KEY_COMMA, True),
    ".": (KEY_DOT, False), ">": (KEY_DOT, True),
    "/": (KEY_SLASH, False), "?": (KEY_SLASH, True),
    "!": (KEY_1, True), "@": (KEY_2, True), "#": (KEY_3, True), "$": (KEY_4, True),
    "%": (KEY_5, True), "^": (KEY_6, True), "&": (KEY_7, True), "*": (KEY_8, True),
    "(": (KEY_9, True), ")": (KEY_0, True),
}
for _digit, _code in zip("1234567890", range(KEY_1, KEY_0 + 1)):
    CHAR_MAP[_digit] = (_code, False)
for _letter, _code in (
    ("a", KEY_A), ("b", KEY_B), ("c", KEY_C), ("d", KEY_D), ("e", KEY_E),
    ("f", KEY_F), ("g", KEY_G), ("h", KEY_H), ("i", KEY_I), ("j", KEY_J),
    ("k", KEY_K), ("l", KEY_L), ("m", KEY_M), ("n", KEY_N), ("o", KEY_O),
    ("p", KEY_P), ("q", KEY_Q), ("r", KEY_R), ("s", KEY_S), ("t", KEY_T),
    ("u", KEY_U), ("v", KEY_V), ("w", KEY_W), ("x", KEY_X), ("y", KEY_Y),
    ("z", KEY_Z),
):
    CHAR_MAP[_letter] = (_code, False)
    CHAR_MAP[_letter.upper()] = (_code, True)
    SPECIAL_KEYS[_letter] = _code
for _digit, _code in zip("1234567890", range(KEY_1, KEY_0 + 1)):
    SPECIAL_KEYS[_digit] = _code

SHORTCUT_ALIASES = {
    "new tab": "ctrl+t",
    "open a new tab": "ctrl+t",
    "open new tab": "ctrl+t",
    "create a new tab": "ctrl+t",
    "create new tab": "ctrl+t",
    "close tab": "ctrl+w",
    "close the tab": "ctrl+w",
    "close this tab": "ctrl+w",
    "reopen tab": "ctrl+shift+t",
    "new window": "ctrl+n",
    "focus address bar": "ctrl+l",
    "select address bar": "ctrl+l",
    "address bar": "ctrl+l",
    "copy": "ctrl+c",
    "copy selection": "ctrl+c",
    "paste": "ctrl+v",
    "cut": "ctrl+x",
    "select all": "ctrl+a",
    "undo": "ctrl+z",
    "redo": "ctrl+shift+z",
    "save": "ctrl+s",
    "save file": "ctrl+s",
    "refresh": "ctrl+r",
    "reload": "ctrl+r",
    "reload page": "ctrl+r",
    "find on page": "ctrl+f",
    "next tab": "ctrl+tab",
    "previous tab": "ctrl+shift+tab",
    "go back": "alt+left",
    "go forward": "alt+right",
    "zoom in": "ctrl+plus",
    "zoom out": "ctrl+minus",
    "reset zoom": "ctrl+0",
}

SENSITIVE_WORDS = re.compile(
    r"\b(password|passwd|secret|token|credit card|cvv|ssn|bank|pay|payment|buy|purchase|"
    r"checkout|delete|remove|erase|format|uninstall|sudo|rm -rf|send|submit order|"
    r"transfer|logout|log out|sign out|shutdown|shut down|reboot|restart pc)\b",
    re.IGNORECASE,
)
BLOCKED_SHORTCUTS = frozenset((
    frozenset((KEY_LEFTCTRL, KEY_LEFTALT, KEY_DELETE)),
    frozenset((KEY_LEFTCTRL, KEY_LEFTALT, KEY_BACKSPACE)),
))

_ACTION_VERBS = (
    r"(?:press|hit|click|(?:left|single|double|right|middle)[- ]click|scroll|hover|"
    r"move|type|write|enter|drag|open|new tab|close tab|copy|paste|cut|select all|"
    r"undo|redo|save|refresh|reload|find|search|google|go to|navigate to|launch|switch|"
    r"wait|check|confirm|tell|report|compare|look|read|make sure|show|visit|browse|"
    r"describe|inspect|list|count|verify|explain|summarize|advance|turn|toggle|enable|"
    r"disable|select|choose|close|play|pause|stop|calculate|reveal|focus|highlight|point)\b"
)
_SEPARATOR = re.compile(
    rf"(?:[,;]\s*(?:and\s+)?(?:then\s+)?|\s+and(?:\s+then)?\s+|\s+then\s+)(?={_ACTION_VERBS})",
    re.IGNORECASE,
)
_CONDITIONAL = re.compile(r"\b(?:if|unless|until|once|when|otherwise)\b|;|\band\s+then\b", re.IGNORECASE)
_AMBIGUOUS = re.compile(r"[,;]|\b(?:and|or|then|before|after|while|using)\b", re.IGNORECASE)
_QUOTED = re.compile(r'''"[^"]*"|(?<!\w)'[^']*'(?!\w)''')
_POLITE = re.compile(r"^(?:please|can you|could you|would you|just)\s+", re.IGNORECASE)
_CLICK_RE = re.compile(
    r"^(?:(double|right|middle|left|single)[- ]click|click|tap|press|open)\s+(?:on\s+)?(?:the\s+)?(.+?)$",
    re.IGNORECASE,
)
_HOVER_RE = re.compile(r"^(?:hover(?:\s+over)?|move(?:\s+(?:mouse|cursor|pointer))?\s+to)\s+(?:the\s+)?(.+?)$", re.IGNORECASE)
_SCROLL_RE = re.compile(
    r"^scroll\s+(up|down|left|right)(?:\s+(a little|a bit|more|a lot|\d+(?:\s+steps?)?))?(?:\s+(?:on|in)\s+(?:the\s+)?(.+))?$",
    re.IGNORECASE,
)
_TYPE_IN_RE = re.compile(
    r"^(?:type|write|enter|search)\s+(.+?)\s+(?:in|into|on)\s+(?:the\s+)?(.+?)$",
    re.IGNORECASE,
)
_SEARCH_FOR_RE = re.compile(r"^(?:search(?:\s+for)?|google)\s+(.+)$", re.IGNORECASE)
_GOTO_RE = re.compile(r"^(?:go\s+to|navigate\s+to|open)\s+((?:https?://)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?)$", re.IGNORECASE)
_TYPE_RE = re.compile(r"^(?:type|write|enter)\s+(.+)$", re.IGNORECASE)
_KEY_RE = re.compile(r"^(?:press|hit)\s+(?:the\s+)?(.+?)(?:\s+(?:key|button))?$", re.IGNORECASE)
_DRAG_RE = re.compile(r"^drag\s+(?:the\s+)?(.+?)\s+to\s+(?:the\s+)?(.+?)$", re.IGNORECASE)
_CLEAN_TAIL = re.compile(r"[.?!]+$")


@dataclass(frozen=True)
class Step:
    kind: str
    target: str = ""
    target2: str = ""
    text: str = ""
    shortcut: str = ""
    direction: str = ""
    steps: int = 3
    sensitive: bool = False

    def describe(self) -> str:
        if self.kind == "click":
            return f"Click “{self.target}”"
        if self.kind == "double_click":
            return f"Double-click “{self.target}”"
        if self.kind == "right_click":
            return f"Right-click “{self.target}”"
        if self.kind == "middle_click":
            return f"Middle-click “{self.target}”"
        if self.kind == "hover":
            return f"Hover over “{self.target}”"
        if self.kind == "scroll":
            return f"Scroll {self.direction}" + (f" in “{self.target}”" if self.target else "")
        if self.kind == "type":
            preview = self.text if len(self.text) <= 28 else self.text[:25] + "…"
            return f"Type “{preview}”"
        if self.kind == "key":
            return f"Press {self.shortcut}"
        if self.kind == "drag":
            return f"Drag “{self.target}” to “{self.target2}”"
        if self.kind in ("search", "navigate"):
            return f"{'Search for' if self.kind == 'search' else 'Go to'} “{self.text[:80]}”"
        if self.kind == "app_search":
            return "Search in the app"
        if self.kind == "open_first_folder":
            return "Open the first matching folder"
        if self.kind == "launch":
            return f"Open {self.target}"
        if self.kind == "new_tab":
            return "Open new tab"
        if self.kind == "guide":
            return f"Point to “{self.target}”"
        if self.kind == "wait":
            return f"Wait for {self.target}" if self.target else "Wait for the screen"
        return self.kind


def encode_text(text: str) -> list[tuple[int, bool]]:
    """Return a list of (evdev_keycode, needs_shift) pairs for US-ASCII text."""
    if not isinstance(text, str) or len(text) > MAX_TYPE_LENGTH:
        raise ValueError(f"Text must be at most {MAX_TYPE_LENGTH} characters")
    events = []
    for ch in text:
        mapping = CHAR_MAP.get(ch)
        if mapping is None:
            raise ValueError(f"Unsupported character for keyboard typing: {ch!r}")
        events.append(mapping)
    return events


def parse_shortcut(combo: str) -> tuple[list[int], int]:
    """Parse a shortcut string like 'ctrl+t' or 'ctrl+shift+n' into (modifiers, key)."""
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty shortcut")
    mods = []
    key = None
    for index, part in enumerate(parts):
        if index < len(parts) - 1:
            if part not in MODIFIERS:
                raise ValueError(f"Unknown modifier: {part}")
            code = MODIFIERS[part]
            if code not in mods:
                mods.append(code)
        else:
            if part in SPECIAL_KEYS:
                key = SPECIAL_KEYS[part]
            elif part in MODIFIERS:
                key = MODIFIERS[part]
            else:
                raise ValueError(f"Unknown key: {part}")
    if key is None:
        raise ValueError("Shortcut missing key")
    if frozenset((*mods, key)) in BLOCKED_SHORTCUTS:
        raise ValueError(f"Blocked system shortcut: {combo}")
    return mods, key


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def _is_sensitive(text: str) -> bool:
    return bool(SENSITIVE_WORDS.search(text))


def _click_target(target: str) -> str:
    target = target.strip()
    if target.casefold() == "search filed":
        return "search field"
    return target


def _scroll_amount(token: str | None) -> int:
    if not token:
        return 3
    low = token.lower()
    if low in ("a little", "a bit"):
        return 2
    if low in ("more", "a lot"):
        return 6
    match = re.match(r"(\d+)", low)
    if match:
        return max(1, min(12, int(match.group(1))))
    return 3


def _parse_single(part: str) -> list[Step] | None:
    raw = _POLITE.sub("", part.strip()).strip()
    if not _TYPE_RE.match(raw) and not _SEARCH_FOR_RE.match(raw):
        raw = _CLEAN_TAIL.sub("", raw).strip()
    if not raw:
        return None
    low = re.sub(r"\s+", " ", raw.lower())
    if low in SHORTCUT_ALIASES:
        combo = SHORTCUT_ALIASES[low]
        parse_shortcut(combo)
        return [Step(kind="key", shortcut=combo, sensitive=False)]
    if match := _GOTO_RE.match(raw):
        url = match.group(1).strip()
        try:
            encode_text(url)
        except ValueError:
            return None
        return [
            Step(kind="key", shortcut="ctrl+l", sensitive=False),
            Step(kind="type", text=url, sensitive=_is_sensitive(url)),
            Step(kind="key", shortcut="enter", sensitive=False),
        ]
    if match := _SEARCH_FOR_RE.match(raw):
        query = _unquote(match.group(1))
        if query and (low.startswith(("search for ", "google ")) or not _TYPE_IN_RE.match(raw)):
            try:
                encode_text(query)
            except ValueError:
                return None
            return [
                Step(kind="key", shortcut="ctrl+l", sensitive=False),
                Step(kind="type", text=query, sensitive=_is_sensitive(query)),
                Step(kind="key", shortcut="enter", sensitive=False),
            ]
    if match := _KEY_RE.match(raw):
        candidate = re.sub(r"\s*\+\s*", "+", match.group(1).strip().lower())
        candidate = re.sub(r"\s+", "+", candidate) if any(w in MODIFIERS for w in candidate.split()) else candidate
        try:
            parse_shortcut(candidate)
        except ValueError:
            if "+" in candidate or match.group(0).casefold().endswith(" key"):
                return None
            # Phrases like "press the Settings button" fall through to click.
            pass
        else:
            return [Step(kind="key", shortcut=candidate, sensitive=_is_sensitive(raw))]
    if match := _TYPE_IN_RE.match(raw):
        text = _unquote(match.group(1))
        target = _click_target(match.group(2))
        if text and target:
            try:
                encode_text(text)
            except ValueError:
                return None
            return [
                Step(kind="click", target=target, sensitive=_is_sensitive(target)),
                Step(kind="type", text=text, sensitive=_is_sensitive(text)),
            ]
    if match := _TYPE_RE.match(raw):
        text = _unquote(match.group(1))
        if not text:
            return None
        try:
            encode_text(text)
        except ValueError:
            return None
        return [Step(kind="type", text=text, sensitive=_is_sensitive(text))]
    if match := _DRAG_RE.match(raw):
        src, dst = match.group(1).strip(), match.group(2).strip()
        if src and dst:
            return [Step(kind="drag", target=src, target2=dst, sensitive=_is_sensitive(raw))]
    if match := _SCROLL_RE.match(raw):
        direction = match.group(1).lower()
        steps = _scroll_amount(match.group(2))
        target = (match.group(3) or "").strip()
        return [Step(kind="scroll", target=target, direction=direction, steps=steps, sensitive=False)]
    if match := _HOVER_RE.match(raw):
        target = match.group(1).strip()
        if target:
            return [Step(kind="hover", target=target, sensitive=False)]
    if match := _CLICK_RE.match(raw):
        verb = (match.group(1) or "left").lower()
        target = _click_target(match.group(2))
        if not target:
            return None
        kind = {"double": "double_click", "right": "right_click",
                "middle": "middle_click", "left": "click", "single": "click"}[verb]
        return [Step(kind=kind, target=target, sensitive=_is_sensitive(target))]
    return None


def command_parts(text: str, *, strict=False) -> list[str] | None:
    """Split explicit sequential clauses. Leave quoted text intact."""
    outside_quotes = _QUOTED.sub(lambda match: "\0" * len(match[0]), text)
    parts = []
    start = 0
    for separator in _SEPARATOR.finditer(outside_quotes):
        parts.append(text[start:separator.start()].strip())
        start = separator.end()
    parts.append(text[start:].strip())
    for part in parts:
        unquoted = _QUOTED.sub("", part)
        if _CONDITIONAL.search(unquoted) or (strict and _AMBIGUOUS.search(unquoted)):
            return None
    return parts


def plan(text: str, *, strict=False) -> list[Step] | None:
    """Parse one or more chained desktop-control steps (up to MAX_STEPS)."""
    if not isinstance(text, str):
        return None
    cleaned = _POLITE.sub("", text.strip()).strip()
    if not cleaned or len(cleaned) > 600:
        return None
    parts = command_parts(cleaned, strict=strict)
    if parts is None or len(parts) > MAX_STEPS:
        return None
    steps: list[Step] = []
    for part in parts:
        parsed = _parse_single(part)
        if not parsed or (strict and parsed[0].kind == "click"
                          and re.match(r"open\b", _POLITE.sub("", part), re.IGNORECASE)):
            return None
        steps.extend(parsed)
        if len(steps) > MAX_STEPS:
            return None
    return steps
