"""The trailers of anime and games (ticket 9.2e.07; spec 4.3, 4.4 of part 2 of 9.2e): which video of Shikimori and of
IGDB is taken, and how each source is asked.

The pure choices on made-up answers and on the saved real ones (`fixtures/shikimori/videos.json`,
`fixtures/igdb/videos.json`, asked on 2026-12-22); the clients on a mock transport, the sources on fakes."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest

from anime_fakes import FakeAniList, FakeShikimori
from app.providers.shikimori import ShikimoriClient, ShikimoriError
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.errors import SourceNotConfigured
from app.tracker.models import TitleKind
from app.tracker.sources.igdb_games import IgdbGameSource
from app.tracker.sources.igdb_videos import LINES, TEASERS, game_trailer
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.shikimori_videos import entry_trailer, season_trailer, youtube_id
from app.tracker.videos import TrailerAsk
from test_tracker_game_prices import FakeClock, FakeSender, T0
from test_web_card import ABYSS, add, run

FIXTURES = Path(__file__).parent / "fixtures"
TODAY = date(2026, 12, 23)
ONE, TWO, THREE = "aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"


def saved(name):
    return {str(item["id"]): item for item in json.loads((FIXTURES / name).read_text(encoding="utf-8"))}


# ---- Shikimori -------------------------------------------------------------------------------------------------------


def video(name, key, kind="pv", url=None):
    return {"id": "1", "kind": kind, "name": name, "url": url or f"https://youtu.be/{key}"}


def entry(*videos, status="released", number="1"):
    return {"id": number, "status": status, "videos": list(videos)}


@pytest.mark.parametrize("url, expected", [
    (f"https://youtu.be/{ONE}", ONE), (f"https://youtube.com/watch?v={ONE}&t=3", ONE),
    (f"https://www.youtube.com/watch?v={ONE}", ONE), ("https://vk.com/video-216649949_456239479", None),
    (f"https://evil.example/watch?v={ONE}", None), (f"https://youtube.com/playlist?list={ONE}", None),
    ("https://youtu.be/short", None), ("https://youtube.com/watch", None), ("http://[", None), ("", None), (None, None),
])
def test_only_an_address_of_youtube_gives_an_id(url, expected):
    assert youtube_id(url) == expected


def test_an_entry_that_is_out_takes_the_lowest_promo_with_a_plain_name():
    videos = (
        video("PV1 (AniMedia) Озвучка", THREE), video(None, THREE), video("PV", THREE), video("PV1 Эрис ver.", THREE),
        video("PV1", THREE, url="https://vk.com/video1"), video("PV1", THREE, kind="cm"), video("PV3", TWO),
        video("PV2", ONE),
    )

    assert entry_trailer(entry(*videos)) == ONE
    assert entry_trailer(entry(*videos, status="ongoing")) == ONE


@pytest.mark.parametrize("videos, expected", [
    ([video("PV1", ONE), video("PV2", TWO), video("Тизер 3", THREE)], TWO),
    ([video("Тизер", ONE), video("Тизер 2", TWO), video("Анонс", THREE)], TWO),
    ([video("Анонс", THREE), video("Тизер", ONE)], ONE),
    ([video("Тизер (TO Bamboo) Субтитры", ONE), video("Анонс", TWO)], TWO),
    ([video("Трейлер", ONE), video("PV", TWO)], None),
])
def test_an_entry_ahead_takes_the_newest_promo_else_a_teaser_else_the_announcement(videos, expected):
    assert entry_trailer(entry(*videos, status="anons")) == expected


def test_an_entry_that_is_out_takes_no_teaser_and_no_announcement():
    assert entry_trailer(entry(video("Тизер", ONE), video("Анонс", TWO))) is None


def test_a_season_takes_the_first_of_its_parts_that_has_a_trailer():
    entries = [entry(video("PV1", TWO), number="2"), entry(number="1"), entry(video("PV1", THREE), number="3")]

    assert season_trailer(entries, ("1", "2", "3")) == TWO
    assert season_trailer(entries, ("3", "2")) == THREE
    assert season_trailer(entries, ("1", "404")) is None


@pytest.mark.parametrize("entries", [
    [None, "x", {}], [{"id": "1"}], [{"id": "1", "videos": "x"}], [{"id": "1", "videos": [None, {"kind": "pv"}]}],
])
def test_a_malformed_answer_of_shikimori_is_no_video(entries):
    assert season_trailer(entries, ("1",)) is None


@pytest.mark.parametrize("ids, expected", [
    (("63824",), "p8uEJBTwXoc"),  # «Магическая битва», season 4: PV1 of an entry ahead
    (("57658", "63824"), "ruX3rIj3--w"),  # two entries as parts of one season: that of the first
    (("30276",), "6Bdb1V0Io_g"),  # «Ванпанчмен», season 1
    (("21",), None),  # «Ван-Пис»: only «PV» without a number and trailers of foreign channels
    (("63147",), "5-2WvLWOuTI"),  # ahead: «Тизер 2»
    (("65077",), "3j1hZPaBynA"),  # ahead: «Анонс» alone
])
def test_the_saved_answers_of_shikimori(ids, expected):
    assert season_trailer(list(saved("shikimori/videos.json").values()), ids) == expected


def shikimori_over(handler):
    client = ShikimoriClient()
    client.min_call_interval = 0
    client._client = httpx.AsyncClient(base_url="https://shikimori.test", transport=httpx.MockTransport(handler))
    return client


def test_the_videos_of_shikimori_are_asked_by_the_ids_of_the_entries():
    asked = []

    def handler(request):
        asked.append(json.loads(request.content))
        return httpx.Response(200, json={"data": {"animes": [entry(video("PV1", ONE))]}})

    assert run(shikimori_over(handler).fetch_videos(["1", "2"])) == [entry(video("PV1", ONE))]
    [body] = asked
    assert body["variables"] == {"ids": "1,2"} and "videos { id kind name url }" in body["query"]


def test_a_failed_videos_request_is_an_error_with_the_http_status():
    with pytest.raises(ShikimoriError) as caught:
        run(shikimori_over(lambda request: httpx.Response(503)).fetch_videos(["1"]))

    assert caught.value.status == 503


class VideoShikimori(FakeShikimori):
    """The saved franchise, with a promo for every entry asked."""

    def __init__(self, *fixtures):
        super().__init__(*fixtures)
        self.asked = []

    async def fetch_videos(self, ids):
        self.asked.append(list(ids))
        return [entry(video("PV1", ONE), number=one) for one in ids]


def test_the_anime_source_asks_the_entries_of_all_seasons_together_in_fifties():
    shikimori = VideoShikimori()
    source = ShikimoriAnimeSource(shikimori, FakeAniList())
    asks = [TrailerAsk(TitleKind.ANIME, (str(n), str(n + 100)), 1) for n in range(30)]

    found = run(source.trailers(asks))

    assert found == {ask: ONE for ask in asks}
    assert [len(ids) for ids in shikimori.asked] == [50, 10] and source.TRAILERS_PER_REQUEST == 50


def test_the_card_of_an_anime_gets_its_video_from_shikimori():
    shikimori = VideoShikimori()
    tracker = Tracker(
        create_session_factory("sqlite://"), clock=FakeClock(T0), sender=FakeSender(),
        sources={"anime": ShikimoriAnimeSource(shikimori, FakeAniList())},
    )
    title = add(tracker, "anime", ABYSS)

    assert run(tracker.trailer_link(title)) == f"https://www.youtube.com/watch?v={ONE}"
    assert run(tracker.title_card(title)).videos.known and len(shikimori.asked) == 1


# ---- IGDB ------------------------------------------------------------------------------------------------------------


def stamp(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


OUT, AHEAD = "2025-01-01", "2027-01-01"


def game(*videos, day=OUT, name="Hades II", number=1):
    """A record of IGDB; `videos`: (number of the record, name, id of YouTube)."""
    record = {"id": number, "name": name, "videos": [{"id": n, "name": v, "video_id": k} for n, v, k in videos]}
    if day:
        record["first_release_date"] = stamp(day)
    return record


EVERY_NAME = [name for line in (*LINES, TEASERS) for name in line]


def test_the_lines_of_the_table_are_these():
    assert EVERY_NAME == [
        "launch trailer", "release date trailer", "story trailer", "cinematic trailer", "trailer",
        "announcement trailer", "reveal trailer", "gameplay trailer", "teaser trailer", "teaser",
    ]


@pytest.mark.parametrize("upper, lower", [(a, b) for i, a in enumerate((*LINES, TEASERS)) for b in (*LINES, TEASERS)[i + 1:]])
def test_an_earlier_line_of_the_table_wins(upper, lower):
    record = game((1, lower[0].title(), TWO), (2, upper[-1].title(), ONE), day=AHEAD)

    assert game_trailer(record, TODAY) == ONE


def test_of_one_line_a_game_out_takes_the_first_record_and_one_ahead_the_newest():
    videos = ((7, "Cinematic Trailer", TWO), (3, "Story Trailer", ONE), (9, "Story Trailer", THREE))

    assert game_trailer(game(*videos), TODAY) == ONE
    assert game_trailer(game(*videos, day=AHEAD), TODAY) == THREE
    assert game_trailer(game(*videos, day=None), TODAY) == THREE  # no date: ahead
    assert game_trailer(game(*videos, day=TODAY.isoformat()), TODAY) == ONE  # out today


def test_a_teaser_counts_only_for_a_game_ahead():
    videos = ((1, "Teaser", ONE),)

    assert game_trailer(game(*videos), TODAY) is None
    assert game_trailer(game(*videos, day=AHEAD), TODAY) == ONE


@pytest.mark.parametrize("name", [
    "Trailer", "Official Trailer", "Hades II Trailer", "Hades II - Official Trailer", "Official Hades II: Trailer",
    "HADES II | TRAILER",
])
def test_the_name_of_the_game_and_official_do_not_count(name):
    assert game_trailer(game((1, name, ONE)), TODAY) == ONE


@pytest.mark.parametrize("name", ["Hades III Trailer", "Accolades Trailer", "Dev Diary", "TV Spot", "Console Trailer"])
def test_any_other_video_is_no_trailer(name):
    assert game_trailer(game((1, name, ONE)), TODAY) is None
    assert game_trailer(game((1, name, ONE), name="Hades"), TODAY) is None


@pytest.mark.parametrize("record", [
    {}, {"name": "X"}, {"name": "X", "videos": "x"}, {"name": "X", "videos": [None, {}]},
    game((1, "Trailer", "short")), game(("1", "Trailer", ONE)), game((1, None, ONE)),
])
def test_a_malformed_record_of_igdb_is_no_video(record):
    assert game_trailer(record, TODAY) is None


@pytest.mark.parametrize("number, expected", [
    ("52189", "rz1B4B2yBZY"),  # Grand Theft Auto VI, out: «Launch Trailer»
    ("228525", "U8lJRcUeEMs"),  # Hades II: «Release Date Trailer»
    ("404063", "wtjGNj3tBtg"),  # God of War Laufey, ahead: the newest «Trailer»
    ("127531", None), ("181624", None),  # «Dispatch» without a date: no videos
    ("1942", "1-l29HlKkXU"),  # The Witcher 3: «Launch Trailer»
])
def test_the_saved_answers_of_igdb(number, expected):
    assert game_trailer(saved("igdb/videos.json")[number], TODAY) == expected


class VideoIgdb:
    def __init__(self, records=(), enabled=True):
        self.records, self.enabled, self.asked = list(records), enabled, []

    async def games(self, body, *, at_once=False):
        self.asked.append((body, at_once))
        return self.records


def igdb_source(provider):
    return IgdbGameSource(provider, clock=lambda: datetime(2026, 12, 23, 12, tzinfo=timezone.utc))


def test_the_videos_of_all_games_are_one_request_at_once():
    provider = VideoIgdb([game((1, "Trailer", ONE), number=5), game(number=6), None])
    asks = [TrailerAsk(TitleKind.GAME, (str(n),)) for n in (5, 6, 7)]

    found = run(igdb_source(provider).trailers(asks))

    assert found == dict(zip(asks, (ONE, None, None)))
    assert provider.asked == [
        ("fields first_release_date,name,videos.name,videos.video_id; where id = (5,6,7); limit 3;", True),
    ]
    assert IgdbGameSource.TRAILERS_PER_REQUEST == 50


def test_without_the_keys_of_igdb_nothing_is_asked():
    provider = VideoIgdb(enabled=False)

    with pytest.raises(SourceNotConfigured):
        run(igdb_source(provider).trailers([TrailerAsk(TitleKind.GAME, ("5",))]))

    assert provider.asked == []
