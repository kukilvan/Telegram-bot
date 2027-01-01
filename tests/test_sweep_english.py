"""The sweep in English (spec 8.1 of stage 8.1): every address of the web, every handler of the bot and every sample of
«Тестовое событие», on titles with English names, holds no Russian letter.

The app is used in Russian first and switched to English through Settings, so a text read once and kept, or written into
the database in Russian, shows. The two sweeps count what they visited against what there is: an address or a handler
added later fails here until it is walked too. The film and the anime are added with Russian names and get their English
ones from the pass of the translation (stage 8.2), so a name read past their texts shows too. The film of the anime's
franchise is in the list, Hades II has an expansion and an event of «Недавно» was found in Russian (ticket 8.2.03)."""

import asyncio
import io
import re
from dataclasses import replace
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

import httpx
import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Chat, Message, PhotoSize, Update, User
from fastapi.testclient import TestClient
from PIL import Image

from app import language
from app.bot import inbox_handlers
from app.bot.access import AccessMiddleware
from app.bot.app_links import AppLinks
from app.bot.tracker_handlers import TelegramSender, register_tracker_handlers
from app.language import Language
from app.providers.zog import ZogProvider
from app.runtime import Health
from app.tracker.asked_texts import Texts, TextsAnswer
from app.tracker.follow_ups import FollowUp, FollowUps, FollowUpsSnapshot
from app.tracker.core import InboxPicture, Tracker
from app.tracker.db import create_session_factory
from app.tracker.games import EARLY, FULL, Release
from app.tracker.models import Event, InboxReason, InboxRecord, InboxState, SourceSnapshot, TitleKind
from app.tracker.offer_cards import Offer
from app.tracker.platforms import WORLD
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import Episode, PartCut, Season
from app.tracker.sources.igdb_games import platform_line
from app.tracker.sources.shikimori_chain import AnimeSnapshot, FranchiseMovie, SeasonPart, SourceIds
from app.tracker.sources.tmdb_movies import MovieSnapshot, Suggestion
from app.web import create_web_app
from test_tracker_series import FakeSeriesSource, show, weekly
from web_helpers import all_routes
from wishlist_fakes import FakeGames, FakeLibrary, FakeWishlist, game

OWNER = 42
PASSWORD = "correct horse battery"
NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
RUSSIAN = re.compile("[А-Яа-яЁё]")
HTMX = {"HX-Request": "true"}
YANDEX = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 YaBrowser/24.1 Safari/604.1"
STEAM = "https://steamcommunity.com/id/primer"
# what is not a page a person reads: the JSON export is one language (spec 3), the field of the language names both
ONE_LANGUAGE = ("/settings/export.json",)


def without_kept_words(text: str) -> str:
    """The words that stay in an English text: the languages as they name themselves, the folder of Google Drive."""
    return text.replace("Language · Язык", "").replace(">Русский</option>", "</option>").replace("Трекер — копии", "")


def russian_lines(text: str) -> list[str]:
    return [line.strip() for line in without_kept_words(text).splitlines() if RUSSIAN.search(line)]


def run(coroutine):
    return asyncio.run(coroutine)


# --- the sources, with English names -----------------------------------------------------------------------------------


class Movies:
    source_key = "tmdb_movie"
    DATES = {"1": date(2026, 12, 22), "2": date(2027, 3, 5), "3": date(2027, 1, 1)}
    NAMES = {"1": "Arrival", "2": "Sicario", "3": "Frieren the Movie"}
    RUSSIAN = {"1": "Прибытие", "2": "Убийца", "3": "Фрирен. Фильм"}
    TEXTS_PER_PACK = TEXTS_PER_CALL = 10

    async def texts(self, asks):
        spoken = language.current()
        return TextsAnswer({a.title_id: Texts(spoken, self.NAMES[a.external_id], "A film.", ["Drama"]) for a in asks})

    async def suggest(self, query):
        return [Suggestion(TitleKind.MOVIE, key, name, f"{name} (original)", 2027) for key, name in self.NAMES.items()]

    async def snapshot(self, external_id):
        name, russian = self.NAMES[external_id], language.current() is Language.RU
        return MovieSnapshot(
            external_id=external_id, name=self.RUSSIAN[external_id] if russian else name, original_name=f"{name} (original)",
            year=self.DATES[external_id].year, genres=["драма" if russian else "Drama"],
            theatrical_date=self.DATES[external_id], overview=("Фильм. " if russian else "A film. ") * 40,
            language=language.current(),
        )


