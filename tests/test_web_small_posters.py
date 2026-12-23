"""The small posters of Shikimori (spec 9.2e · 3, section 3; ADR 0025; KI-110): the address a page gives a picture, the
route `/poster/…` with its headers, the loading of an original over a fake transport, the turns, the memory of the
results and of the failures, the shrinking."""

import asyncio
import io
import re
import struct
import zlib
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.providers import shikimori_pictures
from app.providers.shikimori_pictures import PictureError, ShikimoriPictures
from app.tracker.core import CARD_SIZE, FULL_SIZE, LIST_SIZE, poster_url
from app.web import small_posters
from app.web.posters import picture_address
from app.web.small_posters import SmallPosters, shrink
from test_web_layout import make_app, signed_in

SITE = "https://shikimori.io"
STORED = "https://shikimori.one/uploads/poster/animes/21/a_B-9.jpeg"
ORIGINAL = f"{SITE}/uploads/poster/animes/21/a_B-9.jpeg"
SMALL = "/poster/w108/21/a_B-9.jpeg"
IGDB = "https://images.igdb.com/igdb/image/upload"


def picture(width=700, height=990, kind="JPEG", mode="RGB", color="red"):
    out = io.BytesIO()
    Image.new(mode, (width, height), color).save(out, kind)
    return out.getvalue()


def opened(content):
    return Image.open(io.BytesIO(content))


class FakePictures:
    """A source that counts what it is asked; `fails` — the error it answers with instead."""

    def __init__(self, content=None, fails=None):
        self.content = content or picture()
        self.fails = fails
        self.asked = []

    async def picture(self, entry, file):
        self.asked.append((entry, file))
        if self.fails:
            raise self.fails
        return self.content


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


# ---- the address --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("stored, size, expected", [
    (STORED, LIST_SIZE, SMALL),
    (STORED, CARD_SIZE, "/poster/w342/21/a_B-9.jpeg"),
    (f"  {ORIGINAL} ", LIST_SIZE, SMALL),
    (STORED, FULL_SIZE, ORIGINAL),  # the full-screen window: the original
    *((f"https://shikimori.one/uploads/poster/animes/21/a.{end}", LIST_SIZE, f"/poster/w108/21/a.{end}")
      for end in ("jpg", "png", "webp")),
])
def test_a_poster_of_shikimori_comes_small_from_the_app(stored, size, expected):
    assert picture_address(stored, size, SITE, small=True) == expected


@pytest.mark.parametrize("stored", [
    "https://desu.shikimori.one/uploads/poster/animes/21/a.jpeg",  # a subdomain
    "https://shikimori.one/system/animes/original/21.jpg",  # an old path
    "https://shikimori.one/uploads/poster/mangas/21/a.jpeg",
    f"{STORED}?1", f"{STORED}#x",
    "https://shikimori.one/uploads/poster/animes/21/a%2Fb.jpeg",
    "https://shikimori.one/uploads/poster/animes/21/../a.jpeg",
    "https://shikimori.one/uploads/poster/animes/21/x/a.jpeg",
    "https://shikimori.one/uploads/poster/animes/21/a.gif",
    "https://shikimori.one/uploads/poster/animes/21/a.b.jpeg",
    f"https://shikimori.one/uploads/poster/animes/21/{'a' * 101}.jpeg",
    "https://shikimori.one/uploads/poster/animes/1234567890123/a.jpeg",  # 13 digits
    "https://shikimori.one/uploads/poster/animes/٢١/a.jpeg",  # digits, but not ours
    "https://notshikimori.one/uploads/poster/animes/21/a.jpeg",
    "https://[::1/uploads/poster/animes/21/a.jpeg",  # spoiled
    "http://shikimori.one/uploads/poster/animes/21/a.jpeg",
    "/abc.jpg", f"{IGDB}/t_cover_big/co1.jpg", None, "",
])
@pytest.mark.parametrize("size", [LIST_SIZE, CARD_SIZE, FULL_SIZE])
def test_any_other_address_is_the_one_of_the_core(stored, size):
    assert picture_address(stored, size, SITE, small=True) == poster_url(stored, size, SITE)


@pytest.mark.parametrize("site, small", [(SITE, False), (None, True)])
def test_without_a_source_or_a_site_the_poster_comes_from_where_it_did(site, small):
    assert picture_address(STORED, LIST_SIZE, site, small=small) == poster_url(STORED, LIST_SIZE, site)


