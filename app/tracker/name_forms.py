"""The normal form of a Russian name: «Ведьмака 4» → «Ведьмак 4» by the offline dictionary pymorphy3 (pure).

Posts write a name in any case, a source searches the nominative (section 3 of stage 9.2b, ADR 0019). Only the head of a
name changes: the adjectives and participles it starts with, its first noun, every next noun of the same case and number
(«Гарри Поттеру», «Аароном Полом»; the first noun may be nominative — then only a nominative one) and «и» with a noun of
the same case («Мастера и Маргариты»). An indeclinable noun («Гарри») fits any case. A digit, a word that is not
Russian or any sign but a space ends the head; a name that does not start with such a head stays as written.

A head whose every noun may be nominative is in the normal form already («Игры престолов»). Two nouns joined by «и» may
each be a plural too («мастера», «маргариты»): there the likeliest case the nouns share decides. Else each word of the
head goes to the nominative of its own number; the words after the head stay as written.

The dictionary is loaded once, at the first call (or by `load`), and kept; when it cannot be, one line goes to the log
and every name stays as written.
"""

import logging
import re
import threading
from collections.abc import Callable
from math import prod
from typing import Any

logger = logging.getLogger(__name__)

_TOKEN = re.compile(r"\w+(?:[-'’ʼ]\w+)*")  # a hyphenated word is one word: «Человека-паука»
_RUSSIAN = re.compile(r"[а-яё]+(?:[-'’ʼ][а-яё]+)*", re.I)  # the dictionary knows Russian words only
_ADJECTIVES = ("ADJF", "PRTF")

Parses = list[Any]  # the readings of one word by the dictionary, the likeliest first
Forms = set[tuple[str, str]]  # the (case, number) a noun may stand in


def _open() -> Any:
    from pymorphy3 import MorphAnalyzer

    return MorphAnalyzer()


class Dictionary:
    """The dictionary, opened once by whoever asks first; `analyzer` is None when it cannot be opened."""

    def __init__(self, open_: Callable[[], Any] = _open) -> None:
        self._open = open_
        self._lock = threading.Lock()
        self._opened = False
        self._analyzer = None

    def analyzer(self) -> Any:
        with self._lock:
            if not self._opened:
                self._opened = True
                try:
                    self._analyzer = self._open()
                except Exception as exc:  # any failure of a broken installation: the app works without the forms
                    logger.warning("The dictionary of Russian forms did not load, names stay as written: %r", exc)
            return self._analyzer


_dictionary = Dictionary()


def load() -> None:
    """Load the dictionary now: for a caller that must not wait for it later (inside a write session)."""
    _dictionary.analyzer()


def normal(name: str) -> str:
    """The name with its head in the nominative; a name with no such head, or no dictionary, stays as written."""
    words = _leading(name)
    if not words or (analyzer := _dictionary.analyzer()) is None:
        return name
    forms = _normal_words([word.group(0) for word in words], [analyzer.parse(word.group(0)) for word in words])
    for word, form in reversed(list(zip(words, forms))):
        name = name[: word.start()] + form + name[word.end() :]
    return name


def _leading(name: str) -> list[re.Match]:
    """The Russian words the name starts with, with nothing but spaces between them."""
    words: list[re.Match] = []
    for token in _TOKEN.finditer(name):
        if words and not name[words[-1].end() : token.start()].isspace():
            break
        if not _RUSSIAN.fullmatch(token.group(0)):
            break
        words.append(token)
    return words


def _pos(parses: Parses) -> str | None:
    return parses[0].tag.POS


def _nouns(parses: Parses) -> Parses:
    return [p for p in parses if p.tag.POS == "NOUN" and p.tag.case is not None]


def _forms(parses: Parses) -> Forms | None:
    """None for an indeclinable noun: it fits any case."""
    if "Fixd" in parses[0].tag:
        return None
    return {(p.tag.case, p.tag.number) for p in _nouns(parses)}


def _may_be_nominative(parses: Parses) -> bool:
    return any(p.tag.case == "nomn" for p in parses)  # of any part of speech: «Глиноликий» is an adjective too


