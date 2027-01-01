"""A game: the dates of its platforms are compared for the country of the stores, and the owner is told only about the
platforms of «Мои платформы» marked «играю здесь». The platforms of the game are kept beside it with that mark.

A game is added with the texts of Steam (`snapshot_to_add`); the polls take IGDB alone, and the name and the
description stay as they were added (like a film's). Every platform of the tracker the game is on gets its row; the
mark is set where the platform is one of «Мои платформы» at that moment (spec 6.3 of part 6.1). The feed and the card
show the dates of the country of the stores as it is now: the feed only the platforms the owner is told about, the
card every platform of «Мои платформы» the game is on, with its mark (spec 8 and 9.1). At the end of each polling pass
the Steam prices of the games are checked (`pollers/game_prices`, part 6.2), then their expansions and the new games of
their series (`pollers/game_follow_ups`, stage 6.3), then Russian in them (`pollers/game_russian`, stage 9.1b — also the
line of the card), then their fan Russian on ZoG (`pollers/game_zog`); the page in Steam is told here, by IGDB:
its previous snapshot had no Steam number, the new one has, and the game is one for prices by the new snapshot. What
the owner reads of the prices (the block of the card, the mark of the list) is `pollers/game_steam`; of the expansions
and sequels (the blocks of the card, the line of the parent) `pollers/game_follow_ups`, and the word «дополнение» after the
name of an expansion in the List is `list_tags` (spec 7.4 of stage 6.3). The release part of the card's status note
comes from the same rows of platforms (`game_rows.release_note`, spec 9.2c · 3, 4.3); a game out on no platform yet is
not `released` (no «Начал играть», no «Прошёл», `game_rows.is_out`); the row «Выход» of the Список asks the same rule
(`list_releases`). The look of a game before adding lists every platform of the tracker it is on with the same rows
(`preview_part`). A game deleted is remembered in the rows of the Steam wishlist, so no check of it brings the game back
(`before_delete`); one added is followed there again (`store_extras`, spec 4.5 of stage 6.6). The card says «В желаемое
Steam», «В вишлисте Steam» or «Куплено в Steam», and the filter of the Список asks the same rule (`list_wishable`,
`game_rows.can_wish`). A game bought in Steam (`game_rows.bought`) is no game for prices: no block, no mark, no
messages, «появилась страница в Steam» included (spec 5 of stage 6.7).
"""

import logging
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime
from typing import Any

from sqlalchemy import select

from app.language import Phrase
from app.tracker import game_events, game_rows, games, preview_parts, price_events, storage, title_texts, wishlist_store
from app.tracker import seasons as season_logic
from app.tracker.asked_texts import TextsAsk
from app.tracker.cards import CardPart
from app.tracker.moment_words import local_moment
from app.tracker.context import PRIMARY_ROLE
from app.tracker.feed_released import FeedParts
from app.tracker.feed_rows import FeedBasis, FeedTitle, Piece
from app.tracker.game_scope import GameScope
from app.tracker.list_releases import NOT_RELEASED, Released
from app.tracker.models import ExternalId, GamePlatformRecord, SeasonRecord, Title, TitleStatus
from app.tracker.platforms import Platform
from app.tracker.pollers.base import DueTitle, Poller, Seasons
from app.tracker.results import PreviewPart
from app.tracker.pollers.game_follow_ups import GameFollowUps
from app.tracker.pollers.game_prices import GamePrices, steam_number
from app.tracker.pollers.game_russian import GameRussian
from app.tracker.pollers.game_steam import GameSteam
from app.tracker.pollers.game_zog import GameZog
from app.tracker.sources.igdb_games import SOURCE_KEY as IGDB
from app.tracker.wishlist_models import WishlistOutcome


EXPANSION_TAG = Phrase("дополнение", "expansion")  # the word after the name of an expansion in the List and the Archive


def _new_rows(session, title_id: int, game: games.GameState, mine: Sequence[Platform]) -> None:
    """A row for every platform of the tracker the game is on and has no row of yet (a cancelled one too), with the
    mark where the platform is one of the owner's."""
    stored = set(session.scalars(select(GamePlatformRecord.platform).where(GamePlatformRecord.title_id == title_id)))
    for platform in Platform:
        if platform.value not in stored and games.has_platform(game, platform):
            session.add(GamePlatformRecord(title_id=title_id, platform=platform.value, playing=platform in mine))


