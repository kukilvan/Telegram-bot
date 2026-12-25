"""Which games are checked for expansions and sequels («игра для проверки») and which snapshots of that check go.

The one place of the rule (spec 5.1 of stage 6.3), for the reconciliation of `game_follow_ups` and for a press."""

from collections.abc import Collection

from sqlalchemy import select

from app.tracker import games, storage
from app.tracker.models import SourceSnapshot, Title, TitleKind, TitleStatus
from app.tracker.sources.igdb_follow_ups import SOURCE_KEY

FOLLOW_UP_STATUSES = (TitleStatus.WANT, TitleStatus.IN_PROGRESS, TitleStatus.COMPLETED)  # «Хочу», «В процессе», «Пройдено»


def for_follow_ups(status: TitleStatus, expansion: str | None) -> bool:
    """«Игра для проверки» (spec 5.1), the one place of the rule: the game is in «Хочу», «В процессе» or «Пройдено» and
    is not an expansion that needs its game (`expansion` — `GameState.expansion` of its own snapshot: a standalone
    expansion is checked as a game)."""
    return status in FOLLOW_UP_STATUSES and expansion != games.EXPANSION


def games_for_check(
    session, kind: TitleKind, title_ids: Collection[int] | None = None
) -> tuple[set[int], dict[int, ValueError]]:
    """The games of the kind (or of `title_ids` among them) that are «игра для проверки» now, in two reads, and the
    ones whose own snapshot cannot be read (title → the error): those are judged by their status alone, so they count
    (KI-55: a snapshot made and never dropped, so the check fails and reports)."""
    query = select(Title.id, Title.status).where(Title.kind == kind, Title.status.in_(FOLLOW_UP_STATUSES))
    if title_ids is not None:
        query = query.where(Title.id.in_(list(title_ids)))
    statuses = dict(session.execute(query).all())
    states = storage.own_states_of(session, select(Title.id).where(Title.id.in_(list(statuses))))
    checked: set[int] = set()
    unreadable: dict[int, ValueError] = {}
    for title_id, status in sorted(statuses.items()):
        try:
            expansion = games.expansion_of(states.get(title_id, {}))
        except ValueError as error:
            unreadable[title_id] = error
            expansion = None
        if for_follow_ups(status, expansion):
            checked.add(title_id)
    return checked, unreadable


def snapshots_of(session, kind: TitleKind, title_ids: Collection[int] | None = None) -> dict[int, SourceSnapshot]:
    """The follow-up snapshots of the games of the kind (or of `title_ids` among them), title → snapshot, in one read."""
    query = select(SourceSnapshot).where(
        SourceSnapshot.source == SOURCE_KEY, SourceSnapshot.title_id.in_(select(Title.id).where(Title.kind == kind))
    )
    if title_ids is not None:
        query = query.where(SourceSnapshot.title_id.in_(list(title_ids)))
    return {stored.title_id: stored for stored in session.scalars(query)}


def unchecked(snapshots: dict[int, SourceSnapshot], checked: Collection[int]) -> list[SourceSnapshot]:
    """The snapshots of the games that are no longer «игра для проверки» (`checked`: the games that are): they go. The
    one place of the rule «drop», for the reconciliation and for a press."""
    return [stored for title_id, stored in sorted(snapshots.items()) if title_id not in checked]