class Series(FakeSeriesSource):
    async def suggest(self, query):  # the kind as the real source gives it
        return [replace(found, kind=TitleKind.SERIES) for found in await super().suggest(query)]


class Anime:
    source_key = "shikimori"
    TEXTS_PER_PACK = TEXTS_PER_CALL = 50

    async def texts(self, asks):
        names = {"100": "Frieren", "101": "Frieren the Movie"}
        return TextsAnswer({
            a.title_id: Texts(language.current(), "Frieren", None, ["Adventure"], entries=names) for a in asks
        })

    def __init__(self):
        episodes = tuple(Episode(n, datetime(2026, 10, n * 3)) for n in (1, 2, 3))
        self.anime = AnimeSnapshot(
            external_id="100", name="Frieren", original_name="Sousou no Frieren", year=2026, genres=["Adventure"],
            overview="An anime.", seasons=[Season(1, "Frieren", 3, episodes, (PartCut(1, 3, "100"),), "100")],
            parts=[SeasonPart(1, 1, 1, 3, SourceIds("100", "100"), "released")],
            movies=[FranchiseMovie("Frieren the Movie", date(2027, 1, 1), False, SourceIds("101", "101"),
                                   ReleaseDate.parse("2027-01"))],
        )

    async def suggest(self, query):
        return [Suggestion(TitleKind.ANIME, "100", "Frieren", "Sousou no Frieren", 2026)]

    async def snapshot(self, external_id):
        if language.current() is Language.EN:
            return replace(self.anime, language=Language.EN)
        return replace(
            self.anime, name="Фрирен", genres=["Приключения"],
            seasons=[replace(season, name="Фрирен") for season in self.anime.seasons],
            movies=[replace(film, name="Фрирен. Фильм") for film in self.anime.movies],
        )


class Games(FakeGames):
    """The wishlist's source of games, with a search and two games: Hades II is out in early access, Silksong is ahead."""

    def __init__(self):
        super().__init__()
        hades = game(
            "1", "Hades II", "730", platforms=(6, 167),
            releases=(
                Release(6, WORLD, EARLY, ReleaseDate.parse("2026-05-06")),
                Release(6, WORLD, FULL, ReleaseDate.parse("2026-09-25")),
                Release(167, WORLD, FULL, ReleaseDate.parse("2027-Q4")),
            ),
        )
        self.put("730", hades)
        self.put("10", game("2", "Silksong", "10", platforms=(6,),
                            releases=(Release(6, WORLD, FULL, ReleaseDate.parse("2027")),)))

    async def suggest(self, query):
        return [Suggestion(TitleKind.GAME, "1", "Hades II", "Hades II", 2026, details=platform_line([6, 167]))]


def sources():
    silo = replace(show("125988", "Silo", Season(1, "Сезон 1", 2, weekly("2023-05-05", 2)),
                        Season(2, "Сезон 2", 3, weekly("2027-01-05", 3))), genres=["Drama"])
    return {
        TitleKind.MOVIE: Movies(), TitleKind.SERIES: Series(silo), TitleKind.ANIME: Anime(),
        TitleKind.GAME: Games(),
    }


class Expansions:
    """The source of the follow-up check: its snapshot is written into the table by the sweep."""

    source_key = "igdb_follow_ups"


def expansion_snapshot():
    expansion = FollowUp(
        "7", "Аид II — Гнев", platforms=(6,), releases=(Release(6, WORLD, FULL, ReleaseDate.parse("2027")),),
        original="Hades II: Wrath",
    )
    return FollowUps(FollowUpsSnapshot(expansions=(expansion,)), frozenset({"7"})).state()


def recent_event(title_id):
    return Event(
        title_id=title_id, type="movie_digital_released", dedup_key="sweep", detected_at=datetime(2026, 12, 25, 9, 0),
        payload={"text": "🎬 Прибытие — вышел в цифре", "en": {"text": "🎬 Прибытие — out digitally"}},
    )


