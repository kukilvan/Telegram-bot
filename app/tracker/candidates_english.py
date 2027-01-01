"""The candidate rules of an English post (pure, 8.2 and 8.3 of stage 8.2): capitals do not stop a sentence of Latin
letters, so a name is a run of capitalised words the sentence lets through.

- A run is words with a capital letter or a digit joined by a space, `: `, ` - ` or `&`; inside it may stand `of`, `the`,
  `in the`, and `and` after a colon («Avatar: Fire and Ash»). A full stop ends it, but that of an abbreviation.
- In the middle of a sentence a capital is part of a name whatever the word («Breaking Bad») but a month, a day or «I».
  At the start of a sentence and anywhere in a headline a common word is not («New», «Announced»).
- Off its ends go the owner in front («Christopher Nolan's»), the season, the episode, the edition, the platform and the
  word «Trailer».
- A quote is a name when it is written as one.

A title with `and` or another joining word outside a subtitle is split unless it is quoted, bold or a hashtag (KI-123).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.tracker.candidate_pool import (
    AFTER_KIND_WORD_BONUS, AFTER_MARKER_PENALTY, FIRST_LINE_BONUS, LATIN, LONE_WORD_PENALTY, PLATFORM_WORD,
    QUOTE_AFTER_MARKER, SHOP_WORD, STOP_KEYS, SUBJECT_PENALTY, Found, LineNames, Pool, name_key, trim,
)
from app.tracker.candidate_words import (
    ENGLISH_COMMON_WORDS, ENGLISH_COUNT_WORDS, ENGLISH_DATE_WORDS, ENGLISH_JOINING_WORDS, ENGLISH_KIND_PHRASES,
    ENGLISH_KIND_WORDS, ENGLISH_LONE_WORDS, ENGLISH_MAKING, ENGLISH_MARKERS, ENGLISH_NOT_OWNERS, ENGLISH_OWNERS,
    ENGLISH_PIECES, ENGLISH_SERVICE_WORDS, ENGLISH_TELLING, ENGLISH_TELLING_WHAT,
)

MIN_SERVICE_WORDS = 3  # an English post has at least so many
QUOTE = 10
BEFORE_KIND_WORD_BONUS = 2  # «the Fallout series»
OPENING_WORD_PENALTY = 3  # one word at the start of a sentence has its capital from there
QUOTE_WORDS = 8  # a longer quote is somebody's words
HEADLINE_WORDS = 4  # a shorter line is no headline, unless it is in capitals throughout
HEADLINE_SHARE = 0.75  # of its words, joining ones not counted, are capitalised
SHORT_WORD = 3  # one word of so few letters is a name only in the first line

_WORD = re.compile(r"(?<![\w$€£@#])[^\W_][\w'’.&+]*(?:-[\w'’]+)*(?:\|\w+)?")
_JOINS = re.compile(r":?\s+|\s+[-–]\s+|\s+&\s+")
_OPENS = re.compile(r"[^\w\s,'’&/$€£#@%+)\]}-]|\s[-–]\s")  # a colon, a quote, a dash, an emoji: a new phrase begins
_NUMBER = re.compile(r"\d+(?:\.\d+)?\.?")
_YEAR = re.compile(r"(?:19|20)\d\d")
_ABBREVIATIONS = frozenset(("mr", "mrs", "ms", "dr", "st", "jr", "sr", "vs", "vol", "pt", "ep", "bros"))
_INSIDE = frozenset(((), ("of",), ("the",), ("of", "the"), ("in", "the")))  # the joining words that stand inside a run
_AFTER_COLON = frozenset((("and",), ("and", "the")))
_CONNECTORS = frozenset(word for words in (*_INSIDE, *_AFTER_COLON) for word in words)

_QUOTE = re.compile(r"[«\"“„]([^«»\"“”„]{1,80})[»\"”“]|(?<!\w)['‘]((?:[^'‘’\"“”]|(?<=\w)['’](?=\w)){1,80})['’](?!\w)")
# from 0 to 10: «12/10» is a day
_SCORE = re.compile(r"(?:\s*[-–—:]\s*)?(?<![\d.,/])(?:10|\d)(?:[.,]\d+)?\s*/\s*10\b(?!/)")
_AFTER_KIND_WORD = re.compile(rf"\b(?:{ENGLISH_KIND_WORDS}|{ENGLISH_KIND_PHRASES})\s+$", re.I)
_BEFORE_KIND_WORD = re.compile(rf"\s+(?:{ENGLISH_KIND_WORDS}|franchise|universe|season \w+)\b", re.I)
_BEFORE_SEASON = re.compile(r"\s+season \w+", re.I)
_AFTER_MARKER = re.compile(rf"\b(?:{ENGLISH_MARKERS})\s+(?:the\s+)?$", re.I)
_TELLING = re.compile(
    rf"(?:,)?\s+(?:also\s+|just\s+|finally\s+|officially\s+)*(?:(?:{ENGLISH_TELLING})\b|"
    rf"(?:(?:has|have|had)\s+)?(?:already\s+|just\s+|finally\s+|officially\s+|recently\s+)*(?:{ENGLISH_TELLING_WHAT})\b"
    r"(?!\s*(?:[.,!?;:]|$|(?:on|for|in|at|to|by|as|from|today|now|worldwide|this|next|last|earlier|yesterday|back)\b))|"
    rf"(?:is|are)\s+(?:also\s+|now\s+|already\s+|still\s+|currently\s+)*(?:{ENGLISH_MAKING})\b)",
    re.I,
)
_PIECE_OF = re.compile(r"(?:season|episode|part|chapter)\s+\S+\s+of\s+", re.I)
_OWNER = re.compile(r"([^:]+?)(?:['’]s|s['’])\s+(?=\S)")
_NUMERAL = r"(?:\d+|[IVX]+|One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten)\b"
_END = re.compile(
    rf"[\s:–-]+(?:Season\s+{_NUMERAL}|Episode\s+\d+|S\d+(?:E\d+)?\b|(?:Game of the Year|[\w'’]+)\s+Edition\b|"
    r"(?:(?:The|Official|Final|First|New|Launch|Gameplay|Story|Reveal)\s+)*(?:Trailer|Teaser|DLC)\b).*$",
    re.I,
)
_OWNER_KEYS = STOP_KEYS | {name_key(name) for name in ENGLISH_OWNERS}


@dataclass(frozen=True)
class _Word:
    """A word of a line: its text and place, whether it may go on the run of the word before it (`joins`, `colon`: after
    one), whether a sentence or only a phrase (after a colon, a dash, an emoji) begins with it."""

    text: str
    start: int
    end: int
    joins: bool
    colon: bool
    sentence: bool
    phrase: bool
    counts: bool  # a number that counts what follows it

    @property
    def key(self) -> str:
        return self.text.rstrip(".").replace("’", "'").lower()

    @property
    def number(self) -> bool:
        return _NUMBER.fullmatch(self.text) is not None

    @property
    def capital(self) -> bool:
        """Written as a word of a name: a capital letter first, or a number («4K» too, «20th» not)."""
        if self.number:
            return not self.counts
        return self.text[0].isupper() or self.text[0].isdigit() and not any(char.islower() for char in self.text)

    @property
    def dated(self) -> bool:
        return self.key in ENGLISH_DATE_WORDS or self.key.split("'")[0] == "i"

    @property
    def common(self) -> bool:
        return self.key in ENGLISH_COMMON_WORDS


def _ends_sentence(word: str) -> bool:
    """Whether the full stop a word is written with ends the sentence: not that of «Mr.», «R.R.», «S.T.A.L.K.E.R.»."""
    last = word.rstrip(".").rsplit(".", 1)[-1]
    return word.endswith(".") and last.lower() not in _ABBREVIATIONS and not (len(last) == 1 and last.isalpha())


def _words(line: str) -> list[_Word]:
    words: list[_Word] = []
    found = list(_WORD.finditer(line))
    headline = is_headline(line)
    for number, match in enumerate(found):
        before = words[-1] if words else None
        gap = line[before.end : match.start()] if before else ""
        stopped = before is None or _ends_sentence(before.text) or re.search(r"[!?…]", gap) is not None
        following = found[number + 1].group(0) if number + 1 < len(found) else ""
        named = following[:1].isupper() and not headline  # «28 Years Later»; in a headline «20 Million Copies» too
        words.append(_Word(
            match.group(0), match.start(), match.end(),
            joins=not stopped and _JOINS.fullmatch(gap) is not None,
            colon=gap.startswith(":"),
            sentence=stopped,
            phrase=stopped or _OPENS.search(gap) is not None,
            counts=line.startswith("%", match.end()) or not named and following.lower() in ENGLISH_COUNT_WORDS,
        ))
    return words


def is_post(lines: Sequence[str]) -> bool:
    """Whether the lines, of Latin letters, are an English post: a few service words, and something told — not names
    alone («Rick and Morty», «The Boys»), where every word is capitalised or joins two that are."""
    words = [match.group(0) for line in lines for match in _WORD.finditer(line)]
    served = [word.lower() for word in words if word.lower() in ENGLISH_SERVICE_WORDS]
    told = any(word not in ENGLISH_JOINING_WORDS for word in served) or any(
        word[0].islower() and word not in ENGLISH_JOINING_WORDS for word in words
    )
    return len(served) >= MIN_SERVICE_WORDS and told


def is_headline(line: str) -> bool:
    """A line in capitals throughout, or one of four words or more with three quarters of them capitalised."""
    if line.isupper():
        return True
    words = [word for word in _WORD.findall(line) if word.lower() not in ENGLISH_JOINING_WORDS]
    capital = sum(1 for word in words if not word[0].islower())
    return len(words) >= HEADLINE_WORDS and capital >= HEADLINE_SHARE * len(words)


def is_title(text: str) -> bool:
    """Whether a whole piece (a quote, a bold piece) is written as a name: every word but the joining ones capitalised,
    no common word at its start nor, in a longer one, at its end («Hades II Out Now»), one sentence, nothing to cut."""
    words = _words(text)
    named = [word for word in words if word.key not in ENGLISH_JOINING_WORDS]
    if not named or len(words) > QUOTE_WORDS or not all(word.capital for word in named):
        return False
    if any(word.sentence for word in words[1:]) or _END.search(text):
        return False
    return len(words) == 1 or words[-1].key not in ENGLISH_COMMON_WORDS


def scan(pool: Pool, lines: Sequence[str]) -> list[Found]:
    """The names the rules find in the lines, added to the pool, each with its place. The first line is the first one
    with a name in it: «BREAKING 🚨», «NEW KEY VISUAL» and «the wait is over» are not yet it."""
    found: list[Found] = []
    at, first_line = 0, True
    for line in lines:
        read = _read_part(line)
        names = LineNames(pool, read, at)
        named = _scan_line(names, first_line)
        found += names.found
        first_line = first_line and not named
        at += len(line) + 1
    return found


def _read_part(line: str) -> str:
    """What is read of a line: of one with a score the part before its dash («Gothic 1 Remake – 9/10»), nothing when no
    dash stands there; nothing of a lone label («Main:»)."""
    if score := _SCORE.search(line):
        return line[: score.start()] if re.search(r"[-–—:]", score.group(0)) else ""
    return "" if line.endswith(":") and len(line.split()) == 1 else line


def _scan_line(names: LineNames, first_line: bool) -> bool:
    """Whether a quote or a run of the line gave a name; a hashtag alone does not count."""
    line = names.line
    bonus = FIRST_LINE_BONUS if first_line else 0
    taken = []
    for quote in _QUOTE.finditer(line):
        group = 1 if quote.group(1) is not None else 2
        text = _END.sub("", quote.group(group))
        if not is_title(text):
            continue  # somebody's words: the runs inside are read as the rest of the line
        taken.append(quote.span())
        weight = QUOTE_AFTER_MARKER if _AFTER_MARKER.search(line[: quote.start()]) else QUOTE + bonus
        names.add(text, weight, quote.start(group), first=quote.start(), strong=True)
    quoted = len(names.found)
    taken += names.add_hashtags()
    tagged = len(names.found) - quoted
    words, headline = _words(line), is_headline(line)
    for first, last in _runs(words, headline):
        if any(start < words[last].end and words[first].start < end for start, end in taken):
            continue
        _add_run(names, words[first], words[last], first_line)
    return len(names.found) > tagged


def _runs(words: Sequence[_Word], headline: bool) -> list[tuple[int, int]]:
    """The runs of a line, each as the numbers of its first and last word."""
    runs, at = [], 0
    while at < len(words):
        if not _begins(words, at, headline):
            at += 1
            continue
        last, colon = at, False
        while (following := _goes_on(words, last, headline, colon)) is not None:
            colon = colon or any(word.colon for word in words[last + 1 : following + 1])
            last = following
        runs.append((at, last))
        at = last + 1
    return runs


def _begins(words: Sequence[_Word], at: int, headline: bool) -> bool:
    """Whether a run begins with this word."""
    word = words[at]
    after = words[at + 1] if at + 1 < len(words) and words[at + 1].joins else None
    if not word.capital or word.dated:
        return False
    if word.key in ("the", "a", "an"):  # only before a name: «The Witcher», no «The first»
        return after is not None and after.capital and not after.number and not after.dated and not after.common
    if word.number:  # «7 Days to Die»; no «season 3 of», «December 11», «2027 Hades»
        counted = at > 0 and (words[at - 1].key in ENGLISH_PIECES or words[at - 1].dated)
        year = _YEAR.fullmatch(word.text) is not None and not (after is not None and after.colon)
        named = after is not None and after.capital and not after.dated and (after.colon or not after.common)
        return named and not counted and not year
    shouted = word.common and len(word.text) > 1 and word.text.isupper()  # «GAME NEWS: Hades II is out»
    if not headline and not word.phrase and not shouted:
        return True
    if word.key in ENGLISH_LONE_WORDS:  # «Breaking Bad», no «BREAKING: …» and no «Final trailer»
        return after is not None and not after.colon and not (after.capital and after.common)
    return not word.common


def _goes_on(words: Sequence[_Word], last: int, headline: bool, colon: bool) -> int | None:
    """The next capitalised word of a run that has come to `last`, right after it or after joining words; None — the
    run ends. `colon`: the run has one already."""
    between: list[str] = []
    for at in range(last + 1, len(words)):
        word = words[at]
        if not word.joins:
            return None
        colon = colon or word.colon
        if word.key in _CONNECTORS and (headline or not word.capital):
            between.append(word.key)
            continue
        numeral = word.key == "i" and words[last].key in ENGLISH_PIECES  # «Part I»
        if not word.capital or word.dated and not numeral or headline and word.common or between and word.number:
            return None
        allowed = _INSIDE | _AFTER_COLON if colon else _INSIDE
        return at if tuple(between) in allowed else None
    return None


def _add_run(names: LineNames, first: _Word, last: _Word, first_line: bool) -> None:
    """The name of a run, cut at both ends and weighed; a run that is no name adds nothing."""
    line = names.line
    text, start = _without_owner(line[first.start : last.end], first.start)
    after = line[last.end :]
    if first.phrase and re.match(r"An?\s", text) and (len(text.split()) < 3 or _BEFORE_KIND_WORD.match(after)):
        lead = text.index(" ") + 1  # «A Fallout movie»; «A Quiet Place» stays
        text, start = text[lead:], start + lead
    name = _END.sub("", text)
    seasoned = name != text or _BEFORE_SEASON.match(after) is not None  # only a title has seasons and editions
    name = _without_platform(name)
    words = name.split()
    if not words or not re.search(r"[^\W\d_]", name):
        return
    lone = len(words) == 1
    if lone and (trim(name).lower() in ENGLISH_LONE_WORDS or not first_line and len(trim(name)) <= SHORT_WORD):
        return
    opening = lone and first.sentence and start == first.start
    if opening and not first_line and not seasoned:
        return
    before = line[:start]
    weight = LATIN + (FIRST_LINE_BONUS if first_line else 0)
    weight += AFTER_KIND_WORD_BONUS if _AFTER_KIND_WORD.search(before) else 0
    weight += BEFORE_KIND_WORD_BONUS if _BEFORE_KIND_WORD.match(after) else 0
    weight -= AFTER_MARKER_PENALTY if _AFTER_MARKER.search(before) else 0
    weight -= SUBJECT_PENALTY if not _ends_sentence(last.text) and _TELLING.match(after) else 0
    if lone:
        weight -= OPENING_WORD_PENALTY if opening else LONE_WORD_PENALTY
    names.add(name, weight, start)


def _without_owner(text: str, start: int) -> tuple[str, int]:
    """A run without the piece it is of («Season 3 of Silo») and without its owner, and the place where the rest starts:
    a possessive of two words or more, one before «The», or that of a shop or a service."""
    if piece := _PIECE_OF.match(text):
        text, start = text[piece.end() :], start + piece.end()
    owner = _OWNER.match(text)
    if owner is None:
        return text, start
    words = owner.group(1).split()
    of_a_person = len(words) >= 2 and words[0].lower() not in ENGLISH_NOT_OWNERS
    if of_a_person or text.startswith("The ", owner.end()) or name_key(owner.group(1)) in _OWNER_KEYS:
        return text[owner.end() :], start + owner.end()
    return text, start


def _without_platform(name: str) -> str:
    """A run up to the first platform in it («Hades II PS5»); nothing of one that begins with a platform or a shop."""
    words = list(re.finditer(r"\S+", name))
    if len(words) > 1 and SHOP_WORD.fullmatch(words[0].group(0)):
        return ""
    for word in words:
        if PLATFORM_WORD.fullmatch(trim(word.group(0))):
            return name[: word.start()]
    return name
