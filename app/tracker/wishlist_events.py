"""The messages of the Steam wishlist (pure): it is connected, a game was added from it, its games IGDB does not know.

Spec 5 of stage 6.6. A game added later (`ADDED`) is a message of its own, never a line of a summary; several of them
waiting together are folded by `delivery` into one (`added_many_text`). The keys hold no number of the profile (they are stored); what makes a fact told once is `told` and
`connected_at` of the rows, written in the session that queues the event. None of them is news of a release, so the Лента
does not show them. `TYPES` — the one list of their types."""

from collections.abc import Sequence

from app.tracker.cards import plural

CONNECTED = "wishlist_connected"  # once: every game of the first read has been looked up; no title
ADDED = "wishlist_added"  # a game found later was added; with its title
MISSED = "wishlist_missed"  # games found later that IGDB does not know, one event a check; no title
TYPES = (CONNECTED, ADDED, MISSED)

MAX_NAMES = 10  # the games a message names; the rest are counted, or, of those added, go in the next message
MAX_NAME = 100  # letters of one name: ten names must fit into a message of Telegram

EMPTY = "🎮 Вишлист Steam подключён, пока он пуст. Игры, которые вы в него положите, добавлю сам"
_SEARCHING = "Буду искать раз в неделю и добавлю, когда найду"


def _cut(name: str) -> str:
    return name if len(name) <= MAX_NAME else name[: MAX_NAME - 1] + "…"


def shown_name(name: str | None, app_id: str) -> str:
    """«Tiny Farm» in quotes, or «игра № 730» without them when Steam gave no name."""
    if not name:
        return f"игра № {app_id}"
    return f"«{_cut(name)}»"


def _names(names: Sequence[str]) -> str:
    rest = len(names) - MAX_NAMES
    return ", ".join(names[:MAX_NAMES]) + (f" и ещё {rest}" if rest > 0 else "")


def connected_text(added: int, listed: int, declined: int, missed: Sequence[str]) -> str:
    """The result of the first read: how many games were added, were in the tracker already and were not brought back (the
    owner had deleted them), and which IGDB does not know (`shown_name`). Only the parts that are not zero."""
    parts = []
    if added:
        parts.append(f"добавил {added} {plural(added, 'игру', 'игры', 'игр')} в «Хочу поиграть»")
    if listed:
        parts.append(f"{listed} уже {plural(listed, 'была', 'были', 'были')} в трекере")
    if declined:
        parts.append(f"{declined} не вернул: вы {'её' if declined == 1 else 'их'} удаляли")
    if missed:
        parts.append(f"не нашёл {len(missed)}: {_names(missed)}")
    return f"🎮 Вишлист Steam подключён: {', '.join(parts)}" if parts else EMPTY


def added_text(name: str) -> str:
    return f"🎮 Из вишлиста Steam добавил «{name}» в «Хочу поиграть»"


def added_many_text(names: Sequence[str]) -> str:
    """One message of several games added: a line a game."""
    lines = [f"• {_cut(name)}" for name in names]
    return "\n".join(["🎮 Из вишлиста Steam добавил в «Хочу поиграть»:", *lines])


def missed_text(names: Sequence[str]) -> str:
    """`names`: at least one, as `shown_name` gives them."""
    if len(names) == 1:
        return f"🎮 В вишлисте Steam появилась {names[0]}, но в IGDB её пока нет. {_SEARCHING}"
    return f"🎮 В вишлисте Steam появились игры, которых пока нет в IGDB: {_names(names)}. {_SEARCHING}"


TEST_SAMPLES = [("wishlist-added", "Игра из вишлиста Steam", added_text("Hades II"))]
