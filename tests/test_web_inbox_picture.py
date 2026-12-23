"""The picture of a post in the tab «Входящие» (spec 9.2c · 6, 8.2 and 8.3): the address `inbox_picture` with its headers,
the 404 and the sign-in, the cookie it does not renew; the thumbnail and the picture under the text of a photo, of a video
with and without a public address, of an item without one."""

import asyncio
import re

import pytest

from app.tracker.core import InboxPicture
from app.tracker.models import TitleKind
from test_web_inbox import HTMX, make_client, make_tracker, put

JPEG = b"\xff\xd8\xff\xe0 picture"
POST = "https://t.me/games/5"


@pytest.fixture
def tracker():
    return make_tracker()


def pictured(tracker, *, video=False, **fields):
    item = put(tracker, **{"text": "Пост", "kind": TitleKind.GAME, **fields})
    asyncio.run(tracker.keep_inbox_picture(item, InboxPicture(800, 450, video), JPEG))
    return item


def thumb(html):
    return re.search(r'<span class="(inbox-thumb[^"]*)" aria-hidden="true">(.*?)</span>', html, re.S).groups()


def under_the_text(html):
    """The tag of the picture of the unfolded item with all it holds; None: there is none."""
    found = re.search(r'<(a|div) class="inbox-picture.*?</\1>', html, re.S)
    return found and found.group(0)


# ---- the address ----------------------------------------------------------------------------------------------

def test_the_picture_is_a_jpeg_that_no_one_keeps(tracker, tmp_path):
    item = pictured(tracker)

    response = make_client(tracker, tmp_path).get(f"/inbox/{item}/picture")

    assert (response.status_code, response.content) == (200, JPEG)
    assert response.headers["content-type"] == "image/jpeg" and response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_without_a_picture_or_an_item_it_is_a_bare_404(tracker, tmp_path):
    bare, removed = put(tracker, text="Пост"), pictured(tracker)
    asyncio.run(tracker.forget_inbox_item(removed))
    client = make_client(tracker, tmp_path)

    for number in (bare, removed, 999, 10**15):
        response = client.get(f"/inbox/{number}/picture")
        assert (response.status_code, response.content) == (404, b""), number


def test_without_a_sign_in_the_picture_is_refused(tracker, tmp_path):
    item = pictured(tracker)

    response = make_client(tracker, tmp_path, signed_in=False).get(f"/inbox/{item}/picture")

    assert response.status_code == 303 and response.headers["location"].startswith("/login")
    assert JPEG not in response.content


def test_a_picture_sends_no_cookie_so_a_late_one_undoes_no_press(tracker, tmp_path):
    item = pictured(tracker)
    client = make_client(tracker, tmp_path)

    assert "set-cookie" in client.get("/inbox").headers
    assert "set-cookie" not in client.get(f"/inbox/{item}/picture").headers
    assert "set-cookie" not in client.get("/inbox/999/picture").headers


# ---- the markup -----------------------------------------------------------------------------------------------

def test_a_photo_is_the_thumbnail_and_stands_whole_under_the_text_without_a_link(tracker, tmp_path):
    item = pictured(tracker, post_url=POST)

    html = make_client(tracker, tmp_path).get("/inbox").text

    address = f"/inbox/{item}/picture"
    assert thumb(html) == ("inbox-thumb", f'<img src="{address}" width="54" height="54" alt="" loading="lazy">')
    picture = under_the_text(html)
    assert picture.startswith('<div class="inbox-picture">') and "href" not in picture and "видео" not in picture
    assert f'<img src="{address}" width="800" height="450" alt="Картинка поста" loading="lazy">' in picture
    assert html.index("inbox-text") < html.index('class="inbox-picture"') < html.index("inbox-actions")


def test_a_frame_of_a_video_opens_the_post_in_a_new_tab(tracker, tmp_path):
    pictured(tracker, video=True, post_url=POST)

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert thumb(html)[0] == "inbox-thumb video"
    picture = under_the_text(html)
    assert picture.startswith(f'<a class="inbox-picture video" href="{POST}" target="_blank" rel="noopener" data-outside="app">')
    assert 'alt="Кадр видео"' in picture and "inbox-video-word" not in picture


def test_a_frame_without_a_public_post_is_no_link_and_says_the_word(tracker, tmp_path):
    pictured(tracker, video=True)

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert thumb(html)[0] == "inbox-thumb video"  # the small sign of a video stays
    picture = under_the_text(html)
    assert picture.startswith('<div class="inbox-picture">') and "href" not in picture
    assert '<span class="inbox-video-word">видео</span>' in picture


def test_an_item_without_a_picture_has_the_icon_and_nothing_under_the_text(tracker, tmp_path):
    put(tracker, text="Пост", kind=TitleKind.GAME)

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert thumb(html) == ("inbox-thumb", "🎮") and under_the_text(html) is None


def test_an_item_brought_back_has_its_picture(tracker, tmp_path):
    item = pictured(tracker)
    client = make_client(tracker, tmp_path)
    client.post(f"/inbox/{item}/remove", headers=HTMX)

    html = client.post(f"/inbox/{item}/restore", headers=HTMX).text

    assert f'src="/inbox/{item}/picture"' in html and client.get(f"/inbox/{item}/picture").content == JPEG
