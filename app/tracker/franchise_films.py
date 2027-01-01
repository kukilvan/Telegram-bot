"""Which film of the list a film of an anime franchise is (pure): the same name, and years that agree.

The franchise knows its films from Shikimori, the list keeps them from TMDb, so no id is shared: the name
(`candidates.name_key`) and the year are all there is (spec 9.2e · 1, 7.2). The names of both in either language count
(spec 5.1 of stage 8.2). A film TMDb names in another way is not found, and its row of the card opens the Поиск."""

from collections.abc import Collection, Sequence
from typing import NamedTuple

from app.tracker.candidates import name_key
from app.tracker.models import TitleKind, TitleStatus

KIND = TitleKind.MOVIE  # the titles a film of a franchise is looked for among
YEARS_APART = 1  # a premiere at the end of December


class ListedFilm(NamedTuple):
    """A title of the kind `KIND` as the match reads it."""

    title_id: int
    name: str
    original_name: str
    year: int | None
    status: TitleStatus
    other_names: tuple[str, ...] = ()  # the names it has stored in other languages


def _years_agree(film: int | None, listed: int | None, this_year: int) -> bool:
    """Both known: the same or one apart. Else no known year may be before this one: an announced film is not an old film
    of the same name."""
    if film is not None and listed is not None:
        return abs(film - listed) <= YEARS_APART
    return all(year is None or year >= this_year for year in (film, listed))


def match(
    name: str, year: int | None, listed: Sequence[ListedFilm], this_year: int, also: Collection[str] = ()
) -> ListedFilm | None:
    """The title that is this film: one of its names is one of the film's (`name` and `also`, the film's names in other
    languages) and the years agree. Several fit: the one of exactly the film's year, when it is the only such; else none.
    `this_year` is the owner's."""
    wanted = {name_key(one) for one in (name, *also)} - {""}
    if not wanted:
        return None
    fit = [
        title for title in listed
        if wanted & {name_key(one) for one in (title.name, title.original_name, *title.other_names)}
        and _years_agree(year, title.year, this_year)
    ]
    if len(fit) > 1:
        fit = [title for title in fit if year is not None and title.year == year]
    return fit[0] if len(fit) == 1 else None