def found_before(tracker, movie_id, game_id):
    """What was found while the app spoke Russian: an expansion of the game and an event of the film."""
    with tracker.session_factory() as session:
        session.add(SourceSnapshot(
            title_id=game_id, source="igdb_follow_ups", state=expansion_snapshot(), observed_at=datetime(2026, 12, 25, 9, 0),
        ))
        session.add(recent_event(movie_id))
        session.commit()


class Sender:
    async def send(self, message, actions=()):
        pass


def make_tracker(url, sender=None):
    zog = ZogProvider(httpx.MockTransport(lambda request: httpx.Response(404)))
    wishlist = FakeWishlist()
    return Tracker(
        create_session_factory(url), clock=lambda: NOW, sender=sender or Sender(), sources=sources(), database_url=url,
        zog_source=zog, wishlist_source=wishlist, library_source=FakeLibrary(), follow_up_source=Expansions(),
    )


async def translated(tracker):
    """The pass of the translation, whole."""
    await tracker.translate_due()
    await tracker._translation._task


# --- the web ----------------------------------------------------------------------------------------------------------


class Recorder(TestClient):
    """A browser that notes every address it asked."""

    seen: set

    def request(self, method, url, *args, **kwargs):
        self.seen.add((method.upper(), urlsplit(str(url)).path))
        return super().request(method, url, *args, **kwargs)


@pytest.fixture
def web(tmp_path):
    tracker = make_tracker(f"sqlite:///{(tmp_path / 'tracker.db').as_posix()}")
    health = Health()
    health.bot_running = health.scheduler_running = True
    health.scheduler_mark = health.clock()
    app = create_web_app(
        health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret",
        login_file=tmp_path / "web_login.json", tracker=tracker, now=lambda: NOW, telegram_down=lambda: True,
    )
    client = Recorder(app, follow_redirects=False, headers={"User-Agent": YANDEX})
    client.seen = set()
    return client, tracker, app


def item(tracker, **fields):
    """An entry of «Входящие» written straight into the table, its variants as an older search left them."""
    values = dict(
        state=InboxState.INBOX, reason=InboxReason.NOT_CHOSEN, kind=TitleKind.GAME, text="Hades II is coming", bold=[],
        links=[], post_url="https://t.me/channel/5", forwarded=True, query="Hades II", offers=[],
        received_at=datetime(2026, 12, 25, 9, 0), last_message_at=datetime(2026, 12, 25, 9, 0),
        moved_at=datetime(2026, 12, 25, 9, 0),
    )
    values.update(fields)
    with tracker.session_factory() as session:
        record = InboxRecord(**values)
        session.add(record)
        session.commit()
        return record.id


def variant(external_id="1", name="Hades II"):
    return Offer(TitleKind.GAME, external_id, name, name, ReleaseDate.parse("2027-Q4"), "ПК, PS5", None).stored()


