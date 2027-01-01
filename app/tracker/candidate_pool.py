"""What the two sets of candidate rules share (pure): cleaning a text, the name key, the pool of the names found, the
hashtags and the weights both use.

`candidates` chooses the rules a post gets and puts its candidates together; the rules of a line are
`candidates_russian` and `candidates_english`. One name key (`name_key`) compares every two names here.
"""

import re
from dataclasses import dataclass, field

from app.tracker.candidate_links import URL
from app.tracker.candidate_words import STOP_NAMES
from app.tracker.text import key

NAME_MESSAGE_WORDS = 8  # a name message is one line of at most this many words; a longer name is no name

LATIN, HASHTAG, QUOTE_AFTER_MARKER = 6, 3, 0.5  # LATIN: a run of words with a capital letter or a digit
FIRST_LINE_BONUS = 4  # a Latin run, or a quote that starts the line
AFTER_KIND_WORD_BONUS = 4
AFTER_MARKER_PENALTY = 5
SUBJECT_PENALTY = 6  # the subject of a plural verb is a studio or a person: «Team Cherry показали»
LONE_WORD_PENALTY = 1
REPEAT_BONUS = 2

_INVISIBLE = re.compile("[​-‏⁠﻿ㅤᅟᅠ­]")
_SIGNATURE = re.compile(r"подписаться|подпишись|підписатись|subscribe", re.I)
_HANDLE = re.compile(r"(?<!\w)@\w+")
SCORE_LINE = re.compile(r"\d+(?:[.,]\d+)?\s*/\s*10\b|\b(?:бал|балл|балів|бали|баллов|points)\b", re.I)
_HASHTAG = re.compile(r"(?<![\w#&])#(\w{2,})")
# where the words of a hashtag meet: «HollowKnight», «XCOMEnemy»
_HUMP = re.compile(r"(?<=[a-zа-я\u0451іїєґ])(?=[A-ZА-ЯЁІЇЄҐ])|(?<=[A-ZА-ЯЁІЇЄҐ])(?=[A-ZА-ЯЁІЇЄҐ][a-zа-я\u0451іїєґ])")
PLATFORM_WORD = re.compile(r"xbox|nintendo|playstation|ps\d+|switch", re.I)
SHOP_WORD = re.compile(r"steam|quest", re.I)  # dropped as the start of a run only when a word follows
_ENGINE = re.compile(r"(?:^| )engine(?: \d+)*$")  # of a name key: «Rust Engine», «Source Engine 2»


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


STOP_KEYS = frozenset(name_key(name) for name in STOP_NAMES)


def clean_lines(text: str) -> list[str]:
    """Lines of the text without invisible characters, the signature of a channel, URLs and handles; empty lines go."""
    lines = []
    for line in _INVISIBLE.sub("", text).splitlines():
        if _SIGNATURE.search(line):
            continue
        line = " ".join(_HANDLE.sub(" ", URL.sub(" ", line)).split())
        if line:
            lines.append(line)
    return lines


def clean_piece(piece: str) -> str:
    """A bold piece cleaned as the lines are, so it is found in their text (review 9.2b, F6)."""
    return " ".join(_HANDLE.sub(" ", URL.sub(" ", _INVISIBLE.sub("", piece))).split())


def trim(raw: str) -> str:
    return re.sub(r"^[\W_]+|[\W_]+$", "", " ".join(raw.split()))


Found = tuple[str, int, int]  # a name found in the text: its key and the places its trimmed writing starts and ends


class Pool:
    """The names found so far, by name key."""

    def __init__(self) -> None:
        self.names: dict[str, list] = {}  # key -> [name, weight, first, appearances, strong]

    def add(
        self, raw: str, weight: float, at: int, *, again: bool = True, any_case: bool = False, strong: bool = False
    ) -> str | None:
        """The key of the name added, None for one that is never a title. `any_case`: a name need not have a capital or
        a digit (a name message, a slug, the fallback)."""
        name = trim(raw)
        name_k = name_key(name)
        if len(name_k) < 2 or name_k.replace(" ", "").isdigit() or name_k in STOP_KEYS or _ENGINE.search(name_k):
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


class LineNames:
    """The names found in one line that stands at `at` of the cleaned text: each goes to the pool, its place to `found`."""

    def __init__(self, pool: Pool, line: str, at: int) -> None:
        self.pool = pool
        self.line = line
        self.at = at
        self.found: list[Found] = []

    def add(
        self, raw: str, weight: float, start: int, *, first: int | None = None, again: bool = True, strong: bool = False
    ) -> None:
        """A name written as `raw` at `start` of the line; `first`: where it counts as standing, when elsewhere."""
        place = self.at + (start if first is None else first)
        added = self.pool.add(raw, weight, place, again=again, strong=strong)
        if added is not None:
            lead = re.match(r"[\W_]*", raw).end()
            end = start + len(re.sub(r"[\W_]+$", "", raw))
            self.found.append((added, self.at + start + lead, self.at + end))

    def add_hashtags(self) -> list[tuple[int, int]]:
        """Every hashtag of the line, its words apart; returns the places they take."""
        places = []
        for tag in _HASHTAG.finditer(self.line):
            places.append(tag.span())
            name = " ".join(_HUMP.sub(" ", tag.group(1).replace("_", " ")).split())
            if (added := self.pool.add(name, HASHTAG, self.at + tag.start(1))) is not None:
                self.found.append((added, self.at + tag.start(1), self.at + tag.end(1)))
        return places
