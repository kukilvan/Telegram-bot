"""The pages of ticket 05 of stage 8.1 in English (spec 8.1): the card of a film, a series, an anime and a game, «Входящие»,
each section of Settings with its errors, the wishlist, the copies and the CSV. The titles keep their data as the sources
give it, so the Russian of the data is taken out before the letters are looked for. Also the words of the blocks no fake
source fills: the price of Steam, the Google Drive copy, the wishlist and the line under the status of a card."""

import asyncio
import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest

from app import language
from app.language import Language
from app.tracker import status_notes
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.drive_rows import DriveSetup, drive_part
from app.tracker.drive_state import DriveState
from app.tracker.models import InboxReason, TitleStatus
from app.tracker.price_rows import steam_view
from app.tracker.prices import PRICE, SLOT, Price, PriceLook
from app.tracker.seasons import Season
from app.tracker.sources.igdb_games import IgdbGameSource
from app.tracker.wishlist_models import LibraryProblem, WishlistProblem
from app.tracker.wishlist_rows import library_line, wishlist_block
from test_igdb_game_source import FakeIgdb, FakeSteam, steam
from test_tracker_series import FakeSeriesSource, show, weekly
from test_web_inbox import make_client, put
from test_web_two_languages import HTMX, NAMES, RUSSIAN, FakeMovies, FakeSender, clean

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
WITCHER = "1942"


def run(coroutine):
    return asyncio.run(coroutine)


@pytest.fixture
def tracker():
    silo = show("125988", "Silo", Season(1, "Сезон 1", 2, weekly("2023-05-05", 2)), Season(2, "Сезон 2", 3, weekly("2027-01-05", 3)))
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: NOW, sender=FakeSender(),
        sources={
            "movie": FakeMovies(), "series": FakeSeriesSource(silo),
            "game": IgdbGameSource(FakeIgdb(), FakeSteam({292030: steam(292030)})),
        },
    )


@pytest.fixture
def client(tracker, tmp_path):
    language.choose(Language.EN)
    return make_client(tracker, tmp_path, now=NOW)


def without_data(html: str, card) -> str:
    """The page with the Russian the sources gave taken out: names, description, genres, season and film names."""
    data = [card.name, card.original_name or "", card.overview or "", *card.genres]
    data += [row.name for row in card.season_rows] + [film.name for film in card.franchise_movies]
    for text in sorted(filter(RUSSIAN.search, data), key=len, reverse=True):
        for written in (text, text.replace("&", "&amp;").replace('"', "&#34;").replace("'", "&#39;")):
            html = html.replace(written, "")
    return html


def card_page(client, tracker, title_id: int, fragment: bool = False) -> str:
    card = run(tracker.title_card(title_id))
    response = client.get(f"/titles/{title_id}", headers=HTMX if fragment else {})
    assert response.status_code == 200
    page = without_data(response.text, card)
    found = [line.strip() for line in page.splitlines() if RUSSIAN.search(line)]
    assert found == [], found[:5]
    return page


def test_the_card_of_a_film_is_english(client, tracker):
    title_id = run(tracker.add_title("movie", "3")).title_id
    page = card_page(client, tracker, title_id)
    assert all(word in page for word in ("Release", "In cinemas", "Digital release", "not announced", "Delete"))
    assert "Delete “Sicario” with all seasons and events?" in page and "Coming to cinemas 5 March 2027" in page
    assert "A check mark" not in page


def test_the_card_of_a_series_is_english_with_its_presses(client, tracker):
    title_id = run(tracker.add_title("series", "125988")).title_id
    page = card_page(client, tracker, title_id)
    assert all(word in page for word in ("Seasons", "Mark all released", "Season 1", "Want to watch"))
    season = run(tracker.title_card(title_id)).season_rows[0].id
    marked = client.post(f"/titles/{title_id}/seasons/{season}", data={"watched": "1"}, headers=HTMX)
    assert "of 1 watched" in without_data(marked.text, run(tracker.title_card(title_id)))
    gone = client.post(f"/titles/{title_id}/seasons/999999", data={"watched": "1"}, headers=HTMX)
    assert "This season is gone" in gone.text
    wrong = client.post(f"/titles/{title_id}/score", data={"score": "99"}, headers=HTMX)
    assert "There is no such score" in wrong.text