def test_every_address_of_the_web_is_english(web):
    client, tracker, app = web
    found = []

    def see(response, *, say=None):
        assert response.status_code < 500 or response.request.url.path == "/error-check", response.text[:500]
        if response.request.url.path not in ONE_LANGUAGE:
            found.extend(f"{response.request.url.path}: {line}" for line in russian_lines(response.text))
        if say is not None:
            assert say in response.text, f"{response.request.url}: no «{say}» in {response.text[:300]}"
        return response

    # in Russian first: the sign-in with its device, the titles, the entries of «Входящие», the pages once
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    titles = {}
    for kind, external_id in (("movie", "1"), ("series", "125988"), ("anime", "100"), ("game", "1")):
        assert client.post("/titles", data={"kind": kind, "external_id": external_id}, headers=HTMX).status_code == 200
    for row in run(tracker.list_titles()):
        titles[row.kind] = row.id
    assert client.post("/titles", data={"kind": "movie", "external_id": "3"}, headers=HTMX).status_code == 200
    film = next(row.id for row in run(tracker.list_titles()) if row.id not in titles.values())
    found_before(tracker, titles[TitleKind.MOVIE], titles[TitleKind.GAME])
    entry = item(tracker, offers=[variant(), variant("2", "Silksong")])
    bare = item(tracker, kind=None, reason=InboxReason.NOT_FOUND, text="Watch Dune tonight", offers=[])
    photo = item(tracker, media="photo", reason=InboxReason.NO_TEXT, text="", kind=None)
    run(tracker.keep_inbox_picture(photo, _picture(), _jpeg()))
    for address in ("/", "/list", "/archive", "/search", "/inbox", "/settings", *(f"/titles/{n}" for n in titles.values())):
        assert client.get(address).status_code == 200
    assert "Яндекс Браузер" in client.get("/settings").text

    # the switch: the whole page comes in English with its notice, the section open
    switched = client.post("/settings/save/language", data={"language": "en"}, headers=HTMX)
    assert switched.headers["HX-Redirect"] == "/settings?open=app"
    see(client.get("/settings/translation", headers=HTMX), say="Names and descriptions: 0 of 3 done")
    run(translated(tracker))
    see(client.get("/settings/translation", headers=HTMX), say="are in English")
    see(client.get(switched.headers["HX-Redirect"]), say="Saved")

    movie, series, anime, game_id = (titles[k] for k in (TitleKind.MOVIE, TitleKind.SERIES, TitleKind.ANIME, TitleKind.GAME))
    for address in ("/", "/list", "/list?select=1", "/archive", "/search", "/inbox", f"/inbox?open={entry}", "/settings"):
        see(client.get(address))
    for title_id in titles.values():
        see(client.get(f"/titles/{title_id}"))
        see(client.get(f"/titles/{title_id}", headers=HTMX))
    see(client.get(f"/titles/{movie}"), say="Delete")
    see(client.get(f"/titles/{anime}"), say=f"/titles/{film}")  # the film of the franchise is known in the list
    see(client.get(f"/titles/{game_id}"), say="Hades II: Wrath")
    see(client.get("/"), say="Out digitally")
    see(client.get("/settings"), say="Yandex Browser")

    # the card's presses
    card = run(tracker.title_card(series))
    season = card.season_rows[0].id
    for path, data in (
        (f"/titles/{series}/seasons/{season}", {"watched": "1"}), (f"/titles/{series}/seasons/{season}/score", {"score": "27"}),
        (f"/titles/{series}/score", {"score": "99"}), (f"/titles/{series}/released-watched", {}),
        (f"/titles/{game_id}/started", {}), (f"/titles/{game_id}/platforms/ps5", {"playing": "1"}),
        (f"/titles/{game_id}/platforms/nope", {"playing": "1"}), (f"/titles/{game_id}/zog", {"url": "not a link"}),
        (f"/titles/{game_id}/zog", {"url": "https://www.zoneofgames.ru/games/hades_ii/"}), (f"/titles/{game_id}/zog/reject", {}),
        (f"/titles/{movie}/watched", {}), (f"/titles/{movie}/restore", {}), (f"/titles/{movie}/dropped", {}),
        (f"/titles/{movie}/follow", {"kind": "movie", "external_id": "2"}), (f"/titles/{anime}/follow", {"kind": "nope", "external_id": "x"}),
    ):
        see(client.post(path, data=data, headers=HTMX))
        see(client.post(path, data=data))
    see(client.get(f"/titles/{game_id}/trailer", headers=HTMX))
    see(client.get(f"/titles/{game_id}/playstation", headers=HTMX))

    # the Лента, the Список, the Архив
    see(client.post("/feed/blocks/recent", data={"open": "1"}, headers=HTMX))
    see(client.post(f"/feed/titles/{movie}/watched", headers=HTMX))
    see(client.post("/feed/titles/999/watched", headers=HTMX), say="no longer in the list")
    see(client.post("/feed/follow", data={"kind": "movie", "external_id": "2"}, headers=HTMX))
    see(client.get("/list/results?kind=movie&status=all", headers=HTMX))
    see(client.get(f"/list/selection?id={movie}", headers=HTMX))
    see(client.get(f"/list/confirm?id={movie}&id={series}", headers=HTMX), say="Delete 2 titles")
    see(client.get(f"/list/confirm?id={movie}"))
    for group in ("date", "score", "genre", "kind", "status", "year", "name"):
        see(client.get(f"/archive?group={group}"))
    see(client.get("/archive/results?q=zzz", headers=HTMX))
    see(client.post(f"/archive/score/{movie}", data={"score": "27"}, headers=HTMX))
    see(client.post("/archive/fold", data={"open": []}, headers=HTMX))

    # the Поиск and the look
    for kind, external_id in (("movie", "2"), ("series", "125988"), ("anime", "100"), ("game", "1")):
        see(client.get(f"/search?kind={kind}&q=ha"))
        see(client.get(f"/search/suggestions?kind={kind}&q=ha", headers=HTMX))
        see(client.get(f"/search/preview?kind={kind}&id={external_id}"))
    see(client.post("/titles", data={"kind": "movie", "external_id": "2", "q": "si"}, headers=HTMX), say="Added to the list")
    added = next(row.id for row in run(tracker.list_titles()) if row.name == "Sicario")
    see(client.post("/search/remove", data={"title_id": str(added), "kind": "movie", "external_id": "2"}, headers=HTMX),
        say="Removed from the list")

    # «Входящие»
    see(client.post(f"/inbox/{entry}/fold", data={"open": "1"}, headers=HTMX))
    see(client.post(f"/inbox/{entry}/add/1", headers=HTMX))
    see(client.post(f"/inbox/{entry}/take-back/1", headers=HTMX))
    see(client.get(f"/inbox/{photo}/picture"))
    see(client.post(f"/inbox/{bare}/remove", headers=HTMX), say="Undo")
    see(client.post(f"/inbox/{bare}/restore", headers=HTMX))
    see(client.post("/inbox/999/remove", headers=HTMX))

    # the Settings: every group with a right and a wrong value, the copies, the wishlist
    for group, right, wrong in (
        ("days", {"workday": ["1"]}, {"workday": ["9"]}),
        ("hours", {"summary_at": "16:00", "quiet_from": "22:00", "quiet_until": "06:00"}, {"summary_at": "25:00"}),
        ("hours", {"summary_at": "16:00", "quiet_from": "22:00", "quiet_until": "06:00"},
         {"summary_at": "23:00", "quiet_from": "22:00", "quiet_until": "06:00"}),
        ("zone", {"timezone": "Asia/Tokyo"}, {"timezone": "Mars/Base"}),
        ("platforms", {"platform": ["pc", "ps5"]}, {}),
        ("country", {"store_country": "us"}, {"store_country": "zz"}),
        ("parts", {"part_gap_weeks": "8"}, {"part_gap_weeks": "99"}),
        ("language", {"language": "en"}, {"language": "de"}),
    ):
        for data in (right, wrong):
            see(client.post(f"/settings/save/{group}", data=data, headers=HTMX))
            see(client.post(f"/settings/save/{group}", data=data))
            see(client.get("/settings"))
    see(client.post("/settings/backup", headers=HTMX))
    see(client.post("/settings/backup"))
    see(client.get("/settings/export.csv"))
    see(client.get("/settings/export.json"))
    see(client.get("/settings/google-drive/connect"))
    see(client.get("/settings/google-drive/callback?code=x&state=y"))
    see(client.post("/settings/google-drive/disconnect", headers=HTMX))
    see(client.get("/settings"))
    see(client.post("/settings/steam-profile", data={"steam_profile": "not a link"}, headers=HTMX), say="paste a link")
    see(client.post("/settings/steam-profile", data={"steam_profile": STEAM}, headers=HTMX))
    for path in ("/settings/steam-wishlist", "/settings?open=games"):
        see(client.get(path, headers=HTMX))
    see(client.post("/settings/steam-wishlist/check", headers=HTMX))
    see(client.get("/settings?open=games"))

    # deleting, the frame, the errors, the login
    see(client.post(f"/titles/{series}/delete", headers=HTMX))
    see(client.post("/list/delete", data={"id": [str(anime)]}))
    see(client.get("/list"), say="Deleted")
    see(client.get(f"/titles/{series}"))
    see(client.get("/telegram-note"), say="not connected")
    see(client.get("/notice-seen"))
    see(client.get("/poster/92/100/x.jpg"))
    see(client.get("/health"))
    see(client.get("/no-such-page"))
    see(client.get("/error-check"), say="That did not work")
    see(client.get("/error-check", headers=HTMX))
    see(client.post("/logout"))
    see(client.get("/login"))
    see(client.post("/login", data={"password": "no"}), say="Wrong password")
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    see(client.post("/settings/sign-out-everywhere"))
    see(client.get("/login?out=everywhere"))

    assert found == [], "\n".join(found[:20])
    routes = [(method, route) for route in all_routes(app) for method in route.methods - {"HEAD"}]
    unvisited = [
        f"{method} {route.path}" for method, route in routes
        if not any(asked == method and route.path_regex.match(path) for asked, path in client.seen)
    ]
    assert unvisited == [], "the sweep does not visit these addresses"