@pytest.mark.parametrize("base_url, source, expected", [
    (SITE, True, SMALL), (SITE, False, ORIGINAL), ("http://shikimori.io", True, STORED),
])
def test_the_pages_ask_for_the_small_one_only_when_the_app_can_load_it(tmp_path, base_url, source, expected):
    app = make_app(tmp_path, shikimori_base_url=base_url, pictures=FakePictures() if source else None)

    assert app.state.web.templates.env.globals["poster_url"](STORED, LIST_SIZE) == expected


def test_the_bot_keeps_the_original():
    assert poster_url(STORED, CARD_SIZE, SITE) == ORIGINAL
    for module in Path("app/bot").glob("*.py"):
        text = module.read_text(encoding="utf-8")
        assert "picture_address" not in text and "/poster/" not in text, module


# ---- the route ----------------------------------------------------------------------------------------------

def make_client(tmp_path, source):
    return signed_in(make_app(tmp_path, shikimori_base_url=SITE, pictures=source))


def test_a_small_poster_is_a_jpeg_the_browser_keeps_for_a_year(tmp_path):
    source = FakePictures()

    response = make_client(tmp_path, source).get(SMALL)

    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == "private, max-age=31536000, immutable"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert opened(response.content).size == (108, 153)
    assert source.asked == [("21", "a_B-9.jpeg")]


def test_neither_answer_renews_the_cookie_or_depends_on_it(tmp_path):
    """`Vary: Cookie` would undo the keeping: every page renews the cookie, and Safari compares it."""
    client = make_client(tmp_path, FakePictures())

    for address, status in ((SMALL, 200), ("/poster/w108/21/a.gif", 404)):
        response = client.get(address)
        assert response.status_code == status
        assert "set-cookie" not in response.headers and "vary" not in response.headers


def test_a_failure_is_a_bare_404_nobody_keeps(tmp_path):
    response = make_client(tmp_path, FakePictures(fails=PictureError("HTTP 404"))).get(SMALL)

    assert (response.status_code, response.content) == (404, b"")
    assert response.headers["cache-control"] == "no-store"


def test_without_a_sign_in_nothing_is_loaded(tmp_path):
    source = FakePictures()

    response = TestClient(make_app(tmp_path, shikimori_base_url=SITE, pictures=source), follow_redirects=False).get(SMALL)

    assert response.status_code == 303 and response.headers["location"].startswith("/login")
    assert response.headers["cache-control"] == "no-store" and source.asked == []


@pytest.mark.parametrize("address", [
    "/poster/w92/21/a.jpeg", "/poster/108/21/a.jpeg", "/poster/original/21/a.jpeg",
    "/poster/w108/x/a.jpeg", "/poster/w108/1234567890123/a.jpeg", "/poster/w108/%D9%A2/a.jpeg",
    "/poster/w108/21/a.gif", "/poster/w108/21/a", "/poster/w108/21/a.jpeg%0A", "/poster/w108/21/..%5Ca.jpeg",
    "/poster/w108/21/a%3Fb.jpeg", "/poster/w108/evil.example/a.jpeg",
])
def test_a_wrong_address_asks_nothing(tmp_path, address):
    source = FakePictures()

    response = make_client(tmp_path, source).get(address)

    assert (response.status_code, response.content, source.asked) == (404, b"", [])


def test_without_a_source_the_address_is_a_404(tmp_path):
    assert signed_in(make_app(tmp_path)).get(SMALL).status_code == 404


def test_no_other_answer_of_the_web_says_how_long_it_is_kept():
    """`protect_requests` leaves a `Cache-Control` of the answer's own alone, so a page must never set one. The files of
    `/static` are open to anyone and say it for themselves (9.2e.10)."""
    named = {path.name for path in Path("app/web").glob("*.py") if re.search("cache-control", path.read_text("utf-8"), re.I)}

    assert named == {"app.py", "hosts.py", "small_posters.py", "static_files.py"}  # the first two put `no-store`


# ---- loading: the client ------------------------------------------------------------------------------------

def ask(handler, site=SITE, **kwargs):
    async def go():
        client = ShikimoriPictures(site, "tracker/1", httpx.MockTransport(handler), **kwargs)
        try:
            return await client.picture("21", "a.jpeg")
        finally:
            await client.close()

    return asyncio.run(go())


def failure(handler, **kwargs):
    with pytest.raises(PictureError) as caught:
        ask(handler, **kwargs)
    return caught.value


