"""Name candidates of an inbox item (spec 3 and 4 of stage 6.4, section 2 of 9.2b), pure: no database, no network, no
clock.

The rules pick the names that may be the title out of what the owner sent: cleaning line by line, the kinds of
candidates with their weights (a name message, an episode line, a bold piece, a Latin run, a quote, a hashtag, a Cyrillic
name after a kind word, a capitalised Russian name in the middle of a sentence, the slug of a link, the fallback of the
first line), the names that are never a title, merging into a longer name, the years, and the query «Найти» searches by.
One name key (`name_key`) compares every two names here. The links of an item are read by `candidate_links`; looking
them up is the work of `offers`.

Counting: a weight is added to a name every time a rule finds it. A name found again in the text by a Latin run, a quote,
a hashtag, a Cyrillic name after a kind word or a middle name adds 2 per extra time; a bold piece, a name message, an
episode head, a slug and the fallback are the same occurrence as the text they come from and add only their weight.

A bold piece is a name as a whole when it has at most `BOLD_WORDS` words and no other rule finds a shorter name inside
it. Any other bold piece is split: it is no name itself, and each name found inside it gets `BOLD_INSIDE`.
"""

import re
from dataclasses import dataclass, field

from app.tracker.candidate_links import URL, link_slugs
from app.tracker.candidate_words import COMMON_WORDS, COUNT_WORDS, KIND_WORDS, MARKERS, NOT_VERBS, STOP_NAMES
from app.tracker.name_forms import normal
from app.tracker.text import key

NAME_MESSAGE_WORDS = 8  # a name message is one line of at most this many words; a longer name is no name
QUERY_LENGTH = 60  # characters of the text «Найти» searches by when no candidate was found, cut at a word
BOLD_WORDS = 6  # a longer bold piece is never a name as a whole
SENTENCE_END_LETTERS = 4  # a full stop ends a Latin run after a word with at least this many letters: «Engine.», no «Mr.»
MAX_CYRILLIC_WORDS = 6
MAX_MIDDLE_WORDS = 4  # a run of capitalised Russian words in the middle of a sentence

WHOLE, EPISODE_HEAD, SLUG, BOLD, QUOTE, QUOTE_AFTER_MARKER, LATIN, CYRILLIC, HASHTAG, MIDDLE, FALLBACK = (
    100, 50, 50, 8, 3, 0.5, 6, 5, 3, 2, 1,
)
FIRST_LINE_BONUS = 4  # a Latin run, or a quote that starts the line
AFTER_KIND_WORD_BONUS = 4
BOLD_INSIDE = 4  # a name inside a bold piece that is split
AFTER_MARKER_PENALTY = 5
SUBJECT_PENALTY = 6  # the subject of a plural verb is a studio or a person: «Team Cherry показали»
LONE_WORD_PENALTY = 1
REPEAT_BONUS = 2

_INVISIBLE = re.compile("[​-‏⁠﻿ㅤᅟᅠ­]")
_SIGNATURE = re.compile(r"подписаться|подпишись|підписатись|subscribe", re.I)
_HANDLE = re.compile(r"(?<!\w)@\w+")
_SCORE_LINE = re.compile(r"\d+(?:[.,]\d+)?\s*/\s*10\b|\b(?:бал|балл|балів|бали|баллов|points)\b", re.I)
_YEAR = re.compile(r"(?<!\d)(19[5-9]\d|20\d\d)(?!\d)")

