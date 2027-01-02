"""A movie: its own release dates are compared, and its snapshot says when to look again; the feed and the card show
the same two dates, and «Недавно» what of them came out before the film's baseline. A film in «Хочу посмотреть» gets the
release part of its status note from them, against the owner's today (`status_notes.film_release`); before the first of
them has come the card is not `released` (no «Посмотрел»; a film with no date at all is out by an earlier year): the
rule is `movie_events.is_out`, which the row «Выход» of the Список asks too (`list_releases`). The look of a film
before adding shows the same two dates (`preview_part`). A film whose stored dates cannot be read is skipped by the Лента
and the Список with one line in the log a day (KI-107); its card stays an error."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any

from app.tracker import failures, feed_released, feed_rows, movie_events, preview_parts
from app.tracker import seasons as season_logic
from app.tracker import status_notes, storage, title_texts
from app.tracker.cards import CardPart
from app.tracker.feed_released import FeedParts
from app.tracker.feed_rows import FeedBasis, FeedTitle
from app.tracker.list_releases import NOT_RELEASED, Released
from app.tracker.models import Title, TitleStatus
from app.tracker.results import PreviewPart
from app.tracker.moment_words import local_moment
from app.tracker.pollers.base import DueTitle, Poller, Seasons
from app.tracker.sources.dates import parse_date


class MoviePoller(Poller):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._spoiled_log = failures.DailyLog()  # «its own dates cannot be read», once a day per film

    def _dates(self, title_id: int, state: dict[str, Any]) -> movie_events.MovieDates | None:
        """The dates of a stored state; None — they cannot be read, with a warning: the pages skip the film."""
        try:
            return movie_events.MovieDates.from_state(state)
        except (TypeError, ValueError) as spoiled:
            self._spoiled_log.warning(
                title_id, self.ctx.now(), "title %s: its own dates cannot be read, skipped: %r", title_id, spoiled
            )
            return None

    def first_check(self, session, seasons: Sequence[season_logic.Season], state: dict[str, Any], now: datetime) -> datetime:
        return now + movie_events.check_interval_for_state(state, now.date())

    def feed(
        self, session, shown: Mapping[int, FeedTitle], basis: FeedBasis, now: datetime, seasons: Seasons | None = None
    ) -> FeedParts:
        """The dates of every film: the pieces from today on, and the dates that fall in the days of «Недавно». A film
        whose stored dates cannot be read has neither."""
        parts = FeedParts()
        for title_id, state in storage.own_states_of(session, self._active()).items():
            if title_id in shown and (dates := self._dates(title_id, state)) is not None:
                parts.pieces.extend(feed_rows.movie_pieces(shown[title_id], dates.theatrical, dates.digital, basis.today))
                parts.outs.extend(feed_released.film_outs(shown[title_id], dates.theatrical, dates.digital, basis.today))
        return parts

    def card_part(self, session, title: Title) -> CardPart:
        state = storage.own_state(session, title.id)
        theatrical, digital = parse_date(state.get("theatrical_date")), parse_date(state.get("digital_date"))
        today = local_moment(self.ctx.now(), self.settings.time_zone(session)).date()  # the owner's (rule 2)
        note = status_notes.film_release(theatrical, digital, today) if title.status == TitleStatus.WANT else ""
        released = movie_events.is_out(theatrical, digital, title.year, today)
        return CardPart(theatrical_date=theatrical, digital_date=digital, release_note=note, released=released)

    def preview_part(self, session, snapshot: Any, today: date) -> PreviewPart:
        """«Выход» of the look: the two dates of the snapshot."""
        return preview_parts.film_part(snapshot.theatrical_date, snapshot.digital_date)

    def list_releases(
        self, session, titles: Sequence[Title], basis: FeedBasis, seasons: Seasons | None = None
    ) -> dict[int, Released]:
        """The two dates of every film from one read: out by the card's rule, the later of the days that have come.
        A film whose stored dates cannot be read is not out (as a game)."""
        states = storage.own_states_of(session, self._ids_of(titles))
        found = {}
        for title in titles:
            dates = self._dates(title.id, states.get(title.id, {}))
            if dates is None:
                found[title.id] = NOT_RELEASED
                continue
            found[title.id] = Released(
                movie_events.is_out(dates.theatrical, dates.digital, title.year, basis.today),
                movie_events.last_day(dates.theatrical, dates.digital, basis.today),
            )
        return found

    def apply(self, due: DueTitle, snapshot: Any) -> int:
        now = self.ctx.now()
        today = now.date()
        with self.ctx.session_factory() as session:
            stored = storage.stored_snapshot(session, due.id, due.snapshot_source)
            old = movie_events.MovieDates.from_state(stored.state)
            new = movie_events.MovieDates.from_state(snapshot.state()).keeping_known(old)
            observed_at = stored.observed_at
        # events first: if storing the state fails, the next poll finds the same facts and the dedup key drops them
        found = self.record_all(
            due, movie_events.detect_events(due.id, due.name, old, new, observed_at, today), previous_look=observed_at
        )
        with self.ctx.write_session() as session:
            stored = storage.stored_snapshot(session, due.id, due.snapshot_source)
            title_texts.renew_poster(session, due.id, snapshot.poster_path, snapshot.language)
            stored.state = new.to_state()
            stored.observed_at = now
            stored.next_check_at = now + movie_events.check_interval(new, today)
            session.commit()
        return found
