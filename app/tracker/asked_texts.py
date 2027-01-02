"""What a source is asked for the texts of titles in a language and what it answers (pure): the titles, the texts, the failures.

`Texts` are the texts of one title in one language, from a snapshot or from an answer of `texts`, the method of a source
that is asked for many titles at once (`translation`, spec 4.2 of stage 8.2). A source with that method says how many
titles go into a pack (`TEXTS_PER_PACK`, counted by `TextsAsk.weight`) and into one call (`TEXTS_PER_CALL`). One whose texts
may not be kept for ever says after how long they are asked again (`TEXTS_RENEWED_AFTER`, spec 5 of stage 8.3)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.language import Language

_CYRILLIC = ("\u0400", "\u052f")
_LATIN = ("\u0000", "\u024f")  # with the accents of the European languages


def real_name(name: str | None, language: Language) -> str | None:
    """The name when it can be read in the language: a source without one answers with the original in its own letters
    («ריסטארט»), and that is none. A name needs a letter of the language's alphabet or a Latin one; a name with no letters
    at all («1917») is the same in every language."""
    letters = [letter for letter in name or "" if letter.isalpha()]
    alphabets = (_LATIN, _CYRILLIC) if language is Language.RU else (_LATIN,)
    readable = not letters or any(first <= letter <= last for letter in letters for first, last in alphabets)
    return name if name and name.strip() and readable else None


@dataclass(frozen=True)
class Texts:
    """What a source answered in one language; an empty field: it has none."""

    language: Language
    name: str | None = None
    overview: str | None = None
    genres: Sequence[str] = ()
    poster_path: str | None = None
    seasons: Mapping[int, str] = field(default_factory=dict)  # number → name of the season of a series
    entries: Mapping[str, str] = field(default_factory=dict)  # entry of Shikimori → its name: a season or a film of an anime

    @classmethod
    def of(cls, snapshot: Any) -> "Texts":
        """The texts of a snapshot of any kind, without the names of its seasons and films (`storage` has them)."""
        return cls(snapshot.language, snapshot.name, snapshot.overview, tuple(snapshot.genres), snapshot.poster_path)

    def found(self) -> dict[str, Any]:
        """The fields the source has, as the columns hold them."""
        values = {
            "name": real_name(self.name, self.language), "overview": self.overview or None,
            "genres": list(self.genres) or None, "poster_path": self.poster_path or None,
        }
        return {field: value for field, value in values.items() if value is not None}


@dataclass(frozen=True)
class TextsAsk:
    """A title whose texts are asked: its number in the list, its id in the source and what else the kind is asked by."""

    title_id: int
    external_id: str
    entries: tuple[str, ...] = ()  # an anime: the entries of Shikimori behind its seasons and films
    steam_id: str | None = None  # a game: its number in Steam, whose descriptions are asked too

    @property
    def weight(self) -> int:
        """How much of a pack the title takes: an anime as many as it has entries."""
        return max(len(self.entries), 1)


@dataclass(frozen=True)
class TextsAnswer:
    """The answer about the titles of one call, by their numbers. A title that is in none of the three was not answered:
    `steam_failure` says why."""

    found: Mapping[int, Texts] = field(default_factory=dict)
    gone: frozenset[int] = frozenset()  # the source no longer knows them
    unreadable: Mapping[int, Exception] = field(default_factory=dict)  # the record of that title alone is broken
    steam_failure: Exception | None = None  # Steam did not answer about the games that have a number there
