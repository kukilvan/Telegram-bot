"""The texts of a title in both languages: the one place that writes a name, a description, genres or a poster (ADR 0028).

Everybody reads the columns of `titles`; `titles.language` says which language they are in. Beside them `title_texts` keeps
a row per title and language, and a season and a franchise film keep their names by language in `names`, so the names move
with the record. Helpers on a session someone else opened; the caller commits.

- `add` puts a new title into the list with the texts of its snapshot, whatever language they came in;
- `keep` stores the texts of a title asked anew: the row of their language, and the columns when it is the language of now;
- `renew_poster` and `rename` are for a poll: they renew what is shown only when it is in the language of the snapshot, so a
  poll that began before a change of the language never mixes two languages in one title;
- `turn` gives the titles the stored texts of a language, `left` lists the titles that are still in another one.

A text the source does not have in a language (`real_name`, an empty description, no genres, no poster) is a null in the
row, never replaces a stored one, and leaves the title what it had, each field for itself (spec 2 of stage 8.2)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.language import Language, current
from app.tracker.models import MovieRecord, SeasonRecord, Title
from app.tracker.text_models import TitleText

FIELDS = ("name", "overview", "genres", "poster_path")
_CYRILLIC = ("\u0400", "\u052f")
_LATIN = ("\u0000", "\u024f")  # with the accents of the European languages


@dataclass(frozen=True)
class Texts:
    """What a source answered in one language; an empty field: it has none."""

    language: Language
    name: str | None = None
    overview: str | None = None
    genres: Sequence[str] = ()
    poster_path: str | None = None

    @classmethod
    def of(cls, snapshot: Any) -> "Texts":
        """The texts of a snapshot of any kind."""
        return cls(snapshot.language, snapshot.name, snapshot.overview, tuple(snapshot.genres), snapshot.poster_path)

    def found(self) -> dict[str, Any]:
        """The fields the source has, as the columns hold them."""
        values = {
            "name": real_name(self.name, self.language), "overview": self.overview or None,
            "genres": list(self.genres) or None, "poster_path": self.poster_path or None,
        }
        return {field: value for field, value in values.items() if value is not None}


def real_name(name: str | None, language: Language) -> str | None:
    """The name when it can be read in the language: a source without one answers with the original in its own letters
    («ריסטארט»), and that is none. A name needs a letter of the language's alphabet or a Latin one; a name with no letters
    at all («1917») is the same in every language."""
    letters = [letter for letter in name or "" if letter.isalpha()]
    alphabets = (_LATIN, _CYRILLIC) if language is Language.RU else (_LATIN,)
    readable = not letters or any(first <= letter <= last for letter in letters for first, last in alphabets)
    return name if name and name.strip() and readable else None


# --- a title ------------------------------------------------------------------------------------


def add(session: Session, title: Title, snapshot: Any) -> None:
    """Put a new title into the list with the texts of its snapshot. It has no old ones, so its columns take what the
    snapshot shows (the original name where the language has none); the row keeps only what the source has."""
    title.language = snapshot.language
    title.name, title.overview = snapshot.name, snapshot.overview
    title.genres, title.poster_path = list(snapshot.genres), snapshot.poster_path
    session.add(title)
    session.flush()
    session.add(TitleText(title_id=title.id, language=snapshot.language, **Texts.of(snapshot).found()))
    session.flush()


def keep(session: Session, title: Title, texts: Texts) -> None:
    """Store the texts of a title asked anew. Its columns take them when they are in the language of now, or in the one the
    columns are in already; else only the row does (the language was changed while the source answered). Texts with
    nothing in them count too: the source has none, the title is not asked again."""
    row = _row(session, title, texts.language)
    if row is None:
        row = TitleText(title_id=title.id, language=texts.language)
        session.add(row)
    for field, value in texts.found().items():
        setattr(row, field, value)
    if texts.language in (title.language, current()):
        _save_shown(session, title)
        _show(title, row)
    session.flush()


def renew_poster(session: Session, title_id: int, poster_path: str | None, language: Language) -> None:
    """A fresh poster from the poll of the title's own source replaces the stored one of its language (the source may
    move its pictures); an empty answer leaves it. A title with no texts in that language yet waits for them: a row with a
    poster alone would pass for a translation."""
    title = session.get(Title, title_id)
    if title is None or not poster_path:
        return
    row = _row(session, title, language)
    if row is not None:
        row.poster_path = poster_path
    if title.language == language:
        title.poster_path = poster_path


def _row(session: Session, title: Title, language: Language) -> TitleText | None:
    """The stored texts of a title in a language. A title written by hand has no row even for the language its columns are
    in: that one is made of the columns."""
    row = session.get(TitleText, (title.id, language))
    if row is None and title.language == language:
        row = _of_columns(title)
        session.add(row)
    return row


def _of_columns(title: Title) -> TitleText:
    return TitleText(
        title_id=title.id, language=title.language, name=title.name, overview=title.overview or None,
        genres=list(title.genres or ()) or None, poster_path=title.poster_path or None,
    )


def _save_shown(session: Session, title: Title) -> None:
    """The columns are about to change: what they hold must be in a row (a title written by hand)."""
    _row(session, title, title.language)


def _show(title: Title, row: TitleText) -> None:
    """The columns take the texts of the row, but for the fields it has none of."""
    for field in FIELDS:
        value = getattr(row, field)
        if value:
            setattr(title, field, list(value) if field == "genres" else value)
    title.language = row.language


# --- the names of seasons and franchise films -----------------------------------------------------


def rename(record: SeasonRecord | MovieRecord, name: str, language: Language, shown: Language) -> None:
    """The name a source gives a season or a franchise film in `language`; `shown`: the language of the title's columns.
    A new record takes any name; a known one shows it only in the language of its title."""
    new = record.name is None
    if new:
        record.name, record.names = name, {}
    if real_name(name, language) is None:
        return
    record.names = {**(record.names or {}), language.value: name}
    if language == shown:
        record.name = name


# --- a change of the language ---------------------------------------------------------------------


def turn(session: Session, language: Language) -> int:
    """Give every title that has texts of `language` stored those texts, with the names of its seasons and films; a field
    without one stays. The others stay as they are (`left`). Returns how many turned; a number of reads that does not grow
    with the list."""
    found = session.execute(
        select(Title, TitleText).join(TitleText, TitleText.title_id == Title.id)
        .where(TitleText.language == language, Title.language != language)
    ).all()
    if not found:
        return 0
    before = {title.id: title.language for title, _ in found}
    stored = {tuple(pair) for pair in session.execute(select(TitleText.title_id, TitleText.language))}
    having = select(TitleText.title_id).where(TitleText.language == language)
    records = [
        record for model in (SeasonRecord, MovieRecord)
        for record in session.scalars(select(model).where(model.title_id.in_(having))) if record.title_id in before
    ]
    for title, row in found:
        if (title.id, title.language) not in stored:  # written by hand: its texts would be lost
            session.add(_of_columns(title))
        _show(title, row)
    for record in records:
        if not record.names:
            record.names = {before[record.title_id].value: record.name}
        record.name = record.names.get(language.value) or record.name
    session.flush()
    return len(found)


def left(session: Session, language: Language) -> list[Title]:
    """The titles whose texts are in another language than `language`, by number: what is left to translate."""
    return list(session.scalars(select(Title).where(Title.language != language).order_by(Title.id)))
