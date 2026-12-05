"""What the list and the archive share: a row of titles, a link of a row of filters and the search query."""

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


def clean_query(raw: str) -> str:
    """The query as it is searched: spaces at the ends do not count, a long one is cut."""
    return raw.strip()[:QUERY_LIMIT].strip()


def score_text(score: int | None, by_seasons: bool) -> str:
    if score is None:
        return ""
    return f"ср. {scores.label(score)}" if by_seasons else scores.label(score)


def rows(request: Request, titles: Sequence) -> list[Row]:
    return [
        Row(
            str(request.app.url_path_for("card", title_id=t.id)), t.id, t.poster_path, KINDS[t.kind].icon, t.name, t.year,
            status_word(t.kind, t.status), score_text(t.score, t.score_by_seasons), t.mark, t.tag,
        )
        for t in titles
    ]