_LATIN_WORD = r"[A-Za-z0-9][A-Za-z0-9'’.&+]*(?:-[A-Za-z0-9'’]+)*"
# an episode, a season or a part: the number before it counts the piece, it is no part of the name (review 9.1d, F1)
_PIECE_WORD = r"(?i:сери|сері|епізод|эпизод|episode|ep(?![A-Za-z])|сезон|season|част|part(?![A-Za-z]))"
# words join by a space, `: ` (a number joins too, «Fallout: 76», unless it counts something: «Bleach: 3 серия»,
# «Hades: 2 дня», «Elden Ring: 10 из 10») and ` - `
_COUNTED = rf"\d+(?:[.,]\d+)?\s*(?:{_PIECE_WORD}|(?i:{COUNT_WORDS}))"
_LATIN_RUN = re.compile(rf"{_LATIN_WORD}(?:(?::\s+(?!{_COUNTED})|\s+[-–]\s+|\s+){_LATIN_WORD})*")
_LATIN_WORDS = re.compile(_LATIN_WORD)
_FROM = re.compile(r"from(?::\s+|\s+[-–]\s+|\s+)", re.I)
_QUOTE = re.compile(r"[«\"“„]([^«»\"“”„]{1,80})[»\"”“]")
_HASHTAG = re.compile(r"(?<![\w#&])#(\w{2,})")
# where the words of a hashtag meet: «HollowKnight», «XCOMEnemy»
_HUMP = re.compile(r"(?<=[a-zа-я\u0451іїєґ])(?=[A-ZА-ЯЁІЇЄҐ])|(?<=[A-ZА-ЯЁІЇЄҐ])(?=[A-ZА-ЯЁІЇЄҐ][a-zа-я\u0451іїєґ])")
_EPISODE_HEAD = re.compile(r"^(.+?):\s*\d+\s*(?:сери\w*|сері[яюї]\w*|епізод\w*|эпизод\w*)", re.I)
_PLATFORM_WORD = re.compile(r"xbox|nintendo|playstation|ps\d+|switch", re.I)
_SHOP_WORD = re.compile(r"steam|quest", re.I)  # dropped as the start of a run only when a word follows
_ENGINE = re.compile(r"(?:^| )engine(?: \d+)*$")  # of a name key: «Rust Engine», «Source Engine 2»

_AFTER_KIND_WORD = re.compile(rf"\b(?:{KIND_WORDS})\s*$", re.I)
_AFTER_MARKER = re.compile(rf"\b(?:{MARKERS})\s*$", re.I)
_CYRILLIC_NAME = re.compile(rf"\b(?:{KIND_WORDS})\s+((?-i:[А-ЯЁІЇЄҐ])[^.,!?:;—–(#]*)", re.I)
# a capitalised Russian word, then lower case: «АНОНС» is no name; after a hyphen it goes on in any case: «Человек-паук»;
# a run is such words one space apart
_CAPITAL_WORD = (
    r"[А-ЯЁІЇЄҐ](?:[а-я\u0451іїєґ]|['’ʼ](?=[а-я\u0451іїєґ]))+"
    r"(?:-(?:[А-ЯЁІЇЄҐа-я\u0451іїєґ]|['’ʼ](?=[а-я\u0451іїєґ]))+)*"
)
_CAPITAL_RUN = re.compile(rf"(?<!\w){_CAPITAL_WORD}(?: {_CAPITAL_WORD})*(?!\w)")
_CAPITAL_WORDS = re.compile(_CAPITAL_WORD)
_SENTENCE_START = re.compile(r"(?:^|[.!?…])[\W_]*$")  # nothing but emoji, dashes, quotes and spaces after a stop
# after a name: a verb in the plural, «уже» or «официально» between
_PLURAL_VERB = re.compile(
    rf"\s+(?:(?:уже|официально)\s+)*(?!(?:{NOT_VERBS})\b)(?=\w{{3}})[а-я\u0451іїєґ]*(?:ли|лись|ют|ят|ются|ятся)\b", re.I
)


@dataclass(frozen=True)
class Candidate:
    """A name the rules picked: the writing of its first appearance, its weight, where it first stands in the cleaned
    text (a count of characters); `strong` — a quote or a whole bold piece (its record may be a weak variant, 4.5)."""

    name: str
    weight: float
    first: int
    strong: bool = field(default=False, compare=False)


def name_key(name: str) -> str:
    """How two names are compared: `text.key`, then every run of characters that are not letters or digits is one
    space, outer spaces off («Control: Resonant» and «Control Resonant» are one key)."""
    return re.sub(r"[\W_]+", " ", key(name)).strip()


_STOP_KEYS = frozenset(name_key(name) for name in STOP_NAMES)
_COMMON_KEYS = frozenset(name_key(word) for word in COMMON_WORDS)


def years(text: str) -> tuple[int, ...]:
    """Every year 1950–2099 written in the text, each once, the earliest first."""
    return tuple(sorted({int(year) for year in _YEAR.findall(text)}))


