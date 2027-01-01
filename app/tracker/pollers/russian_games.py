"""Which games are checked for Russian: the rule «игра для русского», the snapshots brought in line with it and «играю здесь» off PC.

Shared by the official check (`pollers/game_russian`), the ZoG check (`pollers/game_zog`) and the owner's page on ZoG
(`zog_page`). The rule (`for_russian`, spec 5.5 of stage 9.1b, spec 7 of stage 8.2): the game is in «Хочу» or «В
процессе», any platforms, and the app speaks Russian (`russian_on`). In English neither Steam's languages nor ZoG are
asked and nothing about Russian is shown; the snapshots stay as they are.
"""

from sqlalchemy import or_, select

from app.language import Language, current
from app.tracker import games, russian
from app.tracker.context import PRIMARY_ROLE, CoreContext
from app.tracker.game_scope import GameScope
from app.tracker.models import ExternalId, SourceSnapshot, Title, TitleKind, TitleStatus
from app.tracker.pollers.base import DueTitle

RUSSIAN_STATUSES = (TitleStatus.WANT, TitleStatus.IN_PROGRESS)  # «Хочу», «В процессе»


def russian_on() -> bool:
    """The app speaks Russian, so Russian in games is checked and shown."""
    return current() is Language.RU


def for_russian(status: TitleStatus) -> bool:
    """«Игра для русского», the one place of the rule: the game is in «Хочу» or «В процессе» and the app speaks Russian."""
    return status in RUSSIAN_STATUSES and russian_on()


def reconcile(ctx: CoreContext, kind: TitleKind, source_key: str) -> list[DueTitle]:
    """An empty snapshot of `source_key` (`russian_official`, `zog`) for every game in the two statuses without one
    (decided again in the write session that makes them), due now; none is dropped. Returns the due games, never-checked
    first, then the earliest, then by title. The caller does not call it in English."""
    now = ctx.now()
    with ctx.session_factory() as session:
        missing = _missing(session, kind, source_key)
    if missing:
        with ctx.write_session() as session:
            for title_id in _missing(session, kind, source_key):
                session.add(SourceSnapshot(title_id=title_id, source=source_key, state={}, observed_at=now, next_check_at=None))
            session.commit()
    with ctx.session_factory() as session:
        rows = session.execute(
            select(Title.id, Title.name, ExternalId.external_id)
            .join(SourceSnapshot, SourceSnapshot.title_id == Title.id)
            .join(ExternalId, (ExternalId.title_id == Title.id) & (ExternalId.role == PRIMARY_ROLE))
            .where(
                Title.kind == kind,
                Title.status.in_(RUSSIAN_STATUSES),
                SourceSnapshot.source == source_key,
                or_(SourceSnapshot.next_check_at.is_(None), SourceSnapshot.next_check_at <= now),
            )
            .order_by(SourceSnapshot.next_check_at.is_not(None), SourceSnapshot.next_check_at, Title.id)
        )
        return [
            DueTitle(title_id, kind, name, external_id, source_key, sequels=False, statuses=RUSSIAN_STATUSES)
            for title_id, name, external_id in rows
        ]


def _missing(session, kind: TitleKind, source_key: str) -> list[int]:
    """The games in the two statuses without a snapshot of `source_key`, in one read."""
    have = select(SourceSnapshot.title_id).where(SourceSnapshot.source == source_key)
    return list(session.scalars(
        select(Title.id).where(Title.kind == kind, Title.status.in_(RUSSIAN_STATUSES), Title.id.not_in(have)).order_by(Title.id)
    ))


def played_elsewhere(scope: GameScope, title_id: int, game: games.GameState) -> bool:
    """The owner has «играю здесь» in the game on a platform other than PC that the game is on (`GameScope.told`
    counts a platform without a row as marked; here only the game's own platforms count)."""
    return russian.elsewhere([platform for platform in scope.told(title_id) if games.has_platform(game, platform)])