def _picture():
    return InboxPicture(width=8, height=8, video=False)


def _jpeg():
    content = io.BytesIO()
    Image.new("RGB", (8, 8)).save(content, "JPEG")
    return content.getvalue()


# --- the bot ----------------------------------------------------------------------------------------------------------


class Telegram:
    """What the bot showed: every text, caption, popup and label of a button."""

    def __init__(self, monkeypatch):
        self.said: list[str] = []
        telegram = self

        def labels(markup):
            rows = getattr(markup, "inline_keyboard", None) or getattr(markup, "keyboard", None) or []
            return [button.text for row in rows for button in row]

        def note(text, markup):
            telegram.said.extend([text] if text else [])
            telegram.said.extend(labels(markup))

        async def answer(message, text=None, **kwargs):
            note(text, kwargs.get("reply_markup"))

        async def media(message, *args, **kwargs):
            note(kwargs.get("caption"), kwargs.get("reply_markup"))
            telegram.said.extend(m.caption for m in kwargs.get("media") or [] if m.caption)

        async def popup(callback, text=None, **kwargs):
            note(text, None)

        async def edit(message, reply_markup=None, **kwargs):
            note(None, reply_markup)

        async def nothing(*args, **kwargs):
            return None

        monkeypatch.setattr(Message, "answer", answer)
        monkeypatch.setattr(Message, "answer_photo", media)
        monkeypatch.setattr(Message, "answer_media_group", media)
        monkeypatch.setattr(CallbackQuery, "answer", popup)
        monkeypatch.setattr(Message, "edit_reply_markup", edit)
        monkeypatch.setattr(Bot, "send_chat_action", nothing)

    async def send_message(self, chat_id, text, reply_markup=None, **kwargs):
        self.said.append(text)
        self.said.extend(b.text for row in getattr(reply_markup, "inline_keyboard", []) for b in row)


