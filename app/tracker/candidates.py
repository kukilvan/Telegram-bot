"""Name candidates of an inbox item (spec 3 and 4 of stage 6.4, section 2 of 9.2b, section 8 of 8.2), pure: no database,
no network, no clock.

The rules pick the names that may be the title out of what the owner sent. This module chooses the rules a post gets by
its text alone and puts together what the whole item gives: the name message, the slugs of its links, its bold pieces,
the fallback of the first line, merging into a longer name; and the years, the language the item is searched in and the
query «Найти» searches by. The rules of a line are `candidates_english` for an English post and `candidates_russian` for
every other; what both use is `candidate_pool`. The links of an item are read by `candidate_links`; looking them up is
the work of `offers`.

Counting: a weight is added to a name every time a rule finds it. A name found again in the text by a rule of a line
adds 2 per extra time; a bold piece, a name message, an episode head, a slug and the fallback are the same occurrence as
the text they come from and add only their weight.

A bold piece is a name as a whole when it has at most `BOLD_WORDS` words and no other rule finds a shorter name inside
it; in an English post also when it is written as a title («Rick and Morty»). Any other bold piece is split: it is no
name itself, and each name found inside it gets `BOLD_INSIDE`.
"""

import re
from collections.abc import Sequence

from app.language import Language
from app.tracker import candidates_english, candidates_russian
from app.tracker.candidate_links import link_slugs
from app.tracker.candidate_pool import NAME_MESSAGE_WORDS, Candidate, Found, Pool, clean_lines, clean_piece, name_key
from app.tracker.name_forms import normal

QUERY_LENGTH = 60  # characters of the text «Найти» searches by when no candidate was found, cut at a word
BOLD_WORDS = 6  # a longer bold piece is never a name as a whole
CYRILLIC_SHARE = 0.1  # of its letters at most are Cyrillic in an English post

WHOLE, SLUG, BOLD, FALLBACK = 100, 50, 8, 1
BOLD_INSIDE = 4  # a name inside a bold piece that is split

_YEAR = re.compile(r"(?<!\d)(19[5-9]\d|20\d\d)(?!\d)")
_CYRILLIC = re.compile(r"[\u0400-\u052f]")


def years(text: str) -> tuple[int, ...]:
    """Every year 1950–2099 written in the text, each once, the earliest first."""
    return tuple(sorted({int(year) for year in _YEAR.findall(text)}))


def _is_english(lines: Sequence[str]) -> bool:
    """Whether the text is an English post (8.1 of 8.2): next to no Cyrillic letters and a few English service words."""
    letters = [char for line in lines for char in line if char.isalpha()]
    cyrillic = sum(1 for char in letters if _CYRILLIC.match(char))
    return cyrillic <= CYRILLIC_SHARE * len(letters) and candidates_english.is_post(lines)


def _is_name_message(lines: Sequence[str], forwarded: bool) -> bool:
    return (
        len(lines) == 1 and len(lines[0].split()) <= NAME_MESSAGE_WORDS and not forwarded
        and candidates_russian.readable(lines[0])
    )


def is_name_message(text: str, *, forwarded: bool = False) -> bool:
    """Whether the whole text is a name (4.2): one line of at most 8 words, not a forward (a joined item has two
    lines); only a name message has its typo corrected (5.4)."""
    return _is_name_message(clean_lines(text), forwarded)


def language_of(text: str, *, forwarded: bool = False) -> Language | None:
    """The language an item is searched in where a source answers in one (8.4 of 8.2): English for an English post,
    Russian for any other, whatever the app speaks. A name message goes by its letters: Cyrillic — Russian, else None,
    the language of now."""
    lines = clean_lines(text)
    if _is_name_message(lines, forwarded):
        return Language.RU if _CYRILLIC.search(lines[0]) else None
    return Language.EN if _is_english(lines) else Language.RU


def _add_bold(pool: Pool, piece: str, text: str, found: Sequence[Found], english: bool) -> None:
    """A bold piece: a name as a whole, or split (`text` is the cleaned text with spaces for line breaks)."""
    begin = text.find(piece) if piece else -1
    end = begin + len(piece)
    inside = dict.fromkeys(name for name, start, stop in found if 0 <= begin <= start and stop <= end)
    words = sum(1 for word in piece.split() if re.search(r"[^\W_]", word))
    whole = all(name == name_key(piece) for name in inside)
    if english:  # «Out now» holds no name and is none itself
        whole = bool(inside) and whole or candidates_english.is_title(piece)
    if words <= BOLD_WORDS and whole:
        pool.add(piece, BOLD, begin if begin >= 0 else len(text), again=False, strong=True)
        return
    for name in inside:
        pool.names[name][1] += BOLD_INSIDE


def candidates(
    text: str, *, bold: tuple[str, ...] = (), links: tuple[str, ...] = (), forwarded: bool = False
) -> list[Candidate]:
    """The name candidates of an item, the most likely first (equal weights: the one that stands first in the text)."""
    lines = clean_lines(text)
    english = _is_english(lines)
    pool = Pool()
    if _is_name_message(lines, forwarded):
        pool.add(lines[0], WHOLE, 0, again=False, any_case=True)
    found = (candidates_english if english else candidates_russian).scan(pool, lines)
    joined = "\n".join(lines)
    slugs: dict[str, str] = {}  # the same slug on two sites is one name
    for slug in link_slugs(text, links):
        slugs.setdefault(name_key(slug), slug)
    for slug in slugs.values():
        pool.add(slug, SLUG, len(joined), again=False, any_case=True)
    for piece in bold:
        _add_bold(pool, clean_piece(piece), joined.replace("\n", " "), found, english)
    if not pool.names:
        for line in filter(candidates_russian.readable, lines):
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
