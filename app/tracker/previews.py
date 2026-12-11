"""The look («Просмотр») of a suggestion before adding: what its source knows of it now, read the way an add reads it, stored nowhere.

`Previews.preview` takes the snapshot an add takes (`Poller.snapshot_to_add`: a game with the Russian texts of Steam,
an anime with its whole chain) and fills `TitlePreview` from it; the part that depends on the kind («Выход»,
«Платформы») is the poller's `preview_part`, on the owner's today read once here (rule 2). The failures are those of
`add_title`: KeyError for a kind without a source, `BadExternalId`, `SourceNotConfigured` and `SourceFailed`; None when
the source has nothing at the id. `known_title` tells a suggestion that is a title of the list already, by the ids
alone. Nothing is written and no event is recorded (spec 9.2c · 5, 4.2).
"""

import asyncio
from typing import TYPE_CHECKING, Any

from app.tracker.cards import SourceRef
from app.tracker.context import CoreContext
from app.tracker.errors import SourceFailed, SourceNotConfigured
from app.tracker.models import TitleKind
from app.tracker.moment_words import local_moment
from app.tracker.results import PreviewPart, TitlePreview
from app.tracker.titles import check_external_id

if TYPE_CHECKING:
    from app.tracker.pollers.base import Poller
    from app.tracker.polling import Pollers


class Previews:
    def __init__(self, ctx: CoreContext, pollers: "Pollers") -> None:
        self.ctx = ctx
        self.pollers = pollers

    async def known_title(self, kind: TitleKind, external_id: str) -> int | None:
        """The number of the title of the list that `external_id` of the kind's source names, by the poller's
        `known_ids`, before any source is asked (a title in the list has its card, not a look); None: not in the list.
        The failures of `preview` but the source's."""
        check_external_id(kind, external_id)
        poller = self.pollers.of(kind)
        return await asyncio.to_thread(self._known, poller, external_id)

    def _known(self, poller: "Poller", external_id: str) -> int | None:
        with self.ctx.session_factory() as session:
            return poller.known_ids(session, [external_id]).get(external_id)

    async def preview(self, kind: TitleKind, external_id: str) -> TitlePreview | None:
        """The look of the suggestion `external_id` of the kind's source; None when the source has nothing there."""
        check_external_id(kind, external_id)
        poller = self.pollers.of(kind)
        try:
            snapshot = await poller.snapshot_to_add(external_id)
        except SourceNotConfigured:
            raise
        except Exception as exc:
            raise SourceFailed(poller.source.source_key) from exc
        if snapshot is None:
            return None
        part = await asyncio.to_thread(self._part, poller, snapshot)
        return TitlePreview(
            kind=kind,
            name=snapshot.name,
            original_name=snapshot.original_name,
            year=snapshot.year,
            genres=tuple(snapshot.genres),
            poster_path=snapshot.poster_path,
            overview=snapshot.overview or "",
            source=SourceRef(poller.source.source_key, snapshot.external_id, part.source_url),
            part=part,
        )

    def _part(self, poller: "Poller", snapshot: Any) -> PreviewPart:
        """The kind's part, on the owner's today, in one read-only session (what the part reads of the settings too)."""
        with self.ctx.session_factory() as session:
            today = local_moment(self.ctx.now(), self.pollers.settings.time_zone(session)).date()
            return poller.preview_part(session, snapshot, today)