class Conversation:
    """One chat with the bot; `handled` gathers the handlers that answered."""

    def __init__(self, tracker, handled, links=None):
        self.dp = Dispatcher()
        self.dp.update.outer_middleware(AccessMiddleware([OWNER]))
        router = register_tracker_handlers(self.dp, tracker, [OWNER], links)
        self.all = {h.callback.__name__ for o in (router.message, router.callback_query) for h in o.handlers}

        async def remember(handler, event, data):
            handled.add(data["handler"].callback.__name__)
            return await handler(event, data)

        router.message.middleware(remember)
        router.callback_query.middleware(remember)
        self.bot = Bot(token="123456:TEST")
        self.number = 0

    def message(self, text=None, **fields):
        self.number += 1
        return Message(
            message_id=self.number, date=NOW, chat=Chat(id=OWNER, type="private"),
            from_user=User(id=OWNER, is_bot=False, first_name="x"), text=text, **fields,
        )

    async def feed(self, **update):
        self.number += 1
        await self.dp.feed_update(self.bot, Update(update_id=self.number, **update))

    async def say(self, text=None, **fields):
        await self.feed(message=self.message(text, **fields))
        await asyncio.sleep(inbox_handlers.PAUSE_SECONDS * 3)

    async def press(self, data):
        user = User(id=OWNER, is_bot=False, first_name="x")
        await self.feed(callback_query=CallbackQuery(
            id="1", from_user=user, chat_instance="c", data=data, message=self.message("m"),
        ))


