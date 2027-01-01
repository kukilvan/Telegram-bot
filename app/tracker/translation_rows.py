"""What the owner reads of the translation of the titles in Settings (pure): how far it is, which source does not answer, how it ended.

The table of spec 4.3 of stage 8.2 in one place; no database, no network. `translation` hands over the counts."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from app.language import counted, say
from app.tracker.cards import plural, titles_word


@dataclass(frozen=True)
class SilentSource:
    """A source that failed: how many titles wait for it and until when, on the owner's wall clock."""

    name: str  # «TMDb»
    waiting: int
    until: datetime


@dataclass(frozen=True)
class TranslationBlock:
    """The lines under «Язык · Language»."""

    line: str = ""  # how far it is; empty: nothing is left, or all that is left waits for a source
    troubles: tuple[str, ...] = ()  # red, one for each source that does not answer
    working: bool = False  # titles are being asked or are about to be: the page asks again
    ended: str = ""  # nothing is left: for a page that has seen it end, a page opened later shows nothing


def translation_block(
    total: int, working: int, waiting: int, silent: Sequence[SilentSource], untranslated: int
) -> TranslationBlock:
    """`total`: the titles that can be asked; `working`: left to ask now; `waiting`: left because their own answer could
    not be read; `silent`: the sources the others wait for; `untranslated`: in the language already, but the source has no
    name for them in it."""
    left = working + waiting + sum(source.waiting for source in silent)
    if not left:
        return TranslationBlock(ended=_ended(untranslated) if total else "")
    line = ""
    if working or waiting:
        done = max(total - left, 0)
        line = say(f"Названия и описания: готово {done} из {total}", f"Names and descriptions: {done} of {total} done")
    return TranslationBlock(line, tuple(_trouble(source) for source in silent), working > 0)


def _trouble(source: SilentSource) -> str:
    count, at = source.waiting, f"{source.until:%H:%M}"
    return say(
        f"{source.name} не отвечает: {plural(count, 'ждёт', 'ждут', 'ждут')} {count} {titles_word(count)}, повторю в {at}",
        f"{source.name} does not answer: {counted(count, 'title waits', 'titles wait')}, I will try again at {at}",
    )


def _ended(untranslated: int) -> str:
    if not untranslated:
        return say("Названия и описания тайтлов — на русском", "Names and descriptions of titles are in English")
    return say(
        f"Названия и описания тайтлов — на русском, кроме {untranslated}: у источника нет перевода",
        f"Names and descriptions of titles are in English, except {untranslated}: their source has no translation",
    )
