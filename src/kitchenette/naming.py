"""One way of telling names apart, used everywhere a name written by the role is compared with a
dish, a pot or something in the fridge.

A name has two keys: as written (blanks removed, case folded), and with everything but word
characters stripped too, so an emoji or a mark in one of the two does not block a match.

- :func:`same`: the two names are the same name (a longer name containing the other is not);
- :func:`whole`: a text of the role's is this name and nothing else;
- :func:`find`: which of the dishes there are, what was eaten names (the one rule that eats anything);
- :func:`in_text`: the name appears somewhere in a text. Too loose to eat by: for hints only.
"""
from __future__ import annotations

import bisect
import re
import unicodedata
from dataclasses import dataclass, field

# Words that join dishes in one sentence. An English one counts only as a whole word.
JOINERS = ("以及", "还有", "和", "跟", "与", "加", "配", "and", "with", "plus")
# Marks written inside a name (番茄·蛋花汤, Tomato-Soup): they neither separate nor end one. At the
# start of a line, with nothing of a name before them, they are bullets instead.
INNER_MARKS = "·・･-\u2010\u2011－"
APOSTROPHES = "'\u2019"
NEAR_MIN = 2            # an abbreviation shorter than this is not worth a hint


def keys(s: str | None) -> tuple[str, str]:
    """(as written, word characters only)."""
    base = re.sub(r"\s+", "", s or "").casefold()
    return base, re.sub(r"[^\w]", "", base)


def group(s: str | None) -> str:
    """The key two names share when they are the same name (for grouping)."""
    base, txt = keys(s)
    return txt or base


def same(a: str | None, b: str | None) -> bool:
    ab, at = keys(a)
    bb, bt = keys(b)
    if not ab or not bb:
        return False
    return ab == bb or (bool(at) and at == bt)


def in_text(name: str | None, text: str | None) -> bool:
    """The name appears somewhere in the text."""
    base, txt = keys(name)
    text_base, text_txt = keys(text)
    if not base or not text_base:
        return False
    return (len(txt) >= 2 and bool(text_txt) and txt in text_txt) or base in text_base


@dataclass
class Found:
    hits: set[str] = field(default_factory=set)         # group() of every dish the text names
    attached: list[str] = field(default_factory=list)   # its name is in there, but run together with other characters
    abbreviated: list[str] = field(default_factory=list)   # a part of the text is a part of its name


# A number (or a letter) that begins an item of a list: "1. ", "2、", "一、", "A)".
_NUMBER = re.compile(r"(\d{1,2}|[一二三四五六七八九十]{1,2}|[A-Za-z])[ \t]?([.．、)）:：])(?!\d)")
_CJK_NUMBERS = "一二三四五六七八九十"
_KEYCAP = "⃣"


def _unseen(ch: str) -> bool:
    """Takes no room in the text: zero-width characters, byte order marks, variation selectors."""
    return unicodedata.category(ch) == "Cf" or "︀" <= ch <= "️"


def _numbered(ch: str) -> bool:
    """A number drawn as a sign of its own: ① ⑴ ⒈ ❶ ㊀ and the like."""
    return any(a <= ch <= b for a, b in ("①⓿", "❶➓", "㈠㈩", "㉑㉟",
                                         "㊀㊉", "㊱㊿"))


def _bracket(ch: str) -> bool:
    return ch == '"' or unicodedata.category(ch) in ("Ps", "Pe", "Pi", "Pf")


