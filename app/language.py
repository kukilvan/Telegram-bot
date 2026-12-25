"""The language the app and the bot speak, one for the whole instance, and the texts written in both (ADR 0027).

A text is a pair where it is used: `say("Сохранено", "Saved")` in a function, `Phrase("Сохранено", "Saved")` for a
constant of a module or a table. `counted` writes a number with its English noun. The language of now is one value of the
process: `start` reads it before anything speaks (the choice of Settings, else `APP_LANGUAGE`, else Russian), `choose`
sets it again; `using` gives another one to a block of code. Standard library only, so everything may import it.
"""

import json
import logging
import sqlite3
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from enum import StrEnum
from pathlib import Path

SETTING = "language"  # the row of the table `settings` that keeps the choice: "ru" or "en"


class Language(StrEnum):
    RU = "ru"
    EN = "en"


_now = Language.RU  # one value of the process: the bot, the web and the jobs speak the same language
# The language of a block (`using`). Not the value of the process: other threads and tasks must not notice the block
_block: ContextVar[Language | None] = ContextVar("language_of_the_block", default=None)


def current() -> Language:
    return _block.get() or _now


def choose(language: Language) -> None:
    """Sets the language of the process."""
    global _now
    _now = language


@contextmanager
def using(language: Language) -> Iterator[None]:
    """This language for the code of the block and what it calls (a thread of `asyncio.to_thread` too), whatever the
    process speaks."""
    token = _block.set(language)
    try:
        yield
    finally:
        _block.reset(token)


def say(ru: str, en: str) -> str:
    """The text of the language of now."""
    return str(en if current() is Language.EN else ru)


_HTML_SIGNS = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&#34;"})


class Phrase(str):
    """A constant in both languages: a `str` that holds the Russian and gives the text of now when it is shown — in
    `str()`, an f-string, a template, `+`, `%`, `format`, a slice, a change of the letter case (`_OF_NOW`).

    It is equal to its Russian and has its hash. C code that takes a `str` as it is (`", ".join`, `json`, `csv`, a
    button of aiogram) sees the Russian in any language, so a phrase leaves its module through `str()`. An f-string of a
    module, outside a function, reads a phrase once, at the import: write such a text out as a phrase of its own."""

    __slots__ = ("english",)
    english: str

    def __new__(cls, ru: str, en: str) -> "Phrase":
        phrase = super().__new__(cls, ru)
        phrase.english = str(en)
        return phrase

    def __getnewargs__(self) -> tuple[str, str]:  # a copy and a pickle keep both texts
        return str.__str__(self), self.english

    def __str__(self) -> str:
        return self.english if current() is Language.EN else str.__str__(self)

    def __format__(self, spec: str) -> str:
        return format(str(self), spec)

    def __html__(self) -> str:
        """The text of now, escaped as Jinja escapes: without it `~` of a template would join the Russian."""
        return str(self).translate(_HTML_SIGNS)

    def __add__(self, other: str) -> str:
        return str(self) + str(other) if isinstance(other, str) else NotImplemented

    def __radd__(self, other: str) -> str:
        return str(other) + str(self) if isinstance(other, str) else NotImplemented


_OF_NOW = (
    "__getitem__", "__iter__", "__len__", "__contains__", "__mod__", "format", "format_map",
    "lower", "upper", "capitalize", "casefold", "title", "swapcase",
    "strip", "lstrip", "rstrip", "removeprefix", "removesuffix", "replace", "split", "rsplit", "splitlines",
    "partition", "rpartition", "startswith", "endswith", "find", "rfind", "index", "count", "join", "encode",
)


def _of_now(name: str) -> Callable:
    method = getattr(str, name)

    def call(self, *args, **kwargs):
        return method(str(self), *args, **kwargs)

    call.__name__ = name
    return call


for _name in _OF_NOW:
    setattr(Phrase, _name, _of_now(_name))


def both_texts(phrase: Phrase) -> tuple[str, str]:
    """The Russian and the English of a phrase: what a word that carries logic is known by (a button of the menu)."""
    return str.__str__(phrase), phrase.english


def and_list(items: Sequence[str]) -> str:
    """«A, B and C»: a list in an English text (a Russian one is joined by commas alone)."""
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} and {items[-1]}"


def counted(number: int, one: str, many: str) -> str:
    """«1 title», «5 titles»: a number with its English noun (the Russian forms have functions of their own)."""
    return f"{number} {one if number == 1 else many}"


def start(database: Path | None, env_value: str) -> Language:
    """Sets the language of the process at its start: the choice kept in the database, else `APP_LANGUAGE`, else Russian.
    A value that is neither language is a line in the log and the next step; so is a database that cannot be read. It
    never fails. `database` None: there is no file."""
    choose(_kept(database) or _written(env_value) or Language.RU)
    return current()


def _kept(database: Path | None) -> Language | None:
    """The row of Settings. The base is only read, before the engine and the migrations: it may be missing, old, spoiled."""
    if database is None or not database.is_file():
        return None
    try:
        connection = sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)
        try:
            row = connection.execute("SELECT value FROM settings WHERE key = ?", (SETTING,)).fetchone()
        finally:
            connection.close()
    except (sqlite3.Error, OSError) as exc:
        logging.warning("language: the database cannot be read (%s), APP_LANGUAGE decides", exc)
        return None
    if row is None:
        return None
    try:
        return Language(json.loads(row[0]))
    except (ValueError, TypeError):
        logging.warning("language: the choice kept in the database is neither «ru» nor «en», APP_LANGUAGE decides")
        return None


def _written(env_value: str) -> Language | None:
    value = env_value.strip().lower()
    if not value:
        return None
    try:
        return Language(value)
    except ValueError:  # the value itself is not logged: anything may stand in a line of `.env`
        logging.warning("language: APP_LANGUAGE is neither «ru» nor «en», the app speaks Russian")
        return None