def _lines(text: str) -> list[str]:
    """Lines of the text without invisible characters, the signature of a channel, URLs and handles; empty lines go."""
    lines = []
    for line in _INVISIBLE.sub("", text).splitlines():
        if _SIGNATURE.search(line):
            continue
        line = " ".join(_HANDLE.sub(" ", URL.sub(" ", line)).split())
        if line:
            lines.append(line)
    return lines


def _readable(line: str) -> bool:
    """False for a press score («9/10», «85 балів») and a lone label left of a link («Main:»)."""
    if _SCORE_LINE.search(line):
        return False
    return not (line.endswith(":") and len(line.split()) == 1)


def _trim(raw: str) -> str:
    return re.sub(r"^[\W_]+|[\W_]+$", "", " ".join(raw.split()))


Found = tuple[str, int, int]  # a name found in the text: its key and the places its trimmed writing starts and ends


class _Pool:
    """The names found so far, by name key."""

    def __init__(self) -> None:
        self.names: dict[str, list] = {}  # key -> [name, weight, first, appearances, strong]

    def add(
        self, raw: str, weight: float, at: int, *, again: bool = True, any_case: bool = False, strong: bool = False
    ) -> str | None:
        """The key of the name added, None for one that is never a title. `any_case`: a name need not have a capital or
        a digit (a name message, a slug, the fallback)."""
        name = _trim(raw)
        name_k = name_key(name)
        if len(name_k) < 2 or name_k.replace(" ", "").isdigit() or name_k in _STOP_KEYS or _ENGINE.search(name_k):
            return None
        if len(name.split()) > NAME_MESSAGE_WORDS:
            return None
        if not any_case and not any(char.isupper() or char.isdigit() for char in name):
            return None
        entry = self.names.setdefault(name_k, [name, 0.0, at, 0, False])
        entry[1] += weight
        entry[2] = min(entry[2], at)
        entry[3] += 1 if again else 0
        entry[4] = entry[4] or strong
        return name_k

    def merge_into_longer(self) -> None:
        """A name whose words stand inside a longer one is that longer name: its appearances count for it."""
        for short in sorted(self.names, key=lambda k: -len(k.split())):
            for longer in sorted(self.names, key=lambda k: -len(k.split())):
                if longer in self.names and len(longer.split()) > len(short.split()) and f" {short} " in f" {longer} ":
                    self.names[longer][3] += self.names[short][3]
                    self.names[longer][2] = min(self.names[longer][2], self.names[short][2])
                    del self.names[short]
                    break

    def ranked(self) -> list[Candidate]:
        found = [
            Candidate(name, weight + REPEAT_BONUS * max(0, count - 1), first, strong)
            for name, weight, first, count, strong in self.names.values()
        ]
        return sorted(found, key=lambda c: (-c.weight, c.first))


def _scan_line(pool: _Pool, line: str, at: int, first_line: bool) -> list[Found]:
    """The names the rules find in a line that stands at `at`, added to the pool."""
    found: list[Found] = []

    def add(
        raw: str, weight: float, start: int, *, first: int | None = None, again: bool = True, strong: bool = False
    ) -> None:
        added = pool.add(raw, weight, at + (start if first is None else first), again=again, strong=strong)
        if added is not None:
            lead = re.match(r"[\W_]*", raw).end()
            found.append((added, at + start + lead, at + start + len(re.sub(r"[\W_]+$", "", raw))))

    head = _EPISODE_HEAD.match(line)
    if head:
        add(head.group(1), EPISODE_HEAD, 0, again=False)
    quotes = []
    for quote in _QUOTE.finditer(line):
        quotes.append(quote.span())
        if _AFTER_MARKER.search(line[: quote.start()]):
            weight = QUOTE_AFTER_MARKER
        else:
            starts_line = first_line and not re.search(r"\w", line[: quote.start()])
            weight = QUOTE + (1 if starts_line else 0)
        add(quote.group(1), weight, quote.start(1), first=quote.start(), strong=True)
    tags = []
    for tag in _HASHTAG.finditer(line):
        tags.append(tag.span())
        name = " ".join(_HUMP.sub(" ", tag.group(1).replace("_", " ")).split())
        if (added := pool.add(name, HASHTAG, at + tag.start(1))) is not None:
            found.append((added, at + tag.start(1), at + tag.end(1)))
    taken = [*quotes, *tags]  # what is inside belongs to the quote or the hashtag: no Latin run of its own
    for run in _LATIN_RUN.finditer(line):
        if any(start <= run.start() < end for start, end in taken):
            continue
        for piece, start in _sentences(run.group(0), run.start()):
            text, start = _without_from(line, piece, start)
            weight = _latin_weight(line, text, start, first_line) if text else None
            if weight is not None:
                add(text, weight, start)
    blocked = list(taken)  # what other rules have: no middle name
    for named in _CYRILLIC_NAME.finditer(line):
        name = " ".join(named.group(1).split()[:MAX_CYRILLIC_WORDS])
        add(name, CYRILLIC, named.start(1))
        blocked.append((named.start(1), named.start(1) + len(name)))
    for text, start in _middle_names(line, blocked):
        add(text, MIDDLE - _subject(line, start + len(text)), start)
    return found