def test_the_card_of_a_game_is_english(client, tracker):
    title_id = run(tracker.add_title("game", WITCHER)).title_id
    page = card_page(client, tracker, title_id)
    assert all(word in page for word in ("Platforms", "A check mark: I play here", "Out on PC", "Open on Steam"))
    gone = client.post(f"/titles/{title_id}/platforms/nope", data={"playing": "1"}, headers=HTMX)
    assert "no longer has this platform" in gone.text


def test_a_title_that_is_gone_and_its_deletion_are_english(client, tracker):
    assert "This title is not in the list" in clean(client.get("/titles/999"), 404)
    title_id = run(tracker.add_title("movie", "3")).title_id
    assert client.post(f"/titles/{title_id}/delete").status_code == 303
    assert "Deleted: “Sicario”" in clean(client.get("/list"))


def test_the_inbox_is_english_with_its_items_and_answers(client, tracker):
    put(tracker, text="Some post about a film", reason=InboxReason.NOT_FOUND)
    number = put(tracker, media="photo", reason=InboxReason.NO_TEXT)
    page = clean(client.get("/inbox"))
    assert all(word in page for word in ("Inbox", "not found", "no text", "No type chosen", "without a caption", "Remove"))
    removed = client.post(f"/inbox/{number}/remove", headers=HTMX)
    assert "The entry is removed" in clean(removed) and ">Undo</button>" in removed.text
    assert "Nothing here" in clean(client.get("/inbox")) or "Some post" in client.get("/inbox").text
    clean(client.post("/inbox/999/restore", headers=HTMX))
    clean(client.post("/inbox/999/add/0", headers=HTMX))


def test_every_section_of_the_settings_is_english(client):
    page = clean(client.get("/settings?open=messages"))
    assert all(word in page for word in (
        ">Messages<", ">Games<", ">Series<", "Backups and export", "App and sign-in", "Work days", "Summary hour",
        "Quiet hours", "Time zone", "My platforms", "Store country", "Steam profile", "Split a season after a break of",
        "Make a backup now", "Sign out on all devices", "App address", "5 weeks", "Mon", "Export",
    ))
    clean(client.get("/settings"))


@pytest.mark.parametrize("group, sent, said", [
    ("hours", {"summary_at": "25:00", "quiet_from": "21:00", "quiet_until": "07:30"}, "write the time like 15:00"),
    ("hours", {"summary_at": "15:00", "quiet_from": "nope", "quiet_until": "07:30"}, "Quiet hours: write the time like 21:00"),
    ("hours", {"summary_at": "22:00", "quiet_from": "21:00", "quiet_until": "07:30"}, "the summary will not come"),
    ("zone", {"timezone": "Mars/Base"}, "No such time zone"),
    ("platforms", {}, "mark at least one platform"),
    ("platforms", {"platform": "abacus"}, "choose platforms from the list"),
    ("country", {"store_country": "zz"}, "choose a country from the list"),
    ("parts", {"part_gap_weeks": "99"}, "a whole number from 1 to 52"),
])
def test_a_refusal_of_a_group_is_english_with_and_without_htmx(client, group, sent, said):
    assert said in clean(client.post(f"/settings/save/{group}", data=sent, headers=HTMX))
    assert said in clean(client.post(f"/settings/save/{group}", data=sent), 400)


def test_a_saved_group_says_saved_and_a_wrong_profile_is_refused_in_english(client):
    assert "Saved" in clean(client.post("/settings/save/country", data={"store_country": "us"}, headers=HTMX))
    assert "United States" in clean(client.get("/settings"))
    refused = client.post("/settings/steam-profile", data={"steam_profile": "not a link"}, headers=HTMX)
    assert "Steam profile: paste a link like" in clean(refused)
    clean(client.post("/settings/backup", headers=HTMX))
    assert client.post("/settings/sign-out-everywhere").status_code == 303
    assert "You signed out on all devices" in clean(client.get("/login?out=everywhere"))


