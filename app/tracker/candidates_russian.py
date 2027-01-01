"""The candidate rules of a post that is not English (pure): Russian posts with Latin and Russian names, posts of names
alone (spec 3 and 4 of stage 6.4, section 2 of 9.2b).

A line gives an episode line, quotes, hashtags, Latin runs, a Cyrillic name after a kind word and a capitalised Russian
name in the middle of a sentence, each with its weight; `candidates` adds what the whole item gives.
"""

import re
from collections.abc import Sequence

from app.tracker.candidate_pool import (
    AFTER_KIND_WORD_BONUS, AFTER_MARKER_PENALTY, FIRST_LINE_BONUS, LATIN, LONE_WORD_PENALTY, PLATFORM_WORD,
    QUOTE_AFTER_MARKER, SCORE_LINE, SHOP_WORD, SUBJECT_PENALTY, Found, LineNames, Pool, name_key, trim,
)
from app.tracker.candidate_words import COMMON_WORDS, COUNT_WORDS, KIND_WORDS, MARKERS, NOT_VERBS

SENTENCE_END_LETTERS = 4  # a full stop ends a Latin run after a word with at least this many letters: «Engine.», no «Mr.»
MAX_CYRILLIC_WORDS = 6
MAX_MIDDLE_WORDS = 4  # a run of capitalised Russian words in the middle of a sentence

EPISODE_HEAD, QUOTE, CYRILLIC, MIDDLE = 50, 3, 5, 2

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
_EPISODE_HEAD = re.compile(r"^(.+?):\s*\d+\s*(?:сери\w*|сері[яюї]\w*|епізод\w*|эпизод\w*)", re.I)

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

_COMMON_KEYS = frozenset(name_key(word) for word in COMMON_WORDS)


def readable(line: str) -> bool:
    """False for a press score («9/10», «85 балів») and a lone label left of a link («Main:»)."""
    if SCORE_LINE.search(line):
        return False
    return not (line.endswith(":") and len(line.split()) == 1)


def scan(pool: Pool, lines: Sequence[str]) -> list[Found]:
    """The names the rules find in the lines, added to the pool, each with its place."""
    found: list[Found] = []
    at = 0
    for number, line in enumerate(lines):
        if readable(line):
            names = LineNames(pool, line, at)
            _scan_line(names, number == 0)
            found += names.found
        at += len(line) + 1
    return found


def _scan_line(names: LineNames, first_line: bool) -> None:
    line = names.line
    head = _EPISODE_HEAD.match(line)
    if head:
        names.add(head.group(1), EPISODE_HEAD, 0, again=False)
    quotes = []
    for quote in _QUOTE.finditer(line):
        quotes.append(quote.span())
        if _AFTER_MARKER.search(line[: quote.start()]):
            weight = QUOTE_AFTER_MARKER
        else:
            starts_line = first_line and not re.search(r"\w", line[: quote.start()])
            weight = QUOTE + (1 if starts_line else 0)
        names.add(quote.group(1), weight, quote.start(1), first=quote.start(), strong=True)
    taken = [*quotes, *names.add_hashtags()]  # what is inside belongs to the quote or the hashtag: no Latin run of its own
    for run in _LATIN_RUN.finditer(line):
        if any(start <= run.start() < end for start, end in taken):
            continue
        for piece, start in _sentences(run.group(0), run.start()):
            text, start = _without_from(line, piece, start)
            weight = _latin_weight(line, text, start, first_line) if text else None
            if weight is not None:
                names.add(text, weight, start)
    blocked = list(taken)  # what other rules have: no middle name
    for named in _CYRILLIC_NAME.finditer(line):
        name = " ".join(named.group(1).split()[:MAX_CYRILLIC_WORDS])
        names.add(name, CYRILLIC, named.start(1))
        blocked.append((named.start(1), named.start(1) + len(name)))
    for text, start in _middle_names(line, blocked):
        names.add(text, MIDDLE - _subject(line, start + len(text)), start)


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
    if PLATFORM_WORD.fullmatch(words[0]) or (len(words) > 1 and SHOP_WORD.fullmatch(words[0])):
        return None
    if len(words) == 1 and not first_line and len(trim(text)) <= 3:
        return None  # «UG», «One», «NPC»
    before = line[:start]
    weight = LATIN + (FIRST_LINE_BONUS if first_line else 0)
    weight += AFTER_KIND_WORD_BONUS if _AFTER_KIND_WORD.search(before) else 0
    weight -= AFTER_MARKER_PENALTY if _AFTER_MARKER.search(before) else 0
    if len(words) == 1 and not first_line and not text.isupper():
        weight -= LONE_WORD_PENALTY
    return weight - _subject(line, start + len(text))
