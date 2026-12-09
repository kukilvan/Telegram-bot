"""What the list and the archive share: a row of titles, a link of a row of filters and the search query.

A row of the Список shows «год · статус» under the name (`Row.line`, spec 9.2c · 4, 2.6) and the date pill of its next
release at the right (`Row.when`, grey when approximate: `when_rough`); the Архив keeps its year and status apart and
shows no pill until its own group."""

from collections.abc import Sequence
from typing import NamedTuple

from fastapi import Request

from app.tracker import scores
from app.tracker.cards import status_word
from app.tracker.kinds import KINDS

QUERY_LIMIT = 100  # the letters of a search query; a longer one is cut


class Link(NamedTuple):
    label: str
    address: str
    current: bool
    count: int | None = None  # the titles behind the link, shown after its word; None: no count
    fetch: str = ""  # the address HTMX asks for instead (the results of the page); empty: a plain link


class Row(NamedTuple):
    address: str  # the card
    id: int
    poster: str | None
    icon: str
    name: str
    year: int | None
    status: str  # the word of the status for the kind: «Хочу посмотреть»
    score: str  # «9+», «ср. 9−» (the average of the seasons); empty: none to show
    mark: str  # «−30 %»: a Steam discount going; empty: none
    tag: str  # «дополнение»: the word after the name; empty: none
    line: str  # «2026 · Хочу посмотреть» under the name in the Список; the status alone without a year
    released: bool = False  # «Вышло»: the card has its status buttons
    when: str = ""  # the date pill of the next release: «завтра», «18 дек», «янв 2027»; empty: none
    when_rough: bool = False  # the pill is an approximate date (grey)


def clean_query(raw: str) -> str:
    """The query as it is searched: spaces at the ends do not count, a long one is cut."""
    return raw.strip()[:QUERY_LIMIT].strip()


def score_text(score: int | None, by_seasons: bool) -> str:
    if score is None:
        return ""
    return f"ср. {scores.label(score)}" if by_seasons else scores.label(score)


def year_and_status(year: int | None, status: str) -> str:
    """«2026 · Хочу посмотреть»; without a year the status alone."""
    return f"{year} · {status}" if year else status


def rows(request: Request, titles: Sequence) -> list[Row]:
    shown = []
    for t in titles:
        status = status_word(t.kind, t.status)
        shown.append(Row(
            str(request.app.url_path_for("card", title_id=t.id)), t.id, t.poster_path, KINDS[t.kind].icon, t.name, t.year,
            status, score_text(t.score, t.score_by_seasons), t.mark, t.tag, year_and_status(t.year, status),
            t.released, t.when, t.when_rough,
        ))
    return shown