def test_the_original_is_asked_at_the_site_of_the_setting():
    seen = []

    def handler(request):
        seen.append((request.method, str(request.url), request.headers["user-agent"]))
        return httpx.Response(200, content=b"picture")

    assert ask(handler, site="https://shikimori.example:8443") == b"picture"
    assert seen == [("GET", "https://shikimori.example:8443/uploads/poster/animes/21/a.jpeg", "tracker/1")]


@pytest.mark.parametrize("status", [204, 301, 302, 403, 404, 429, 500])
def test_any_answer_but_200_is_a_failure_and_a_redirect_is_not_followed(status):
    seen = []

    def handler(request):
        seen.append(request.url.host)
        return httpx.Response(status, headers={"location": "https://evil.example/x"})

    error = failure(handler)

    assert str(error) == f"HTTP {status}" and not error.silent and seen == ["shikimori.io"]


def test_a_file_over_the_limit_is_dropped_before_its_end(monkeypatch):
    monkeypatch.setattr(shikimori_pictures, "MAX_BYTES", 1000)
    sent = []

    async def pieces():
        for number in range(100):
            sent.append(number)
            yield b"x" * 400

    assert "over 1000 bytes" in str(failure(lambda request: httpx.Response(200, content=pieces())))
    assert len(sent) == 3
    assert len(ask(lambda request: httpx.Response(200, content=b"x" * 1000))) == 1000  # the limit itself passes


def test_no_connection_and_no_answer_in_time_are_silent():
    def refused(request):
        raise httpx.ConnectError("no way", request=request)

    async def slow(request):
        await asyncio.sleep(30)

    assert failure(refused).silent
    assert failure(slow, timeout=0.05).silent


def test_an_answer_that_stops_halfway_ends_in_time_and_is_not_silent():
    async def pieces():
        yield b"x"
        await asyncio.sleep(30)

    assert not failure(lambda request: httpx.Response(200, content=pieces()), timeout=0.05).silent


def test_a_closed_client_is_a_failure():
    async def go():
        client = ShikimoriPictures(SITE, "t", httpx.MockTransport(lambda request: httpx.Response(200)))
        await client.close()
        await client.picture("21", "a.jpeg")

    with pytest.raises(PictureError):
        asyncio.run(go())


# ---- loading: the turns and the memory ----------------------------------------------------------------------