def test_the_csv_is_english_with_commas_and_the_russian_one_as_before(client, tracker):
    run(tracker.add_title("movie", "1"))
    content = client.get("/settings/export.csv").content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(content)))
    assert rows[0] == ["Name", "Original name", "Type", "Status", "Score", "Year", "Added", "Finished"]
    assert rows[1][:4] == [NAMES["1"], f"{NAMES['1']} (original)", "Film", "Want to watch"]
    language.choose(Language.RU)
    content = client.get("/settings/export.csv").content.decode("utf-8-sig")
    assert content.splitlines()[0] == "Название;Оригинальное название;Тип;Статус;Оценка;Год;Добавлен;Завершён"


def english_only(*texts: str) -> None:
    assert [text for text in texts if RUSSIAN.search(text)] == []


def test_the_block_of_steam_is_english():
    now = datetime(2026, 12, 25, 12, 0)
    with language.using(Language.EN):
        none = steam_view("il", None, None, None, [], now, timezone.utc)
        waiting = steam_view("il", "1", None, None, [], now, timezone.utc)
        discount = steam_view(
            "il", "1",
            PriceLook("1", "il", PRICE, f"₪{SLOT}", Price(final=19530, original=27900, pct=30, ends_at=now + timedelta(days=5))),
            now, [], now, timezone.utc,
        )
        english_only(none.line, none.bot_line, waiting.line, discount.line, discount.caption, discount.checked)
        assert none.caption == "Prices for Israel" and discount.line.startswith("Discount −30%")


def test_the_block_of_the_google_drive_copy_is_english():
    with language.using(Language.EN):
        words = lambda moment: "today at 07:58"
        off = drive_part(DriveSetup.OFF, False, True, 8080)
        sent = drive_part(DriveSetup.ON, True, True, 8080, DriveState(last_success_at=NOW.replace(tzinfo=None), kept=2), words)
        elsewhere = drive_part(DriveSetup.ON, False, False, 8080)
        english_only(off.line, sent.line.replace("Трекер — копии", ""), sent.hint, elsewhere.elsewhere)
        assert "2 backups there, up to 30 are kept" in sent.line


def test_the_block_of_the_wishlist_is_english():
    now = datetime(2026, 12, 25, 12, 0)
    with language.using(Language.EN):
        lines = []
        for problem in (None, *WishlistProblem):
            block = wishlist_block("1", 3, now, problem, running=False, now=now, left=2)
            lines += [block.line, block.hint, block.short]
        for problem in (None, *LibraryProblem):
            lines.append(library_line(1, now, problem, now=now).text)
        first = wishlist_block("1", None, None, None, running=True, now=now)
        english_only(*lines, first.line, first.short)


@pytest.mark.parametrize("kind, status", [
    ("movie", TitleStatus.WANT), ("series", TitleStatus.IN_PROGRESS), ("series", TitleStatus.WAITING),
    ("series", TitleStatus.TO_FINISH), ("movie", TitleStatus.WATCHED),
])
def test_the_line_under_the_status_is_english(tracker, client, kind, status):
    external_id = {"movie": "1", "series": "125988"}[kind]  # «1» is out, so it can be marked
    title_id = run(tracker.add_title(kind, external_id)).title_id
    if kind == "series" and status != TitleStatus.WANT:
        card = run(tracker.title_card(title_id))
        for row in card.season_rows:
            if row.can_mark:
                run(tracker.set_season_watched(title_id, row.id, True))
    elif status == TitleStatus.WATCHED:
        run(tracker.mark_watched(title_id))
    card = run(tracker.title_card(title_id))
    with language.using(Language.EN):
        english_only(status_notes.note(card, timezone.utc))


def test_the_dates_of_a_film_are_told_in_english():
    today = date(2026, 12, 25)
    with language.using(Language.EN):
        assert status_notes.film_release(date(2027, 1, 1), None, today) == "Coming to cinemas 1 January 2027"
        assert status_notes.film_release(date(2026, 1, 1), None, today) == "In cinemas since 1 January 2026 · digital release not announced"
        assert status_notes.film_release(None, date(2026, 1, 1), today) == "Available at home since 1 January 2026"
        assert status_notes.out_words(1) == "1 season out" and status_notes.platforms_words(["PC", "PS5"]) == "PC and PS5"