def _middle_names(line: str, blocked: list[tuple[int, int]]) -> list[tuple[str, int]]:
    """The runs of capitalised Russian words of a line that are names in the middle of a sentence (7.1 of 9.1d), each
    with its place: not the first word of a sentence, no common word (it ends a run), not inside a place `blocked` (a
    quote, a hashtag, a name after a kind word), not right after a marker; at most `MAX_MIDDLE_WORDS` words."""
    found = []
    for run in _CAPITAL_RUN.finditer(line):
        words = [(word.group(0), run.start() + word.start()) for word in _CAPITAL_WORDS.finditer(run.group(0))]
        if _SENTENCE_START.search(line[: run.start()]):
            words = words[1:]
        piece: list[tuple[str, int]] = []
        for word, start in [*words, ("", -1)]:  # the empty word at the end closes the last piece
            if word and name_key(word) not in _COMMON_KEYS:
                piece.append((word, start))
                continue
            first = piece[0][1] if piece else -1
            blocking = any(begin <= first < end for begin, end in blocked)
            if piece and not blocking and not _AFTER_MARKER.search(line[:first]):
                found.append((" ".join(w for w, _ in piece[:MAX_MIDDLE_WORDS]), first))
            piece = []
    return found


def _sentences(run: str, start: int) -> list[tuple[str, int]]:
    """A Latin run cut at its full stops, each piece with its place: a stop ends a sentence after a word whose last part
    (after its last inner dot) has `SENTENCE_END_LETTERS` letters («Rust Engine. Facepunch», no «S.T.A.L.K.E.R. 2»)."""
    pieces, begin = [], 0
    words = list(_LATIN_WORDS.finditer(run))
    for word, following in zip(words, words[1:]):
        if _ends_sentence(word.group(0)):
            pieces.append((run[begin : word.end()], start + begin))
            begin = following.start()
    return [*pieces, (run[begin:], start + begin)]


def _ends_sentence(word: str) -> bool:
    last = word.rstrip(".").rsplit(".", 1)[-1]
    return word.endswith(".") and sum(char.isalpha() for char in last) >= SENTENCE_END_LETTERS


def _without_from(line: str, text: str, start: int) -> tuple[str, int]:
    """A Latin run without its leading «from» (7.2 of 9.1d) and the place where the rest starts; «from» alone is
    nothing, unless a kind word stands before it: «сериала From» (KI-88). The rest of a longer run is weighed as after
    a marker: the line before it ends with «from»."""
    if text.rstrip(".").lower() == "from" and _AFTER_KIND_WORD.search(line[:start]):
        return text, start
    while (lead := _FROM.match(text)) is not None:
        text, start = text[lead.end():], start + lead.end()
    return ("" if text.rstrip(".").lower() == "from" else text), start


def _subject(line: str, end: int) -> int:
    """What a name that ends at `end` loses as the subject of a plural verb of the same sentence."""
    written = line[:end].rsplit(" ", 1)[-1]
    return SUBJECT_PENALTY if not _ends_sentence(written) and _PLURAL_VERB.match(line, end) else 0