def test_every_handler_and_sample_of_the_bot_is_english(tmp_path, monkeypatch):
    monkeypatch.setattr(inbox_handlers, "PAUSE_SECONDS", 0.05)
    telegram = Telegram(monkeypatch)
    url = f"sqlite:///{(tmp_path / 'tracker.db').as_posix()}"
    tracker = make_tracker(url, TelegramSender(telegram, OWNER))
    handled, every = set(), set()

    async def walk():
        ids = {}
        for kind, external_id in (("movie", "1"), ("series", "125988"), ("anime", "100"), ("game", "1")):
            ids[kind] = (await tracker.add_title(TitleKind(kind), external_id)).title_id
        language.choose(Language.EN)
        await translated(tracker)
        movie, series, game_id = ids["movie"], ids["series"], ids["game"]
        for links in (None, AppLinks("http://192.168.1.124:8080")):
            chat = Conversation(tracker, handled, links)
            every.update(chat.all)
            for text in ("/start", "/summary", "📋 Summary now", "📋 Сводка сейчас", "➕ Add", "📚 My titles", "🧪 Test event"):
                await chat.say(text)
            for data in (
                "tadd:movie", "tsea:1:2", f"tcard:{movie}", f"tcard:{series}", f"tcard:{game_id}", "tcard:999",
                f"tact:seasons:{series}", "tact:seasons:999", f"tact:card:{movie}", f"tact:watched:{movie}",
                f"tact:watched:{movie}", "tact:watched:999", f"tact:take_out:{game_id}", "tact:take_out:999",
                f"tact:delete:{movie}", "tact:delete:999", f"tdel:n:{movie}", "tdel:z:1", "tact:follow:movie:2",
                "tact:follow:movie:999", "tact:follow:nope:1", "tact:follow:5", "tact:nothing:1", "tdm:open", "tdm:abc:go",
                "tev:gone", "tchk:open", "twin:gone", "tsid:x:1", "tsid:999:done",
            ):
                await chat.press(data)
            seasons = await tracker.watchable_seasons(series)
            await chat.press(f"tsid:{series}:{seasons[0].id}")
            await chat.press(f"tsid:{series}:999999")
            await chat.press(f"tsid:{series}:done")
            for sample in tracker.test_samples():
                await chat.press(f"tev:{sample.id}")
            for moment in ("friday", "work-morning", "work-evening", "night"):
                await chat.press(f"twin:{moment}")
            await chat.say("📋 Summary now")
        await _selection(tracker, Conversation(tracker, handled), telegram)
        await _inbox(tracker, Conversation(tracker, handled))
        await chat.press(f"tdel:y:{movie}")

    asyncio.run(walk())

    assert [text for text in telegram.said if RUSSIAN.search(text)] == []
    assert every - handled == set(), "the sweep does not reach these handlers"
    assert len(telegram.said) > 100


async def _selection(tracker, chat, telegram):
    """«Удалить несколько»: the buttons are taken from what the bot sent, the number of a selection is its own."""
    markups = []

    async def keep(message, text=None, **kwargs):
        markups.append(kwargs.get("reply_markup"))
        telegram.said.extend([text] if text else [])
        telegram.said.extend(b.text for row in getattr(kwargs.get("reply_markup"), "inline_keyboard", []) for b in row)

    Message.answer = keep  # monkeypatched already: the fixture puts the real one back
    await chat.press("tdm:open")
    buttons = [b.callback_data for row in markups[-1].inline_keyboard for b in row]
    toggle, go, no = buttons[0], buttons[-2], buttons[-1]
    await chat.press(go)  # nothing chosen
    await chat.press(toggle)
    await chat.press(go)
    confirm = [b.callback_data for row in markups[-1].inline_keyboard for b in row]
    await chat.press(confirm[1])
    await chat.press("tdm:open")
    buttons = [b.callback_data for row in markups[-1].inline_keyboard for b in row]
    await chat.press(buttons[0])
    await chat.press(buttons[-2])
    await chat.press([b.callback_data for row in markups[-1].inline_keyboard for b in row][0])
    await chat.press(no)


async def _inbox(tracker, chat):
    """«Входящие» in the chat: a name, the question, the variants, the ends, a message without text, the dead buttons."""
    await chat.say("Hades II")
    await chat.press("inb:1:k:game")
    await chat.press("inb:1:v:0")
    await chat.press("inb:1:v:9")
    await chat.press("inb:1:e")
    await chat.say("Silo")
    await chat.press("inb:2:k:series")
    await chat.press("inb:2:e")
    await chat.say("Something nobody knows")
    await chat.press("inb:3:k:movie")
    await chat.say("Forget me")
    await chat.press("inb:4:x")
    await chat.press("inb:4:x")
    await chat.say(photo=[PhotoSize(file_id="p", file_unique_id="p", width=1, height=1)])
    await chat.press("inb:999:k:game")
    await chat.press("inb:nonsense")
    await chat.say("First")
    await chat.say("Second")
    await asyncio.sleep(0.3)
