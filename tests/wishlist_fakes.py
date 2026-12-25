"""What the tests of the Steam wishlist and library share: both faked, a fake source of games by Steam numbers, and the
core around them with a clock and a sender of the test (`World`)."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.games import GameState
from app.tracker.models import Event, Title, TitleKind
from app.tracker.sources.igdb_games import GameSnapshot
from app.tracker.sources.igdb_wishlist import SteamMatch
from app.tracker.sources.steam_wishlist import Wish
from app.tracker.wishlist_models import LibraryGameRecord, WishlistGameRecord, WishlistRecord

T0 = datetime(2026, 12, 24, 11, 5, tzinfo=timezone.utc)  # 14:05 in Moscow
NAIVE = T0.replace(tzinfo=None)
ONE, TWO = "76561190000000001", "76561190000000002"
OLD = datetime(2026, 1, 1)


def wishes(*numbers, at=OLD):
    return tuple(Wish(str(number), at) for number in numbers)


def game(external_id, name="", steam_id=None, **state):
    """A snapshot of a game of IGDB; `steam_id` — the number IGDB has first."""
    name = name or f"Game {external_id}"
    return GameSnapshot(str(external_id), name, name, 2020, game=GameState(steam_id=steam_id, **state))


class FakeSender:
    def __init__(self):
        self.sent = []
        self.buttons = []  # under each message: (name, arg)
        self.actions = []  # under each message: the buttons themselves

    async def send(self, message, actions=()):
        self.sent.append(message)
        self.buttons.append([(action.name, action.arg) for action in actions])
        self.actions.append(list(actions))


class FakeWishlist:
    """`answers` by profile: a tuple of wishes, None (hidden) or an exception; `gate` holds an answer back."""

    def __init__(self):
        self.pages = {"id/primer": ONE, f"profiles/{ONE}": ONE, f"profiles/{TWO}": TWO}
        self.answers = {ONE: wishes(10, 20), TWO: wishes(30)}
        self.asked, self.asked_pages = [], []
        self.gate = None

    async def profile(self, path):
        self.asked_pages.append(path)
        page = self.pages.get(path)
        if isinstance(page, Exception):
            raise page
        return page

    async def wishlist(self, profile):
        self.asked.append(profile)
        answer = self.answers[profile]
        if self.gate is not None:
            await self.gate.wait()
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeLibrary:
    """`answers` by profile: a set of Steam numbers, None (hidden) or an exception; `gate` holds an answer back; `enabled`:
    there is a key."""

    def __init__(self, enabled=True):
        self.enabled = enabled
        self.answers = {ONE: frozenset({"10", "50"}), TWO: frozenset({"60"})}
        self.asked = []
        self.gate = None

    async def library(self, profile):
        self.asked.append(profile)
        answer = self.answers[profile]
        if self.gate is not None:
            await self.gate.wait()
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeGames:
    """The source of games. `known`: a Steam number → its games of IGDB, the best first; `names`: its name in Steam;
    `fails`: the number of the request (from 0) → the exception it ends with; `gate` holds an answer back."""

    source_key = "igdb"

    def __init__(self):
        self.known, self.names, self.fails = {}, {}, {}
        self.asked = []  # the packs
        self.gate = None

    def put(self, app_id, *snapshots):
        self.known[str(app_id)] = snapshots or (game(f"9{app_id}", steam_id=str(app_id)),)

    async def snapshots_by_steam(self, app_ids):
        place = len(self.asked)
        self.asked.append(list(app_ids))
        if self.gate is not None:
            await self.gate.wait()
        if place in self.fails:
            raise self.fails[place]
        return {n: SteamMatch(self.names.get(n), tuple(self.known.get(n, ()))) for n in app_ids}

    async def snapshot_to_add(self, external_id):
        return next((s for found in self.known.values() for s in found if s.external_id == external_id), None)

    snapshot = snapshot_to_add


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


class World:
    def __init__(self, url="sqlite://", games=True, library=None, prices=None):
        self.steam, self.igdb, self.clock, self.sender = FakeWishlist(), FakeGames(), Clock(), FakeSender()
        self.factory = create_session_factory(url)
        self.tracker = Tracker(
            self.factory, clock=self.clock, sender=self.sender, default_tz=ZoneInfo("Europe/Moscow"),
            sources={TitleKind.GAME: self.igdb} if games else {}, wishlist_source=self.steam,
            library_source=library, price_source=prices,
        )
        self.library = library

    async def settle(self):
        """The check that runs ends."""
        task = self.tracker._wishlist._task
        if task is not None:
            await task

    async def save(self, text):
        await self.tracker.save_steam_profile(text)
        await self.settle()

    async def press(self):
        await self.tracker.check_steam_wishlist()
        await self.settle()

    async def beat(self):
        await self.tracker.check_steam_wishlist_due()
        await self.settle()

    async def read(self, *numbers, at=OLD):
        """The wishlist of ONE is `numbers` now, and it is checked."""
        self.steam.answers[ONE] = wishes(*numbers, at=at)
        await (self.save(ONE) if self.state() is None else self.press())

    def state(self):
        with self.factory() as session:
            return session.scalar(select(WishlistRecord))

    def games(self):
        """Steam number → in the wishlist."""
        with self.factory() as session:
            return {row.appid: row.present for row in session.scalars(select(WishlistGameRecord))}

    def bought(self):
        """The Steam numbers of the stored library."""
        with self.factory() as session:
            return set(session.scalars(select(LibraryGameRecord.appid)))

    def outcomes(self):
        """Steam number → what became of it, as text (None: nothing yet)."""
        with self.factory() as session:
            return {row.appid: row.outcome and row.outcome.value for row in session.scalars(select(WishlistGameRecord))}

    def game(self, appid):
        with self.factory() as session:
            return session.get(WishlistGameRecord, appid)

    def change(self, appid, **values):
        with self.factory() as session:
            row = session.get(WishlistGameRecord, appid)
            for name, value in values.items():
                setattr(row, name, value)
            session.commit()

    def titles(self):
        """Name → number of the titles of the list, in the order they were added."""
        with self.factory() as session:
            return {title.name: title.id for title in session.scalars(select(Title).order_by(Title.id))}

    def texts(self):
        """The texts of the events, in the order they were queued."""
        with self.factory() as session:
            return [event.payload["text"] for event in session.scalars(select(Event).order_by(Event.id))]