def _latin_weight(line: str, text: str, start: int, first_line: bool) -> float | None:
    """The weight of a Latin run, `None` for a dropped one (4.3)."""
    words = _LATIN_WORDS.findall(text)
    if not re.search(r"[A-Za-z]", text):
        return None  # digits and punctuation: «2027», «1.6.0»
    if _PLATFORM_WORD.fullmatch(words[0]) or (len(words) > 1 and _SHOP_WORD.fullmatch(words[0])):
        return None
    if len(words) == 1 and not first_line and len(_trim(text)) <= 3:
        return None  # «UG», «One», «NPC»
    before = line[:start]
    weight = LATIN + (FIRST_LINE_BONUS if first_line else 0)
    weight += AFTER_KIND_WORD_BONUS if _AFTER_KIND_WORD.search(before) else 0
    weight -= AFTER_MARKER_PENALTY if _AFTER_MARKER.search(before) else 0
    if len(words) == 1 and not first_line and not text.isupper():
        weight -= LONE_WORD_PENALTY
    return weight - _subject(line, start + len(text))


def _add_bold(pool: _Pool, piece: str, text: str, found: list[Found]) -> None:
    """A bold piece: a name as a whole, or split (`text` is the cleaned text with spaces for line breaks)."""
    begin = text.find(piece) if piece else -1
    end = begin + len(piece)
    inside = dict.fromkeys(name for name, start, stop in found if 0 <= begin <= start and stop <= end)
    words = sum(1 for word in piece.split() if re.search(r"[^\W_]", word))
    if words <= BOLD_WORDS and all(name == name_key(piece) for name in inside):
        pool.add(piece, BOLD, begin if begin >= 0 else len(text), again=False, strong=True)
        return
    for name in inside:
        pool.names[name][1] += BOLD_INSIDE


def _is_name_message(lines: list[str], forwarded: bool) -> bool:
    return len(lines) == 1 and len(lines[0].split()) <= NAME_MESSAGE_WORDS and not forwarded and _readable(lines[0])


def is_name_message(text: str, *, forwarded: bool = False) -> bool:
    """Whether the whole text is a name (4.2): one line of at most 8 words, not a forward (a joined item has two
    lines); only a name message has its typo corrected (5.4)."""
    return _is_name_message(_lines(text), forwarded)


def candidates(
    text: str, *, bold: tuple[str, ...] = (), links: tuple[str, ...] = (), forwarded: bool = False
) -> list[Candidate]:
    """The name candidates of an item, the most likely first (equal weights: the one that stands first in the text)."""
    lines = _lines(text)
    pool = _Pool()
    if _is_name_message(lines, forwarded):
        pool.add(lines[0], WHOLE, 0, again=False, any_case=True)
    joined = "\n".join(lines)
    found: list[Found] = []
    at = 0
    for number, line in enumerate(lines):
        if _readable(line):
            found += _scan_line(pool, line, at, number == 0)
        at += len(line) + 1
    slugs: dict[str, str] = {}  # the same slug on two sites is one name
    for slug in link_slugs(text, links):
        slugs.setdefault(name_key(slug), slug)
    for slug in slugs.values():
        pool.add(slug, SLUG, len(joined), again=False, any_case=True)
    for piece in bold:  # cleaned as the lines are, so it is found in their text (review 9.2b, F6)
        cleaned = " ".join(_HANDLE.sub(" ", URL.sub(" ", _INVISIBLE.sub("", piece))).split())
        _add_bold(pool, cleaned, joined.replace("\n", " "), found)
    if not pool.names:
        for line in filter(_readable, lines):
            head = " ".join(re.split(r"[.!?—–]", line, maxsplit=1)[0].split()[:NAME_MESSAGE_WORDS])
            pool.add(head, FALLBACK, 0, any_case=True)
            break
    pool.merge_into_longer()
    return pool.ranked()


def text_query(text: str) -> str:
    """The first `QUERY_LENGTH` characters of the text, cut at a word."""
    flat = " ".join(text.split())
    if len(flat) <= QUERY_LENGTH:
        return flat
    head = flat[: QUERY_LENGTH + 1]
    head = head.rsplit(" ", 1)[0] if " " in head else flat[:QUERY_LENGTH]
    return head.rstrip(" ,.;:—-")


def query_of(
    text: str, *, bold: tuple[str, ...] = (), links: tuple[str, ...] = (), forwarded: bool = False
) -> str:
    """What «Найти» of the web searches by: the first candidate in its normal form (the candidates keep their written
    one), none — the beginning of the text."""
    found = candidates(text, bold=bold, links=links, forwarded=forwarded)
    return normal(found[0].name) if found else text_query(text)
