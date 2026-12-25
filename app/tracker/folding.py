"""Folding (pure): which queued events are said together, one line or one message of several, and how that reads.

Several episodes of one season of one title are folded into a single line («вышли серии 5–6») — in a summary and in
«Недавно» only. Failures of several titles of one source for one reason in one pass are folded into one message, and
events of one game of one type on several platforms into one line («вышла на ПК и PS5»), in a summary and in a message
of their own alike. Two discounts in Steam or more that go out at once in messages of their own become one message, a
line a game («🎮 Скидки в Steam:»); in a summary each keeps its line. Games added from the Steam wishlist that wait
together make one message, at most `wishlist_events.MAX_NAMES` games, the rest in the next ones.

When an event may go out at all is `delivery`. The texts are read in the language of now (`event_words.worded`), so the
mark episodes are folded by is of that language too.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.language import Phrase, say
from app.tracker import failures, game_events, login_events, price_events, wishlist_events
from app.tracker.series_events import EPISODE_OUT

MESSAGE_LIMIT = 3500  # Telegram refuses more than 4096 characters; a longer summary goes in several messages
# where a series message names the title: «📺 Укрытие — вышла серия 5 из 10», “📺 Silo — episode 5 of 10 is out”
_EPISODE_MARK = Phrase(" — вышла серия ", " — episode ")


@dataclass(frozen=True)
class Pending:
    """An event waiting in the delivery queue, with its text as the owner would read it."""

    item_id: int
    event_id: int
    type: str
    title_id: int | None
    text: str
    data: dict[str, Any]
    queued_at: datetime


@dataclass(frozen=True)
class Unit:
    """One thing to say: a single event or several folded into one. It settles all its members together."""

    members: tuple[Pending, ...]
    text: str
    # the event whose buttons the unit shows: the single one; of a folded game, its first (all are of one title, the
    # buttons are its card); folded failures and episodes have none
    lead: Pending | None = None
    discounts: bool = False  # folded discounts in Steam: a link to Steam a game instead of the buttons of a lead
    new_games: bool = False  # folded games of the Steam wishlist: a row of buttons a game

    @property
    def single(self) -> Pending | None:
        return self.members[0] if len(self.members) == 1 else None


def is_report(pending: Pending) -> bool:
    """The queued event is a login report: it is outside the delivery rules (KI-73)."""
    return pending.type in login_events.TYPES


def stands_apart(pending: Pending) -> bool:
    """A message of its own, never a line of a summary: a login report and a game added from the Steam wishlist. Only
    the report ignores the hours too (`is_report`)."""
    return is_report(pending) or pending.type == wishlist_events.ADDED


def _episode_key(pending: Pending) -> tuple[Any, ...] | None:
    season, episode = pending.data.get("season"), pending.data.get("episode")
    # the last mark of the line: a name may hold one of its own. No mark of now (an event without English): not folded
    named, mark, _ = pending.text.split("\n", 1)[0].rpartition(str(_EPISODE_MARK))
    if pending.type != EPISODE_OUT or season is None or episode is None or not mark:
        return None
    return pending.title_id, named, season, pending.data.get("part")


def episode_ranges(numbers: Iterable[int]) -> str:
    """«5–6», «3, 5–6, 9»: runs of consecutive episodes become ranges."""
    runs: list[list[int]] = []
    for number in sorted(set(numbers)):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return ", ".join(str(r[0]) if len(r) == 1 else f"{r[0]}–{r[-1]}" for r in runs)


def _failure_key(pending: Pending) -> tuple[Any, ...] | None:
    if pending.type != failures.SOURCE_FAILED:
        return None
    key = failures.foldable(pending.data)
    return ("failure", *key) if key is not None else None


def fold(queue: Sequence[Pending], *, episodes: bool, discounts: bool = False) -> list[Unit]:
    """Units in queue order. Two or more failures with the same source, reason and pass become one unit with a common
    text and no buttons; two or more events of one game with the same type and dates, one unit with the list of their
    platforms and the buttons of the first; with `episodes`, episodes of one season of one title (two or more) become one
    unit too; with `discounts`, all the discounts in Steam (two or more) become one, or several when the text would not
    fit into Telegram; the games added from the Steam wishlist (two or more) always become one, by
    `wishlist_events.MAX_NAMES`. A folded unit stands at the place of its first member. The folded episodes keep the second line
    of the latest one."""
    def key_of(pending: Pending) -> tuple[Any, ...] | None:
        if (key := _failure_key(pending)) is not None:
            return key
        if pending.type == wishlist_events.ADDED:
            return ("wishlist",)
        if discounts and price_events.foldable(pending.type, pending.data):
            return ("discounts",)
        if (key := game_events.fold_key(pending.type, pending.title_id, pending.data)) is not None:
            return ("platforms", *key)
        if episodes and (key := _episode_key(pending)) is not None:
            return ("episodes", *key)
        return None

    groups: dict[tuple[Any, ...], list[Pending]] = {}
    for pending in queue:
        key = key_of(pending)
        if key is not None:
            groups.setdefault(key, []).append(pending)
    folded = {
        key: members
        for key, members in groups.items()
        if len(members) > 1 and (key[0] != "episodes" or len({m.data["episode"] for m in members}) > 1)
    }

    units: list[Unit] = []
    done: set[tuple[Any, ...]] = set()
    for pending in queue:
        key = key_of(pending)
        members = folded.get(key) if key is not None else None
        if members is None:
            units.append(Unit((pending,), pending.text, pending))
        elif key not in done:
            done.add(key)
            if key[0] == "failure":
                units.append(Unit(tuple(members), _failures_text(key, members)))
            elif key[0] == "platforms":
                units.append(Unit(tuple(members), game_events.folded_text(key[1], [m.data for m in members]), members[0]))
            elif key[0] == "wishlist":
                units.extend(_new_games_units(members))
            elif key[0] == "discounts":
                for text, held in price_events.folded_messages([m.data for m in members], MESSAGE_LIMIT):
                    units.append(Unit(tuple(members[i] for i in held), text, discounts=True))
            else:
                units.append(Unit(tuple(members), _episodes_text(key, members)))
    return units


def _new_games_units(members: Sequence[Pending]) -> Iterable[Unit]:
    """One unit for every `wishlist_events.MAX_NAMES` games; a game left alone reads as it was queued."""
    for start in range(0, len(members), wishlist_events.MAX_NAMES):
        pack = tuple(members[start:start + wishlist_events.MAX_NAMES])
        if len(pack) == 1:
            yield Unit(pack, pack[0].text, pack[0])
        else:
            text = wishlist_events.added_many_text([m.data["name"] for m in pack])
            yield Unit(pack, text, new_games=True)


def _failures_text(key: tuple[Any, ...], members: Sequence[Pending]) -> str:
    _, source, reason, _ = key
    prefix = members[0].data.get("prefix", "")  # a test sample says so in front of its text
    return prefix + failures.message_many(source, reason, [m.data["title_name"] for m in members])


def _episodes_text(key: tuple[Any, ...], members: Sequence[Pending]) -> str:
    latest = max(members, key=lambda m: m.data["episode"])
    numbers = episode_ranges(m.data["episode"] for m in members)
    head = say(f"{key[2]} — вышли серии {numbers}", f"{key[2]} — episodes {numbers} are out")
    tail = latest.text.split("\n", 1)[1] if "\n" in latest.text else ""
    return f"{head}\n{tail}" if tail else head