class _Text:
    """The text as matched: blanks and unseen characters dropped, case folded, remembering where the
    blanks, the lines and the numbers of a list were."""

    def __init__(self, text: str):
        text = "".join(c for c in text if not _unseen(c))
        chars: list[str] = []
        at: list[int] = []                  # position in the text -> position here
        self.gap: set[int] = set()          # a blank stood before this position
        self.starts = {0}                   # a line begins at this position
        for ch in text:
            at.append(len(chars))
            if ch.isspace():
                self.gap.add(len(chars))
                if ch in "\r\n":
                    self.starts.add(len(chars))
            else:
                chars.extend(ch.casefold())
        self.chars = "".join(chars)
        named = False                       # a character of a name stood before, on this line
        self.bullet = [False] * len(chars)
        for i, ch in enumerate(chars):
            named = named and i not in self.starts
            self.bullet[i] = not named
            named = named or (ch.isalnum() and not _numbered(ch))
        words = [i for i, ch in enumerate(chars) if ch.isalnum() and not _numbered(ch)]
        self.first, self.last = (words[0], words[-1]) if words else (len(chars), -1)
        self.numbers = self._list_numbers(text, at)

    def _list_numbers(self, text: str, at: list[int]) -> set[int]:
        """Positions where the number of a list item begins. At the start of a line, always. Later in
        a line only as a part of 1, 2, … whose 1 stands at the start of a line or after a mark: in
        「煎蛋1、炒包菜2」 the numbers are how many."""
        out: set[int] = set()
        run: list[int] = []
        prev = None
        for m in _NUMBER.finditer(text):
            i, word = at[m.start()], m.group(1)
            start = i in self.starts
            if start:
                out.add(i)
            kind = "n" if word.isdigit() else "c" if word[0] in _CJK_NUMBERS else "a"
            value = (int(word) if kind == "n" else _CJK_NUMBERS.index(word) + 1 if kind == "c" and len(word) == 1
                     else ord(word.lower()) - 96 if kind == "a" else 0)
            if m.start() and (text[m.start() - 1].isascii() and text[m.start() - 1].isalnum()):
                continue                    # the end of a longer number or word
            if run and prev == (kind, m.group(2), value - 1):
                run.append(i)
                out.update(run)
            elif value == 1 and (start or unicodedata.category(self.chars[i - 1])[0] == "P"):
                run = [i]
            else:
                run = []
            prev = (kind, m.group(2), value)
        return out

    def _latin(self, i: int) -> bool:
        return 0 <= i < len(self.chars) and self.chars[i].isascii() and self.chars[i].isalnum()

    def _cut(self, i: int) -> bool:
        """An English word ends (or begins) between positions i-1 and i."""
        return i in self.gap or not (self._latin(i - 1) and self._latin(i))

    def joiner(self, i: int, *, ending: bool) -> str:
        """The joining word that ends at i (or, ending=False, begins there) and has something on its
        other side; "" when there is none."""
        for w in JOINERS:
            a, b = (i - len(w), i) if ending else (i, i + len(w))
            if a >= 0 and self.chars[a:b] == w and (not w.isascii() or (self._cut(a) and self._cut(b))):
                if self.first < a if ending else self.last >= b:
                    return w
        return ""

    def mark(self, i: int) -> bool:
        """Position i holds punctuation, a symbol, an emoji or a number drawn as a sign. Not one of
        INNER_MARKS, unless it is a bullet, nor an apostrophe inside an English word."""
        ch = self.chars[i]
        if ch in INNER_MARKS:
            return self.bullet[i]
        if ch in APOSTROPHES and self._latin(i - 1) and self._latin(i + 1) and not {i, i + 1} & self.gap:
            return False
        return (unicodedata.category(ch)[0] in "PS" or ch == _KEYCAP or _numbered(ch)
                or (ch.isdigit() and self.chars[i + 1:i + 2] == _KEYCAP))

    def edge(self, i: int, *, left: bool) -> bool:
        """Nothing of a dish's name goes on past position i: the edge of the text, a joining word, a
        mark, or (to the right) the next number of a list."""
        if i <= 0 if left else i >= len(self.chars):
            return True
        return (bool(self.joiner(i, ending=left)) or self.mark(i - 1 if left else i)
                or (not left and i in self.numbers))

    def spans(self, name: str):
        """Where the name stands in the text, not running over the end of a line."""
        base, txt = keys("".join(c for c in name if not _unseen(c)))
        lines = sorted(self.starts)
        for k in dict.fromkeys((base, txt) if len(txt) >= 2 else (base,)):
            i = self.chars.find(k) if k else -1
            while i >= 0:
                j = bisect.bisect_right(lines, i)
                if j == len(lines) or lines[j] >= i + len(k):
                    yield i, i + len(k)
                i = self.chars.find(k, i + 1)


