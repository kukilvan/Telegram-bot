"""The texts of a title in both languages: the one place that writes a name, a description, genres or a poster (ADR 0028).

Everybody reads the columns of `titles`; `titles.language` says which language they are in. Beside them `title_texts` keeps
a row per title and language, and a season and a franchise film keep their names by language in `names`, so the names move
with the record. Helpers on a session someone else opened; the caller commits.

- `add` puts a new title into the list with the texts of its snapshot, whatever language they came in;
- `keep` stores the texts of a title asked anew (`translation`): the row of their language, and the columns when it is the
  language of now, with the names of its seasons and films; both write when the source was asked (`asked_at`);
- `renew_poster` and `rename` are for a poll: they renew what is shown only when it is in the language of the snapshot, so a
  poll that began before a change of the language never mixes two languages in one title;
- `turn` gives the titles the stored texts of a language, `left` lists the titles that are still in another one, `old` those
  whose stored texts were asked too long ago;
- `stored_names` reads the names the titles have in every language, for whoever knows a title by any of them.

A text the source does not have in a language (`real_name`, an empty description, no genres, no poster) is a null in the
row, never replaces a stored one, and leaves the title what it had, each field for itself (spec 2 of stage 8.2). A field
the title showed empty in a language is stored empty («», `[]`) when its columns leave that language, so the way back
empties it again: without that an English description would stay in a Russian list that had none."""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Any

from sqlalchemy import Select, or_, select, update
from sqlalchemy.orm import Session

from app.language import Language, current
from app.tracker.asked_texts import Texts, real_name
from app.tracker.models import MovieRecord, PartRecord, SeasonRecord, Title, TitleKind
from app.tracker.text_models import TitleText

__all__ = ("FIELDS", "Texts", "add", "keep", "left", "old", "real_name", "rename", "renew_poster", "stored_names", "turn")

FIELDS = ("name", "overview", "genres", "poster_path")


# --- a title ------------------------------------------------------------------------------------


def add(session: Session, title: Title, snapshot: Any, now: datetime) -> None:
    """Put a new title into the list with the texts of its snapshot, asked `now`. It has no old ones, so its columns
    take what the snapshot shows (the original name where the language has none); the row keeps only what the source has."""
    title.language = snapshot.language
    title.name, title.overview = snapshot.name, snapshot.overview
    title.genres, title.poster_path = list(snapshot.genres), snapshot.poster_path
    session.add(title)
    session.flush()
    session.add(TitleText(title_id=title.id, language=snapshot.language, asked_at=now, **Texts.of(snapshot).found()))
    session.flush()


def keep(session: Session, title: Title, texts: Texts, now: datetime) -> None:
    """Store the texts of a title asked anew, `now`. Its columns take them when they are in the language of now, or in the
    one the columns are in already; else only the row does (the language was changed while the source answered, or the
    texts of the other one are renewed). Texts with nothing in them count too: the source has none, the title is not
    asked again until they are old."""
    before = title.language
    row = _row(session, title, texts.language)
    if row is None:
        row = TitleText(title_id=title.id, language=texts.language)
        session.add(row)
    for field, value in texts.found().items():
        setattr(row, field, value)
    row.asked_at = now
    if texts.language in (title.language, current()):
        shown = _row(session, title, title.language)  # a title written by hand gets its row here
        if shown is not row:
            _leave(title, shown)
        _show(title, row)
    _keep_names(session, title, texts, before)
    session.flush()


def _keep_names(session: Session, title: Title, texts: Texts, before: Language) -> None:
    """The names of the seasons and films in the texts of their title, and the ones its columns show now: `before` is the
    language they were in. A season of an anime is known by the entry of its first part, its number may have changed."""
    parts = select(PartRecord.season_id, PartRecord.shikimori_id).where(PartRecord.title_id == title.id)
    first: dict[int, str] = {}
    for season_id, entry in session.execute(parts.order_by(PartRecord.season_id, PartRecord.number)):
        first.setdefault(season_id, entry)
    named: list[tuple[SeasonRecord | MovieRecord, str | None]] = [
        (season, texts.entries.get(first[season.id]) if season.id in first else texts.seasons.get(season.number))
        for season in session.scalars(select(SeasonRecord).where(SeasonRecord.title_id == title.id))
    ]
    named += [
        (film, texts.entries.get(film.shikimori_id))
        for film in session.scalars(select(MovieRecord).where(MovieRecord.title_id == title.id))
    ]
    for record, name in named:
        if not record.names:
            record.names = {before.value: record.name}
        if name:
            rename(record, name, texts.language, title.language)
        if title.language != before:
            record.name = record.names.get(title.language.value) or record.name


