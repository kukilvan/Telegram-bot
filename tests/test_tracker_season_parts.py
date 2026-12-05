"""Tracker core: the pieces of a season row of the web card (`season_words.season_parts`, spec 9.2c · 3, 2.4) and the title's own
source on the card (`TitleCard.source`, 3.1–3.2)."""

from datetime import datetime, timezone

import pytest

from app.tracker.cards import SourceRef
from app.tracker.release_dates import ReleaseDate
from app.tracker.season_words import SeasonParts, season_parts, season_row_text
from app.tracker.seasons import RELEASED, Episode, SeasonAnnouncement, SeasonProgress, SeasonRow
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from test_tracker_card_data import ANNOUNCED_ONLY, NAMED, T0, FakeMovieSource, FakeSender, FakeSeriesSource, add, card

UTC = timezone.utc


@pytest.fixture
def tracker():
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: T0, sender=FakeSender(),
        sources={"series": FakeSeriesSource(NAMED, ANNOUNCED_ONLY), "movie": FakeMovieSource()},
    )


def row(number=1, name="", progress=None, announcement=None):
    return SeasonRow(
        id=number, number=number, name=name, watched=False, can_mark=progress is not None,
        progress=progress, announcement=announcement,
    )


def test_a_released_season_has_its_label_and_its_progress_and_no_pill():
    released = row(1, "Сезон 1", SeasonProgress(1, 12, 12, RELEASED, None))

    assert season_parts(released) == SeasonParts("Сезон 1", "вышло 12 из 12", "")


def test_the_own_name_comes_before_the_progress():
    named = row(2, "Магическая битва", SeasonProgress(2, 23, 23, RELEASED, None))

    assert season_parts(named) == SeasonParts("Сезон 2", "Магическая битва · вышло 23 из 23", "")


def test_a_season_on_air_in_parts_has_the_part_in_its_label_and_the_next_episode_in_its_detail():
    coming = Episode(5, datetime(2026, 10, 12, 15, 0, tzinfo=UTC))
    on_air = row(3, "", SeasonProgress(3, 4, 12, "RELEASING", coming, part=1))

    parts = season_parts(on_air, UTC)

    assert parts.label == "Сезон 3, часть 1" and parts.pill == ""
    assert parts.detail.startswith("вышло 4 из 12, следующая — пн, 12 окт")


def test_a_complete_part_names_the_start_of_the_next_one_as_the_line_of_today():
    start = Episode(13, datetime(2027, 1, 9, 15, 0, tzinfo=UTC))
    done = row(3, "", SeasonProgress(3, 12, 12, RELEASED, None, part=1, next_part=2, next_part_start=start))

    assert season_parts(done, UTC).detail == "вышло 12 из 12; часть 2 — с 9 января"


def test_an_announced_season_with_a_date_has_it_in_the_pill():
    premiere = Episode(1, datetime(2027, 7, 8, 12, 0, tzinfo=UTC))
    announced = row(4, "", announcement=SeasonAnnouncement(4, premiere))

    assert season_parts(announced, UTC) == SeasonParts("Сезон 4", "анонсирован", "8 июля 2027")


def test_an_approximate_premiere_has_its_rough_label_in_the_pill():
    month = row(4, "", announcement=SeasonAnnouncement(4, Episode(1, None, rough=ReleaseDate(2027, 1))))
    quarter = row(5, "", announcement=SeasonAnnouncement(5, Episode(1, None, rough=ReleaseDate(2026, quarter=4))))

    assert season_parts(month).pill == "январь 2027" and season_parts(quarter).pill == "4 квартал 2026"


def test_an_announced_season_without_a_date_says_so_and_has_no_pill():
    named = row(4, "Смертельная миграция. Часть 2", announcement=SeasonAnnouncement(4, None))

    assert season_parts(named) == SeasonParts(
        "Сезон 4", "Смертельная миграция. Часть 2 · анонсирован, дата не объявлена", ""
    )


def test_a_default_name_is_not_repeated_in_the_detail():
    assert season_parts(row(3, "Season 3", announcement=SeasonAnnouncement(3, None))).detail == "анонсирован, дата не объявлена"


def test_the_line_of_today_stays_for_whatever_reads_it():
    released = row(2, "Магическая битва", SeasonProgress(2, 8, 8, RELEASED, None))

    assert season_row_text(released) == "Сезон 2 — Магическая битва: вышло 8 из 8"


def test_the_rows_of_a_real_card_give_their_parts(tracker):
    named = add(tracker, "series", NAMED.external_id)

    parts = [season_parts(r, timezone.utc) for r in card(tracker, named).season_rows]

    assert parts[0] == SeasonParts("Сезон 1", "вышло 8 из 8", "")
    assert parts[1].label == "Сезон 2" and parts[1].detail.startswith("Магическая битва · вышло 7 из 8, следующая — ")
    assert parts[2] == SeasonParts("Сезон 3", "анонсирован, дата не объявлена", "")


def test_the_card_carries_the_id_of_the_title_in_its_own_source(tracker):
    series, film = add(tracker, "series", ANNOUNCED_ONLY.external_id), add(tracker, "movie", "693134")

    assert card(tracker, series).source == SourceRef("tmdb_tv", ANNOUNCED_ONLY.external_id)
    assert card(tracker, film).source == SourceRef("tmdb_movie", "693134", "")