def _core(s: str | None) -> str:
    """The words of a name with what parts them: brackets and quotes of any shape are one, everything
    else (punctuation, an emoji, the end of a line) is itself. Marks at either end, blanks,
    INNER_MARKS and apostrophes are left out."""
    out: list[str] = []
    part: list[str] = []
    for ch in s or "":
        if ch in "\r\n":
            part.append("\n")
        elif ch.isspace() or _unseen(ch) or ch in INNER_MARKS + APOSTROPHES:
            continue
        elif ch.isalnum() or ch == "_":
            if out:
                out.extend(part)
            part = []
            out.append(ch.casefold())
        else:
            part.append("|" if _bracket(ch) else ch)
    return "".join(out)


def whole(name: str, text: str | None) -> bool:
    """The whole text is this name. With something between its words the text is a list or two things
    (咕噜肉、炒包菜 and 「咕噜肉」「炒包菜」 are not 咕噜肉炒包菜), unless the name is parted the same way."""
    core = _core(text)
    return same(name, text) and (core == keys(core)[1] or core == _core(name))


def find(dishes, text: str | None) -> Found:
    """Which of these dishes does the text name?

    The whole text is one dish's name: that dish and no other. Otherwise the names are looked for in
    the text, longer ones first, and characters taken by one are not there for another (番茄蛋花汤 is
    not also 蛋花汤). A name found counts only when it stands on its own: on each side there is an
    edge (:meth:`_Text.edge`) or another dish that counts. A blank is not an edge: "tomato soup" does
    not name "soup". Every other name that looks like it is for a hint, and is never eaten."""
    out = Found()
    names = list(dict.fromkeys(n for n in dishes if keys(n)[0]))
    if any(whole(n, text) for n in names):
        out.hits.add(group(text))
        return out
    tx = _Text(text or "")
    n_chars = len(tx.chars)
    taken = [False] * n_chars
    found: list[tuple[int, int, str]] = []
    for a, b, name in sorted(((a, b, n) for n in names for a, b in tx.spans(n)), key=lambda x: (x[0] - x[1], x[0])):
        if not any(taken[a:b]):
            taken[a:b] = [True] * (b - a)
            found.append((a, b, name))
    # Dishes written one right after another stand or fall together.
    found.sort()
    runs: list[list[tuple[int, int, str]]] = []
    for f in found:
        if runs and runs[-1][-1][1] == f[0]:
            runs[-1].append(f)
        else:
            runs.append([f])
    failed: list[tuple[int, int, str]] = []
    for run in runs:
        if tx.edge(run[0][0], left=True) and tx.edge(run[-1][1], left=False):
            out.hits.update(group(name) for _a, _b, name in run)
        else:
            failed += run
    seen = set(out.hits)
    for _a, _b, name in sorted(failed, key=lambda x: (x[0] - x[1], x[0])):
        if group(name) not in seen:
            seen.add(group(name))
            out.attached.append(name)
    pieces: set[str] = set()
    cur: list[str] = []
    i = 0
    while i <= n_chars:
        w = tx.joiner(i, ending=False) if i < n_chars and not taken[i] else ""
        if i == n_chars or taken[i] or w or tx.mark(i):
            pieces.add(keys("".join(cur))[1])
            cur = []
            i += max(1, len(w))
        else:
            cur.append(tx.chars[i])
            i += 1
    for name in names:
        if group(name) not in seen and any(len(x) >= NEAR_MIN and x in keys(name)[1] for x in pieces):
            seen.add(group(name))
            out.abbreviated.append(name)
    return out