def renew_poster(session: Session, title_id: int, poster_path: str | None, language: Language) -> None:
    """A fresh poster from the poll of the title's own source replaces the stored one of its language (the source may
    move its pictures); an empty answer leaves it. Where the other language has the same picture (every anime and game) it
    moves too: else the way back would show an address that is gone. A title with no texts in that language yet waits for
    them: a row with a poster alone would pass for a translation."""
    title = session.get(Title, title_id)
    if title is None or not poster_path:
        return
    row = _row(session, title, language)
    shown = title.language == language
    old = title.poster_path if shown else row.poster_path if row is not None else None
    if row is not None:
        row.poster_path = poster_path
    if shown or old and title.poster_path == old:
        title.poster_path = poster_path
    if old and old != poster_path:
        session.execute(
            update(TitleText).where(TitleText.title_id == title_id, TitleText.poster_path == old)
            .values(poster_path=poster_path)
        )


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


def _leave(title: Title, row: TitleText | None) -> None:
    """The columns are about to leave the language of `row`, theirs: what they show empty is stored as empty."""
    if row is None:
        return
    for field in FIELDS:
        if getattr(row, field) is None and not getattr(title, field):
            setattr(row, field, [] if field == "genres" else "")


def _show(title: Title, row: TitleText) -> None:
    """The columns take the texts of the row, but for the fields it has none of."""
    for field in FIELDS:
        value = getattr(row, field)
        if value is not None:
            setattr(title, field, list(value) if field == "genres" else value or None)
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


def stored_names(session: Session, title_ids: Collection[int] | Select) -> dict[int, tuple[str, ...]]:
    """The names these titles have stored, one per language that has one, by title number; one read."""
    rows = session.execute(
        select(TitleText.title_id, TitleText.name)
        .where(TitleText.title_id.in_(title_ids), TitleText.name.is_not(None))
        .order_by(TitleText.title_id, TitleText.language)
    )
    names: dict[int, list[str]] = {}
    for title_id, name in rows:
        names.setdefault(title_id, []).append(name)
    return {title_id: tuple(found) for title_id, found in names.items()}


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
    left_behind = {
        (row.title_id, row.language): row for row in session.scalars(select(TitleText).where(TitleText.language != language))
    }
    having = select(TitleText.title_id).where(TitleText.language == language)
    records = [
        record for model in (SeasonRecord, MovieRecord)
        for record in session.scalars(select(model).where(model.title_id.in_(having))) if record.title_id in before
    ]
    for title, row in found:
        shown = left_behind.get((title.id, title.language))
        if shown is None:  # written by hand: its texts would be lost
            shown = _of_columns(title)
            session.add(shown)
        _leave(title, shown)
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


def old(session: Session, asked_before: Mapping[TitleKind, datetime]) -> dict[Language, list[Title]]:
    """The titles of these kinds whose stored texts in a language were asked before the moment of their kind, or nobody
    knows when: language → titles by number; one read. A language a title has no texts in is not among them."""
    if not asked_before:
        return {}
    aged = [
        (Title.kind == kind) & or_(TitleText.asked_at.is_(None), TitleText.asked_at < moment)
        for kind, moment in asked_before.items()
    ]
    rows = session.execute(
        select(TitleText.language, Title).join(Title, Title.id == TitleText.title_id).where(or_(*aged)).order_by(Title.id)
    )
    found: dict[Language, list[Title]] = {}
    for language, title in rows:
        found.setdefault(language, []).append(title)
    return found