class GamePoller(Poller):
    """`price_source`: the source of the Steam prices (`SteamPriceSource`), None — prices are not checked;
    `follow_up_source`: the source of the follow-up check (`IgdbFollowUpSource`), None — no check;
    `language_source`: the source of Steam's languages (`SteamLanguageSource`), None — no Russian check;
    `zog_source`: the ZoG client (`ZogProvider`), None — no fan Russian."""

    def __init__(
        self, *args: Any, price_source: Any = None, follow_up_source: Any = None, language_source: Any = None,
        zog_source: Any = None,
    ) -> None:
        super().__init__(*args)
        self.price_source = price_source
        self.prices = GamePrices(self.kind, price_source, self.ctx, self.settings)
        self.steam = GameSteam(self.kind, price_source, self.ctx, self.settings)
        self.follow_ups = GameFollowUps(self.kind, follow_up_source, self.ctx, self.settings, self.known_ids)
        self.russian = GameRussian(self.kind, language_source, self.ctx, self.settings)
        self.zog = GameZog(self.kind, zog_source, self.ctx, self.settings)

    async def snapshot_to_add(self, external_id: str) -> Any:
        return await self.source.snapshot_to_add(external_id)

    def first_check(
        self, session, seasons: Sequence[season_logic.Season], state: dict[str, Any], now: datetime
    ) -> datetime:
        scope = GameScope.read(self.settings, session)
        return now + games.check_interval(games.GameState.from_state(state), scope.country, now.date())

    def store_extras(self, session, title_id: int, records: dict[int, SeasonRecord], snapshot: Any) -> None:
        """The platforms of the game, each with the mark «играю здесь» where it is one of «Мои платформы» now; its rows of
        the Steam wishlist say the game is in the list (the check that adds it says so itself afterwards)."""
        _new_rows(session, title_id, snapshot.game, GameScope.read(self.settings, session).mine)
        wishlist_store.mark(session, WishlistOutcome.LISTED, snapshot.external_id, snapshot.game.steam_id)

    def before_delete(self, session, title_id: int) -> None:
        """The rows of the Steam wishlist of the game, by its IGDB number and by its Steam number, become `declined`. Of
        the state only that number is read: a spoiled one must not keep the game from being deleted."""
        state = storage.own_state(session, title_id)
        steam_id = state.get("steam_id") if isinstance(state, dict) else None
        igdb_id = session.scalar(
            select(ExternalId.external_id).where(
                ExternalId.title_id == title_id, ExternalId.source == IGDB, ExternalId.role == PRIMARY_ROLE
            )
        )
        wishlist_store.mark(session, WishlistOutcome.DECLINED, igdb_id, steam_id)

    def feed(
        self, session, shown: Mapping[int, FeedTitle], basis: FeedBasis, now: datetime, seasons: Seasons | None = None
    ) -> FeedParts:
        """The release dates of the games the owner is told about; a game has no schedule of «Недавно» (no outs). A game
        whose stored state cannot be read has no pieces, with a warning: the Лента and the Список still open."""
        scope = GameScope.read(self.settings, session, self._active())
        pieces: list[Piece] = []
        for title_id, state in storage.own_states_of(session, self._active()).items():
            if title_id in shown:
                try:
                    game = games.GameState.from_state(state)
                except ValueError as spoiled:
                    logging.warning("title %s: its own state cannot be read for the feed: %r", title_id, spoiled)
                    continue
                pieces += game_rows.feed_pieces(shown[title_id], game, scope.told(title_id), scope.country, basis.today)
        return FeedParts(pieces)

    def card_part(self, session, title: Title) -> CardPart:
        game = games.GameState.from_state(storage.own_state(session, title.id))
        scope = GameScope.read(self.settings, session, [title.id])
        tz = self.settings.time_zone(session)
        today = local_moment(self.ctx.now(), tz).date()
        rows = game_rows.platform_rows(game, scope.mine, scope.marks_of(title.id), scope.country, today)
        marks = wishlist_store.marks(session)
        library = wishlist_store.library_games(session)
        igdb_id = storage.own_id(session, title.id, IGDB) if marks is not None else None
        wish = game_rows.can_wish(game, igdb_id, scope.mine, title.status, marks, library)
        return CardPart(
            platforms=rows,
            store_links=game_rows.store_links(
                game, scope.mine, scope.country, title.original_name or title.name, wish=wish
            ),
            in_wishlist=game_rows.in_wishlist(game, igdb_id, scope.mine, marks),
            bought=game_rows.has_steam_link(game, scope.mine) and game_rows.bought(game, library),
            platform_note=game_rows.platform_note(game, rows),
            outside_date=game_rows.outside_date(game, scope.mine, scope.country),
            steam=self.steam.card_block(session, title, game, scope, library),
            russian=self.russian.card_view(session, title, game, scope, tz, self.zog.card_fan(session, title, tz)),
            parent=self.follow_ups.parent(session, game),
            follow_ups=self.follow_ups.card_view(session, title, game, scope, tz),
            source_url=game.igdb_url or "",
            release_note=game_rows.release_note(game, rows, scope.country, today, title.status),
            released=game_rows.is_out(game, scope.country, today, title.year),
        )

    def preview_part(self, session, snapshot: Any, today: date) -> PreviewPart:
        """«Платформы» of the look: every platform of the tracker the game is on, with the card's words for the country
        of the stores (`game_rows.platform_rows`, unmarked: nothing is stored), and its IGDB page."""
        country = GameScope.read(self.settings, session).country
        rows = game_rows.platform_rows(snapshot.game, tuple(Platform), {}, country, today)
        return replace(preview_parts.platforms_part(rows), source_url=snapshot.game.igdb_url or "")

    def list_releases(
        self, session, titles: Sequence[Title], basis: FeedBasis, seasons: Seasons | None = None
    ) -> dict[int, Released]:
        """The dates of every game for the country of the stores from one read: out by the card's rule, on any platform
        of the tracker, marked or not; the latest release that has come. A game whose stored state cannot be read is not
        out, with a warning (the list still opens)."""
        states = storage.own_states_of(session, self._ids_of(titles))
        country = GameScope.read(self.settings, session).country  # no title numbers: no marks are read
        found = {}
        for title in titles:
            try:
                game = games.GameState.from_state(states.get(title.id, {}))
            except ValueError as spoiled:
                logging.warning("title %s: its own state cannot be read for the list: %r", title.id, spoiled)
                found[title.id] = NOT_RELEASED
                continue
            found[title.id] = Released(
                game_rows.is_out(game, country, basis.today, title.year), game_rows.last_day(game, country, basis.today)
            )
        return found

    def list_wishable(self, session, titles: Sequence[Title]) -> set[int]:
        """The games that «can be wished», by the card's rule (`game_rows.can_wish`): one read of the wishlist, of the
        library, of the states, of the ids and of «Мои платформы» for all of them, none without a game in «Хочу
        поиграть». A game whose stored state cannot be read cannot be, with a warning."""
        wanted = [title for title in titles if title.status == TitleStatus.WANT]
        marks = wishlist_store.marks(session) if wanted else None
        if marks is None:
            return set()
        states = storage.own_states_of(session, self._ids_of(wanted))
        igdb_ids = dict(session.execute(
            select(ExternalId.title_id, ExternalId.external_id).where(
                ExternalId.title_id.in_(self._ids_of(wanted)), ExternalId.source == IGDB,
                ExternalId.role == PRIMARY_ROLE,
            )
        ).all())
        mine = GameScope.read(self.settings, session).mine  # no title numbers: no marks «играю здесь» are read
        library = wishlist_store.library_games(session)
        found = set()
        for title in wanted:
            try:
                game = games.GameState.from_state(states.get(title.id, {}))
            except ValueError as spoiled:
                logging.warning("title %s: its own state cannot be read for the wishlist: %r", title.id, spoiled)
                continue
            if game_rows.can_wish(game, igdb_ids.get(title.id), mine, title.status, marks, library):
                found.add(title.id)
        return found

    def list_marks(self, session, titles: Sequence[Title]) -> dict[int, str]:
        """«−30 %» for the games of the list with a Steam discount going (`pollers/game_steam`)."""
        return self.steam.marks(session, titles)

    def list_tags(self, session, titles: Sequence[Title]) -> dict[int, str]:
        """«дополнение» for the games that are expansions, of either kind (spec 7.4 of stage 6.3); one read for all of them.
        A game whose stored state cannot be read has none."""
        states = storage.own_states_of(session, select(Title.id).where(Title.id.in_([title.id for title in titles])))
        tags: dict[int, str] = {}
        for title_id, state in states.items():
            try:
                if games.expansion_of(state) is not None:
                    tags[title_id] = str(EXPANSION_TAG)
            except ValueError as spoiled:
                logging.warning("title %s: its own state cannot be read for the list: %r", title_id, spoiled)
        return tags

    def texts_asks(self, session, titles: Sequence[Title], own_ids: Mapping[int, str]) -> list[TextsAsk]:
        """By the number in Steam too, as the snapshot has it: nothing else of the snapshot is read, so a spoiled one does
        not keep the game from its texts."""
        states = storage.own_states_of(session, self._ids_of(titles))
        numbers = {title_id: str(state.get("steam_id") or "") for title_id, state in states.items()}
        return [
            TextsAsk(title.id, own_ids[title.id], steam_id=number if number.isdigit() else None)
            for title in titles for number in (numbers.get(title.id, ""),)
        ]

    def export_extras(self, session, title_ids: Collection[int]) -> dict[int, dict[str, Any]]:
        """`{"expansion_of": <name of the base game>}` for the expansions among the games `title_ids`: the name in the list
        when the list has the base game (the smaller number when two titles have its id), else the name IGDB gave. A game
        whose own state cannot be read is left out, with a warning."""
        states = storage.own_states_of(session, select(Title.id).where(Title.id.in_(list(title_ids)), Title.kind == self.kind))
        asked: dict[int, games.Parent] = {}
        for title_id, state in states.items():
            try:
                if games.expansion_of(state) is not None and state.get("parent") is not None:
                    asked[title_id] = games.Parent.from_state(state["parent"])
            except ValueError as spoiled:
                logging.warning(
                    "export: title %s: the expansion of a game cannot be read, left out: %r", title_id, spoiled
                )
        listed: dict[str, int] = {}
        for external_id, title_id in session.execute(
            select(ExternalId.external_id, ExternalId.title_id).where(
                ExternalId.source == IGDB, ExternalId.external_id.in_({parent.id for parent in asked.values()})
            )
        ):
            listed[external_id] = min(title_id, listed.get(external_id, title_id))
        rows = session.execute(select(Title.id, Title.name).where(Title.id.in_(set(listed.values()))))
        names = {number: name for number, name in rows}
        base_name = {title_id: names.get(listed.get(parent.id, -1), parent.name) for title_id, parent in asked.items()}
        return {title_id: {"expansion_of": name} for title_id, name in base_name.items()}

    @property
    def offers_follow_ups(self) -> bool:
        return self.follow_ups.source is not None

    def after_marks(self, session, title_ids: Collection[int] | None) -> None:
        """A press ends the checks of the games at once (spec 3.1 of stage 9.1b). The price part: the price snapshots
        of the games no longer «игра для цен» go with their undelivered Steam events (`GamePrices.drop_unpriced`); the
        follow-up part: the follow-up snapshots of the games no longer «игра для проверки» go
        (`GameFollowUps.drop_unchecked`, KI-53); the Russian part: the undelivered Russian events of the games no longer
        in «Хочу» or «В процессе» are withdrawn, their snapshots stay (`GameRussian.withdraw_left`)."""
        self.prices.drop_unpriced(session, title_ids)
        self.follow_ups.drop_unchecked(session, title_ids)
        self.russian.withdraw_left(session, title_ids)

    def apply(self, due: DueTitle, snapshot: Any) -> int:
        now = self.ctx.now()
        today = now.date()
        with self.ctx.session_factory() as session:
            stored = storage.stored_snapshot(session, due.id, due.snapshot_source)
            old = games.GameState.from_state(stored.state)
            observed_at = stored.observed_at
            # the marks as they are when IGDB has answered: one set while the events are queued counts from the next
            # check (as KI-22); one set while IGDB was answering counts already in this one
            scope = GameScope.read(self.settings, session, [due.id])
            title = session.get(Title, due.id)
            status = title.status
            # the tracker follows the game from adding or from «Вернуть в список», the later one (KI-36)
            since = max(moment for moment in (title.added_at, title.restored_at) if moment is not None).date()
            original_name = title.original_name or title.name  # the Meta store is searched in English
            library = wishlist_store.library_games(session)
        new = games.carry_over(old, snapshot.game)
        if snapshot.steam_unsure and old.steam_id:
            new = replace(new, steam_id=old.steam_id)  # a silent Steam starts no prices anew (spec 3.3 of stage 6.7)
        events = game_events.detect_events(
            due.id, due.name, old, new, scope.country, scope.told(due.id), observed_at, today, since, original_name
        )
        # «появилась страница в Steam» only where prices would be checked: without a source of prices there are none
        steam_id = steam_number(status, new, scope.told(due.id), library) if self.price_source is not None else None
        if not old.steam_id and steam_id is not None:
            events.append(price_events.steam_page_event(due.id, due.name, steam_id))
        # events first: if storing the state fails, the next poll finds the same facts and the dedup key drops them
        found = self.record_all(due, events, previous_look=observed_at)
        with self.ctx.write_session() as session:
            stored = storage.stored_snapshot(session, due.id, due.snapshot_source)
            title_texts.renew_poster(session, due.id, snapshot.poster_path, snapshot.language)
            _new_rows(session, due.id, new, scope.mine)  # a platform IGDB added: marked as the events counted it
            stored.state = new.state()
            stored.observed_at = now
            stored.next_check_at = now + games.check_interval(new, scope.country, today)
            session.commit()
        return found

    async def end_of_pass(self) -> list[tuple[DueTitle, Exception]]:
        """The Steam prices of the games (`pollers/game_prices`), then their expansions and sequels
        (`pollers/game_follow_ups`), then Russian in them (`pollers/game_russian`), then their fan Russian on ZoG
        (`pollers/game_zog`). A bug in one check goes to the log with its traceback and leaves the others."""
        broken: list[tuple[DueTitle, Exception]] = []
        checks = (
            ("price", self.prices.check), ("follow-up", self.follow_ups.check), ("Russian", self.russian.check),
            ("ZoG", self.zog.check),
        )
        for name, check in checks:
            try:
                broken += await check()
            except Exception:
                logging.exception("the %s check of the games at the end of the pass failed", name)
        return broken
