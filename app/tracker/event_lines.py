"""The line of an event under the name of its title in «Недавно» (pure): the first line of the bot's message without the
icon of the kind and without the name.

It cuts the text by its form, the same in both languages (`docs/english-texts.md`, «Style»): after a name comes « — »,
«: » or a space and a small letter.
"""

import re
from collections.abc import Iterable

from app.tracker.kinds import KINDS

_ICONS = tuple(kind.icon for kind in KINDS.values())
# the Russian of a game names it in quotes after a short word: «В «Stray» появился…», «Для «…» вышла…». A form, not words
# of a language: an event found before the English texts is cut in the English interface too
_QUOTED = re.compile(r"\w{1,3} «")


def _after_name(line: str, name: str) -> str | None:
    """What follows `name` in the line, by the forms of spec 4.3; None: the line does not start with the name in any of
    them. A space and a capital letter after the name is a longer name («Fable» in «Fable II вышла…»), not the name."""
    if line.startswith(name):
        rest = line[len(name):]
        if rest.startswith(" (") and ")" in rest:  # an anime names its original too: «Фрирен (Sousou no Frieren) — …»
            rest = rest[rest.index(")") + 1:]
        for joint in (" — ", ": "):
            if rest.startswith(joint):
                return rest[len(joint):]
        if rest.startswith(" ") and rest[1:2].islower():
            return rest[1:]
    opening = _QUOTED.match(line)
    if opening is not None and line.startswith(f"{name}» ", opening.end()):
        return line[opening.end() + len(name) + 2:]
    return None


def event_line(text: str, names: Iterable[str]) -> str:
    """The line under the name in «Недавно»: the first line of the message without the kind's icon and without the title's
    name with what joins it, from a capital letter («📺 Укрытие — вышла серия 5 из 10» → «Вышла серия 5 из 10», “📺 Silo —
    episode 5 of 10 is out” → “Episode 5 of 10 is out”). `names`
    are tried in order (the name the event was found under, the title's now, its other names in any language: an event
    keeps the name it was found with); none fits — the line without the icon, as it is (an announcement names the new
    title first; a title renamed since its event)."""
    line = text.split("\n", 1)[0].strip()
    for icon in _ICONS:
        if line.startswith(icon):
            line = line[len(icon):].lstrip()
            break
    for name in names:
        rest = _after_name(line, name) if name else None
        if rest:
            return rest[0].upper() + rest[1:]
    return line
