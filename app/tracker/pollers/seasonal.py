"""What a series and an anime share: their seasons decide when to look again, what the feed shows and what the card
lists, and what came out in the days of «Недавно». An anime's source gives the moment of an episode, so its days and hours are the owner's (`KINDS[…].local_times`).
The card also gets the release part of its status note: where the seasons have got (`status_notes.seasonal_release`).
The card is `released` by `seasons.is_out`, which the row «Выход» of the Список asks too (`list_releases`). The look
before adding (`preview_part`) counts the seasons of the snapshot and says when the last one starts, or, where the kind
has a schedule (`preview_next`: an anime), the next episode first."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any

from app.tracker import feed_released, feed_rows, preview_parts, series_events, status_notes, storage
from app.tracker import seasons as season_logic
from app.tracker.cards import CardPart
from app.tracker.feed_released import FeedParts
from app.tracker.feed_rows import FeedBasis, FeedTitle
from app.tracker.kinds import KINDS
from app.tracker.list_releases import Released
from app.tracker.models import Title
from app.tracker.results import PreviewPart
from app.tracker.moment_words import episode_when
from app.tracker.pollers.base import Poller, Seasons


class SeasonalPoller(Poller):
    preview_next = False  # the look names the next episode of the schedule before the start of the last season

    def first_check(self, session, seasons: Sequence[season_logic.Season], state: dict[str, Any], now: datetime) -> datetime:
        return now + series_events.check_interval(series_events.ShowState.of(seasons, state), now)

    def read_seasons(self, session, titles: Sequence[Title]) -> Seasons:
        return storage.load_seasons_of(session, self._ids_of(titles))

    def feed(
        self, session, shown: Mapping[int, FeedTitle], basis: FeedBasis, now: datetime, seasons: Seasons | None = None
    ) -> FeedParts:
        """The dated episodes of all the titles of the kind, by parts of seasons: the pieces from today on and the
        episodes out in the days of «Недавно» (the films of an anime franchise are never among them), both cut from one
        read of the seasons (three reads), or from the seasons given."""
        local = basis.tz if KINDS[self.kind].local_times else None  # the source gives the moment, not only the day
        parts = FeedParts()
        if seasons is None:
            seasons = storage.load_seasons_of(session, self._active())
        for title_id, own in seasons.items():
            if title_id in shown:
                parts.pieces.extend(feed_rows.season_pieces(shown[title_id], own, basis.gap, local, basis.today))
                parts.outs.extend(feed_released.season_outs(shown[title_id], own, basis.gap, local, basis.today, now))
        return parts

    def card_part(self, session, title: Title) -> CardPart:
        """Where the seasons have got, a row per season with the owner's mark and score (the web), the release part of
        the status note by the title's status, and whether a season has something out (`released`)."""
        loaded = storage.load_seasons(session, title.id)
        watched = {record.number for record, _ in loaded if record.watched}
        marks = {record.number: season_logic.SeasonMark(record.id, record.watched, record.score) for record, _ in loaded}
        now, gap = self.ctx.now(), self.settings.part_gap(session)
        view = season_logic.summarize((season for _, season in loaded), watched, now, gap)
        rows = season_logic.rows((season for _, season in loaded), marks, now, gap)
        tz = self.settings.time_zone(session) if KINDS[self.kind].local_times else None
        out = sum(row.can_mark for row in rows)
        return CardPart(
            seasons=view, season_rows=rows, tz=tz,
            release_note=status_notes.seasonal_release(title.status, view, out, tz),
            released=season_logic.is_out((season for _, season in loaded), now),
        )

    def preview_part(self, session, snapshot: Any, today: date) -> PreviewPart:
        """«Выход» of the look: the head of the kind (`preview_head`), then the next episode or the last season's start."""
        now = self.ctx.now()
        tz = self.settings.time_zone(session) if KINDS[self.kind].local_times else None
        seasons = [season for season in self.first_seasons(snapshot, now) if season.number >= 1]
        return preview_parts.seasonal_part(self.preview_head(snapshot, seasons), seasons, now, tz, self.preview_next)

    def preview_head(self, snapshot: Any, seasons: Sequence[season_logic.Season]) -> str:
        """The first line of «Выход» of the look: the counts and the state of the kind."""
        raise NotImplementedError

    def list_releases(
        self, session, titles: Sequence[Title], basis: FeedBasis, seasons: Seasons | None = None
    ) -> dict[int, Released]:
        """The seasons of every title from three reads (none when they are given): out by the card's rule, the day of the
        latest episode out (an anime's on the owner's clock)."""
        now = self.ctx.now()
        local = basis.tz if KINDS[self.kind].local_times else None
        loaded = self.read_seasons(session, titles) if seasons is None else seasons
        found = {}
        for title in titles:
            own = loaded.get(title.id, [])
            last = season_logic.last_out(own, now)
            found[title.id] = Released(season_logic.is_out(own, now), episode_when(last, local)[0] if last else None)
        return found
