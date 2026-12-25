"""The messages of the Steam wishlist (pure, in the language of now): it is connected, a game was added from it, its games IGDB does not know.

Spec 5 of stage 6.6. A game added later (`ADDED`) is a message of its own, never a line of a summary; several of them
waiting together are folded by `folding` into one (`added_many_text`). The keys hold no number of the profile (they are stored); what makes a fact told once is `told` and
`connected_at` of the rows, written in the session that queues the event. None of them is news of a release, so the Лента
does not show them. `TYPES` — the one list of their types."""

from collections.abc import Sequence

from app.language import Phrase, counted, say
from app.tracker.cards import plural
from app.tracker.event_words import sample

CONNECTED = "wishlist_connected"  # once: every game of the first read has been looked up; no title
ADDED = "wishlist_added"  # a game found later was added; with its title
MISSED = "wishlist_missed"  # games found later that IGDB does not know, one event a check; no title
TYPES = (CONNECTED, ADDED, MISSED)

MAX_NAMES = 10  # the games a message names; the rest are counted, or, of those added, go in the next message
MAX_NAME = 100  # letters of one name: ten names must fit into a message of Telegram

EMPTY = Phrase(
    "🎮 Вишлист Steam подключён, пока он пуст. Игры, которые вы в него положите, добавлю сам",
    "🎮 Steam wishlist connected, it is empty for now. I will add the games you put on it myself",
)
_SEARCHING = Phrase(
    "Буду искать раз в неделю и добавлю, когда найду", "I will search once a week and add what I find",
)


def _cut(name: str) -> str:
    return name if len(name) <= MAX_NAME else name[: MAX_NAME - 1] + "…"


def shown_name(name: str | None, app_id: str) -> str:
    """«Tiny Farm» in quotes, or «игра № 730» without them when Steam gave no name."""
    if not name:
        return say(f"игра № {app_id}", f"game no. {app_id}")
    return say(f"«{_cut(name)}»", f"“{_cut(name)}”")


def _names(names: Sequence[str]) -> str:
    rest = len(names) - MAX_NAMES
    return ", ".join(names[:MAX_NAMES]) + (say(f" и ещё {rest}", f" and {rest} more") if rest > 0 else "")


def connected_text(added: int, listed: int, declined: int, missed: Sequence[str]) -> str:
    """The result of the first read: how many games were added, were in the tracker already and were not brought back (the
    owner had deleted them), and which IGDB does not know (`shown_name`). Only the parts that are not zero."""
    parts = []
    if added:
        parts.append(say(
            f"добавил {added} {plural(added, 'игру', 'игры', 'игр')} в «Хочу поиграть»",
            f"added {counted(added, 'new game', 'new games')} to “Want to play”",
        ))
    if listed:
        parts.append(say(
            f"{listed} уже {plural(listed, 'была', 'были', 'были')} в трекере",
            f"{listed} {'was' if listed == 1 else 'were'} already in the tracker",
        ))
    if declined:
        parts.append(say(
            f"{declined} не вернул: вы {'её' if declined == 1 else 'их'} удаляли",
            f"{declined} not brought back: you deleted {'it' if declined == 1 else 'them'}",
        ))
    if missed:
        parts.append(say(f"не нашёл {len(missed)}: {_names(missed)}", f"{len(missed)} not found: {_names(missed)}"))
    result = ", ".join(parts)
    return say(f"🎮 Вишлист Steam подключён: {result}", f"🎮 Steam wishlist connected: {result}") if parts else str(EMPTY)


def added_text(name: str) -> str:
    return say(
        f"🎮 Из вишлиста Steam добавил «{name}» в «Хочу поиграть»",
        f"🎮 Added “{name}” from the Steam wishlist to “Want to play”",
    )


def added_many_text(names: Sequence[str]) -> str:
    """One message of several games added: a line a game."""
    lines = [f"• {_cut(name)}" for name in names]
    head = say("🎮 Из вишлиста Steam добавил в «Хочу поиграть»:", "🎮 Added from the Steam wishlist to “Want to play”:")
    return "\n".join([head, *lines])


def missed_text(names: Sequence[str]) -> str:
    """`names`: at least one, as `shown_name` gives them."""
    if len(names) == 1:
        return say(
            f"🎮 В вишлисте Steam появилась {names[0]}, но в IGDB её пока нет. {_SEARCHING}",
            f"🎮 New on the Steam wishlist: {names[0]}, but IGDB does not have it yet. {_SEARCHING}",
        )
    return say(
        f"🎮 В вишлисте Steam появились игры, которых пока нет в IGDB: {_names(names)}. {_SEARCHING}",
        f"🎮 New on the Steam wishlist, but not in IGDB yet: {_names(names)}. {_SEARCHING}",
    )


TEST_SAMPLES: list[tuple[str, Phrase, Phrase]] = [(
    "wishlist-added", Phrase("Игра из вишлиста Steam", "Game from the Steam wishlist"), sample(lambda: added_text("Hades II")),
)]