class Gate(FakePictures):
    """A source that answers only once `open` is set, and counts how many wait in it."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.open = asyncio.Event()
        self.inside = self.most = 0

    async def picture(self, entry, file):
        self.inside += 1
        self.most = max(self.most, self.inside)
        try:
            await self.open.wait()
            return await super().picture(entry, file)
        finally:
            self.inside -= 1


async def settle():
    for _ in range(10):
        await asyncio.sleep(0)


def test_two_who_ask_at_once_share_one_load():
    async def go():
        source = Gate()
        posters = SmallPosters(source)
        both = asyncio.gather(posters.get(108, "21", "a.jpeg"), posters.get(108, "21", "a.jpeg"))
        await settle()
        source.open.set()
        first, second = await both
        assert first == second and first is not None and len(source.asked) == 1

    asyncio.run(go())


def test_at_most_four_are_loaded_at_a_time():
    async def go():
        source = Gate()
        posters = SmallPosters(source)
        everyone = asyncio.gather(*(posters.get(108, str(n), "a.jpeg") for n in range(10)))
        await settle()
        assert source.inside == 4
        source.open.set()
        assert all(await everyone) and source.most == 4 and len(source.asked) == 10

    asyncio.run(go())


def test_who_leaves_the_page_does_not_stop_the_load():
    async def go():
        source = Gate()
        posters = SmallPosters(source)
        asker = asyncio.create_task(posters.get(108, "21", "a.jpeg"))
        await settle()
        asker.cancel()
        await settle()
        assert asker.cancelled()
        source.open.set()
        assert await posters.get(108, "21", "a.jpeg") and len(source.asked) == 1

    asyncio.run(go())


def test_a_poster_is_loaded_once_for_each_width():
    async def go():
        source = FakePictures()
        posters = SmallPosters(source)
        for _ in range(3):
            assert opened(await posters.get(108, "21", "a.jpeg")).width == 108
            assert opened(await posters.get(342, "21", "a.jpeg")).width == 342
        assert len(source.asked) == 2

    asyncio.run(go())


def test_a_failure_is_kept_for_a_minute_with_one_line_in_the_log(caplog):
    async def go():
        source, clock = FakePictures(fails=PictureError("HTTP 404")), Clock()
        posters = SmallPosters(source, clock)
        assert await posters.get(108, "21", "a.jpeg") is None
        clock.now += 59
        assert await posters.get(108, "21", "a.jpeg") is None
        assert await posters.get(342, "21", "a.jpeg") is None  # the same original
        assert len(source.asked) == 1
        assert [record.getMessage() for record in caplog.records] == ["web poster: Shikimori did not give 21: HTTP 404"]

        source.fails = None
        assert await posters.get(108, "22", "a.jpeg")  # another poster is asked for all the same
        clock.now += 1
        assert await posters.get(108, "21", "a.jpeg")

    asyncio.run(go())


def test_after_no_answer_at_all_the_others_do_not_wait_too():
    async def go():
        source, clock = Gate(fails=PictureError("ConnectTimeout", silent=True)), Clock()
        posters = SmallPosters(source, clock)
        everyone = asyncio.gather(*(posters.get(108, str(n), "a.jpeg") for n in range(20)))
        await settle()
        source.open.set()
        assert await everyone == [None] * 20 and len(source.asked) == 4  # only those whose turn it was

        source.fails = None
        assert await posters.get(108, "99", "a.jpeg") is None
        clock.now += 60
        assert await posters.get(108, "99", "a.jpeg")

    asyncio.run(go())


def test_what_is_kept_is_given_while_the_site_is_silent():
    async def go():
        source = FakePictures()
        posters = SmallPosters(source, Clock())
        kept = await posters.get(108, "21", "a.jpeg")
        source.fails = PictureError("ConnectError", silent=True)
        assert await posters.get(108, "22", "a.jpeg") is None
        assert await posters.get(108, "21", "a.jpeg") == kept

    asyncio.run(go())


def test_the_last_400_are_kept_and_the_oldest_used_goes(monkeypatch):
    assert small_posters.KEPT == 400
    monkeypatch.setattr(small_posters, "KEPT", 3)

    async def go():
        source = FakePictures()
        posters = SmallPosters(source)
        for entry in ("1", "2", "3", "1", "4"):  # «1» is used again, so «2» is the oldest
            await posters.get(108, entry, "a.jpeg")
        source.asked.clear()
        for entry in ("1", "3", "4"):
            await posters.get(108, entry, "a.jpeg")
        assert source.asked == []
        await posters.get(108, "2", "a.jpeg")
        assert source.asked == [("2", "a.jpeg")]

    asyncio.run(go())


def test_a_file_that_is_no_picture_is_a_failure_too():
    async def go():
        source = FakePictures(b"<html>")
        posters = SmallPosters(source, Clock())
        assert await posters.get(108, "21", "a.jpeg") is None and await posters.get(108, "21", "a.jpeg") is None
        assert len(source.asked) == 1

    asyncio.run(go())


# ---- shrinking ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("size, expected", [
    ((700, 990), (108, 153)),
    ((2000, 500), (108, 27)),  # wide
    ((300, 3000), (108, 1080)),  # tall: only the width is bound
    ((60, 90), (60, 90)),  # small: never enlarged
    ((108, 400), (108, 400)),
])
@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_a_picture_is_fitted_into_the_width_with_its_proportions(size, expected, kind):
    result = opened(shrink(picture(*size, kind=kind), 108))

    assert (result.format, result.mode, result.size) == ("JPEG", "RGB", expected)


def test_what_is_transparent_becomes_white():
    result = opened(shrink(picture(200, 200, "PNG", "RGBA", (255, 0, 0, 0)), 108))

    assert all(level > 250 for level in result.getpixel((50, 50)))


def test_a_picture_of_a_palette_or_in_grey_is_shrunk_too():
    for kind, mode in (("PNG", "P"), ("PNG", "L"), ("JPEG", "L"), ("JPEG", "CMYK")):
        assert opened(shrink(picture(400, 600, kind, mode, 0), 108)).mode == "RGB", (kind, mode)


@pytest.mark.parametrize("content", [
    b"", b"<html>", picture(kind="GIF"), picture(kind="BMP"), picture()[:3000], picture(kind="PNG")[:60],
], ids=["empty", "page", "gif", "bmp", "half a jpeg", "half a png"])
def test_a_file_that_cannot_be_read_is_refused(content):
    with pytest.raises(PictureError):
        shrink(content, 108)


def test_a_picture_of_too_many_dots_is_refused_by_its_header_alone():
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    header = struct.pack(">IIBBBBB", 5000, 4001, 8, 2, 0, 0, 0)  # just over 20 million, and no dots in the file at all
    content = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", b"") + chunk(b"IEND", b"")

    with pytest.raises(PictureError, match="5000×4001 dots"):
        shrink(content, 108)
