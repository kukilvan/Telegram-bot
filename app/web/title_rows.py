"""What the Список and the Архив share: a row of titles, a link of a row of filters and the search query.

A row of the Список shows «год · статус» under the name (`Row.line`, spec 9.2c · 4, 2.6) and the date pill of its next
release at the right (`Row.when`, grey when approximate: `when_rough`). A row of the Архив shows «год · жанры»
(`Row.about`, spec 9.2c · 7, section 5) after the word of the status of a dropped title (`Row.dropped`), and at the right
the score and the day its status was set (`Row.day`). The score of a row of the Архив is a button with its list
(`Row.choices`, sent to `Row.score_address`; spec 7.2)."""

import re
from collections.abc import Callable, Sequence
from typing import NamedTuple

from fastapi import Request

from app.language import say
from app.tracker import scores
from app.tracker.cards import status_word
from app.tracker.core import TitleSummary
from app.tracker.kinds import KINDS
from app.tracker.models import TitleStatus
from app.tracker.moment_words import format_short_date, format_short_day
from app.web.score_choices import ScoreChoice, score_choices

QUERY_LIMIT = 100  # the letters of a search query; a longer one is cut
GENRES_SHOWN = 3  # the genres of a row of the Архив
_ENGLISH_CAPITAL = re.compile(r"\b[A-Z](?=[a-z])")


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
    score: str  # «9+», «ср. 9−» (the average of the seasons); empty: none to show
    mark: str  # «−30 %»: a Steam discount going; empty: none
    tag: str  # «дополнение»: the word after the name; empty: none
    line: str  # «2026 · Хочу посмотреть» under the name in the Список; the status alone without a year
    released: bool = False  # «Вышло»: the card has its status buttons
    when: str = ""  # the date pill of the next release: «завтра», «18 дек», «янв 2027»; empty: none
    when_rough: bool = False  # the pill is an approximate date (grey)
    about: str = ""  # «2024 · фантастика, приключения» under the name in the Архив; empty: neither is known
    dropped: str = ""  # «Бросил», before `about`: the only status a row of the Архив names; empty: another status
    day: str = ""  # «30 окт 2026», or «30 окт» without the year: the day the status was set
    score_address: str = ""  # where the choice of the list in the row is sent; empty: the row has no list
    choices: tuple[ScoreChoice, ...] = ()  # the list of the score in a row of the Архив


def clean_query(raw: str) -> str:
    """The query as it is searched: spaces at the ends do not count, a long one is cut."""
    return raw.strip()[:QUERY_LIMIT].strip()


def score_text(score: int | None, by_seasons: bool) -> str:
    if score is None:
        return ""
    return say(f"ср. {scores.label(score)}", f"avg {scores.label(score)}") if by_seasons else scores.label(score)


def year_and_status(year: int | None, status: str) -> str:
    """«2026 · Хочу посмотреть»; without a year the status alone."""
    return f"{year} · {status}" if year else status


def _in_line(genre: str) -> str:
    """A genre inside a line: with a small first letter («фантастика»), unless the second is a capital too («MOBA»). The
    sources begin every word of an English one with a capital («Science Fiction», «Sci-Fi»): all of them are small."""
    small = genre if genre[1:2].isupper() else genre[:1].lower() + genre[1:]
    return _ENGLISH_CAPITAL.sub(lambda letter: letter.group().lower(), small)


def year_and_genres(year: int | None, genres: Sequence[str]) -> str:
    """«2024 · фантастика, приключения»: at most three genres; without a year or genres the other part alone."""
    named = ", ".join(_in_line(genre) for genre in genres[:GENRES_SHOWN])
    return " · ".join(part for part in (str(year) if year else "", named) if part)


def _first_choice(title: TitleSummary) -> str:
    """The first choice of the list in a row of the Архив, the one that takes the owner's score off (spec 9.2c · 7, 7.2):
    what the row shows then."""
    if title.score is None:
        return say("Оценить", "Rate")
    if title.score_by_seasons:
        return score_text(title.score, True)
    if title.seasons_score is None:
        return say("Без оценки", "No score")
    average = scores.label(title.seasons_score)
    return say(f"По сезонам: {average}", f"Season average: {average}")


def _choices(title: TitleSummary) -> tuple[ScoreChoice, ...]:
    own = None if title.score_by_seasons else title.score
    return tuple(score_choices(own, _first_choice(title)))


def rows(
    request: Request, titles: Sequence[TitleSummary], *, years: bool = True,
    score_address: Callable[[int], str] | None = None,
) -> list[Row]:
    """The rows of these titles. `years`: whether the day of the status names its year. `score_address`: where the list of
    the score of a row sends its choice (by the title's number); None: the rows have no list."""
    shown = []
    for t in titles:
        status = status_word(t.kind, t.status)
        day = "" if t.since is None else (format_short_date(t.since) if years else format_short_day(t.since))
        shown.append(Row(
            str(request.app.url_path_for("card", title_id=t.id)), t.id, t.poster_path, KINDS[t.kind].icon, t.name,
            score_text(t.score, t.score_by_seasons), t.mark, t.tag, year_and_status(t.year, status),
            t.released, t.when, t.when_rough,
            about=year_and_genres(t.year, t.genres), dropped=status if t.status == TitleStatus.DROPPED else "", day=day,
            score_address="" if score_address is None else score_address(t.id),
            choices=() if score_address is None else _choices(t),
        ))
    return shown