def _cases(parses: list[Parses], nouns: list[int]) -> set[str] | None:
    """The cases every declinable noun of these may stand in; None when none of them is declinable."""
    found = [{case for case, _ in forms} for i in nouns if (forms := _forms(parses[i])) is not None]
    return set.intersection(*found) if found else None


def _likeliest_case(parses: list[Parses], nouns: list[int], allowed: set[str]) -> str | None:
    """The case of `allowed` the nouns most likely stand in together; equal ones: as the dictionary orders them."""
    declinable = [i for i in nouns if _forms(parses[i]) is not None]
    readings = dict.fromkeys(p.tag.case for i in declinable for p in _nouns(parses[i]))
    return max(
        (case for case in readings if case in allowed),
        key=lambda case: prod(sum(p.score for p in _nouns(parses[i]) if p.tag.case == case) for i in declinable),
        default=None,
    )


def _head(words: list[str], parses: list[Parses]) -> tuple[list[int], Forms | None, bool] | None:
    """The places of the nouns of the head, the forms an apposition left them (None: any) and whether «и» joins them.
    None: the words do not start with adjectives and a noun."""
    first = 0
    while first < len(words) and _pos(parses[first]) in _ADJECTIVES:
        first += 1
    if first == len(words) or _pos(parses[first]) != "NOUN":
        return None
    nouns = [first]
    shared = _forms(parses[first])
    if shared is not None:
        shared = {form for form in shared if form[0] == "nomn"} or shared
    joined = False
    at = first + 1
    while at < len(words):
        if words[at].lower() == "и" and at + 1 < len(words) and _pos(parses[at + 1]) == "NOUN":
            if _cases(parses, [*nouns, at + 1]) == set():  # no case they share
                break
            nouns.append(at + 1)
            joined = True
            at += 2
            continue
        if _pos(parses[at]) != "NOUN":
            break
        forms = _forms(parses[at])
        if shared is not None and forms is not None:
            if not shared & forms:
                break
            shared &= forms
        elif forms is not None:
            shared = forms
        nouns.append(at)
        at += 1
    return nouns, shared, joined


def _case_to_leave(parses: list[Parses], nouns: list[int], shared: Forms | None, joined: bool) -> str | None:
    """The oblique case the head stands in, None for a head that stays as written."""
    if joined:
        case = _likeliest_case(parses, nouns, _cases(parses, nouns) or set())
        return None if case == "nomn" else case
    if all(_may_be_nominative(parses[i]) for i in nouns):
        return None
    allowed = {case for case, _ in shared or ()} - {"nomn"}
    return _likeliest_case(parses, nouns, allowed)


def _normal_words(words: list[str], parses: list[Parses]) -> list[str]:
    head = _head(words, parses)
    if head is None:
        return words
    nouns, shared, joined = head
    case = _case_to_leave(parses, nouns, shared, joined)
    if case is None:
        return words
    chosen = {}  # place of a declinable noun -> its reading in that case
    for at in nouns:
        if _forms(parses[at]) is None:
            continue
        fitting = [p for p in _nouns(parses[at]) if p.tag.case == case]
        if not joined and shared is not None:  # an apposition keeps the number the nouns share
            fitting = [p for p in fitting if (case, p.tag.number) in shared] or fitting
        if fitting:
            chosen[at] = fitting[0]
    noun = chosen.get(nouns[0])
    for at in range(nouns[0]):  # the adjectives before the first noun agree with it
        fitting = [p for p in parses[at] if p.tag.POS in _ADJECTIVES and p.tag.case == case]
        if noun is not None:
            agreeing = [p for p in fitting if p.tag.number == noun.tag.number]
            fitting = [p for p in agreeing if p.tag.gender in (None, noun.tag.gender)] or agreeing or fitting
        if fitting:
            chosen[at] = fitting[0]
    return [_nominative(word, chosen[at]) if at in chosen else word for at, word in enumerate(words)]


def _nominative(written: str, reading: Any) -> str:
    """The word in the nominative of its number, its first letter in the case it was written in; as written when the
    dictionary cannot inflect it."""
    form = reading.inflect({"nomn"})
    if form is None:
        return written
    first = form.word[:1].upper() if written[:1].isupper() else form.word[:1]
    return first + form.word[1:]
