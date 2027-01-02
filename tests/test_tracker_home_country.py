"""The country of the stores and the work days by the zone of the launch file (spec 3.1 of stage 8.3): each row of its
table, the old names of zones, a table that cannot be read, and what the core shows while nothing is stored."""

import asyncio
import logging
from datetime import datetime, timezone
from importlib import resources
from zoneinfo import ZoneInfo

import pytest

from app.tracker import home_country
from app.tracker.core import SettingsChange, Tracker
from app.tracker.db import create_session_factory
from app.tracker.home_country import OLD_ZONES, SUNDAY_COUNTRIES, SUNDAY_TO_THURSDAY, Home, home_of  # before `conftest.py` patches it
from app.tracker.models import SettingRecord
from app.tracker.platforms import STORE_COUNTRIES

MONDAY_TO_FRIDAY = frozenset({0, 1, 2, 3, 4})
NEUTRAL = Home("us", MONDAY_TO_FRIDAY)
# an old name that is no place of one country, or whose modern name is a place of another one
NOT_OF_A_COUNTRY = {"CET", "EET", "EST", "HST", "MET", "MST", "WET", "Atlantic/Jan_Mayen", "Pacific/Johnston"}


@pytest.fixture(autouse=True)
def table_read_anew():
    home_country._countries_of_zones.cache_clear()
    yield
    home_country._countries_of_zones.cache_clear()


@pytest.mark.parametrize("zone, country, workdays", [
    ("Europe/Moscow", "ru", MONDAY_TO_FRIDAY), ("America/New_York", "us", MONDAY_TO_FRIDAY),
    ("Europe/Kyiv", "ua", MONDAY_TO_FRIDAY), ("Asia/Tokyo", "jp", MONDAY_TO_FRIDAY),
    ("Asia/Dubai", "ae", MONDAY_TO_FRIDAY),  # Monday to Friday since 2022
    ("Asia/Jerusalem", "il", SUNDAY_TO_THURSDAY), ("Asia/Riyadh", "sa", SUNDAY_TO_THURSDAY),
    ("Asia/Kathmandu", "us", MONDAY_TO_FRIDAY),  # no such country in the table of stores
    ("Africa/Cairo", "us", SUNDAY_TO_THURSDAY),  # the same, its week begins on Sunday
    ("", "us", MONDAY_TO_FRIDAY), (None, "us", MONDAY_TO_FRIDAY), ("UTC", "us", MONDAY_TO_FRIDAY),
    ("Etc/GMT-3", "us", MONDAY_TO_FRIDAY), ("Mars/Olympus", "us", MONDAY_TO_FRIDAY),
    ("Europe/Kiev", "ua", MONDAY_TO_FRIDAY), ("Asia/Tel_Aviv", "il", SUNDAY_TO_THURSDAY),  # old names
    ("US/Eastern", "us", MONDAY_TO_FRIDAY), ("Asia/Calcutta", "in", MONDAY_TO_FRIDAY),
])
def test_each_row_of_the_table_of_the_spec(zone, country, workdays):
    assert home_of(zone) == Home(country, workdays)


def test_every_old_name_of_a_zone_gives_the_country_of_its_modern_name():
    folder = resources.files("tzdata").joinpath("zoneinfo")
    modern = {
        row[2]: row[0].lower() for line in folder.joinpath("zone.tab").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#") and (row := line.split("\t"))
    }
    links = [line.split()[1:3] for line in folder.joinpath("tzdata.zi").read_text(encoding="utf-8").splitlines() if line.startswith("L ")]
    expected = {
        old: modern[new] for new, old in links
        if old not in modern and old not in NOT_OF_A_COUNTRY and modern.get(new) in {*STORE_COUNTRIES, *SUNDAY_COUNTRIES}
    }

    assert {name: country for country, names in OLD_ZONES.items() for name in names} == expected


@pytest.mark.parametrize("broken", [OSError("gone"), ModuleNotFoundError("tzdata"), None])
def test_a_table_that_cannot_be_read_gives_the_defaults_and_one_line_in_the_log(monkeypatch, caplog, broken):
    def read():
        if broken is not None:
            raise broken
        return "a line without tabs\n"

    monkeypatch.setattr(home_country, "read_zone_table", read)

    with caplog.at_level(logging.WARNING):
        assert [home_of("Asia/Jerusalem"), home_of("Europe/Moscow")] == [NEUTRAL, NEUTRAL]

    assert caplog.text.count("the table of time zones and countries cannot be read") == 1


# --- the core -----------------------------------------------------------------------------------------------------------


class NoSender:
    async def send(self, message, actions=()):
        pass


def tracker_in(zone, session_factory=None):
    return Tracker(
        session_factory or create_session_factory("sqlite://"), clock=lambda: datetime(2027, 1, 2, 10, tzinfo=timezone.utc),
        sender=NoSender(), sources={}, default_tz=zone,
    )


def shown(tracker):
    view = asyncio.run(tracker.settings())
    return view.saved.store_country, view.workdays


@pytest.fixture
def real_home(monkeypatch):
    monkeypatch.setattr(home_country, "home_of", home_of)


@pytest.mark.parametrize("zone, expected", [
    (ZoneInfo("Asia/Jerusalem"), ("il", SUNDAY_TO_THURSDAY)), (ZoneInfo("Europe/Berlin"), ("de", MONDAY_TO_FRIDAY)),
    (ZoneInfo("UTC"), ("us", MONDAY_TO_FRIDAY)), (timezone.utc, ("us", MONDAY_TO_FRIDAY)),
])
def test_an_instance_with_nothing_stored_takes_both_from_the_zone_of_the_launch_file(real_home, zone, expected):
    assert shown(tracker_in(zone)) == expected


def test_a_zone_chosen_in_settings_moves_neither(real_home):
    tracker = tracker_in(ZoneInfo("Europe/Berlin"))
    asyncio.run(tracker.save_settings(SettingsChange(tz_name="Asia/Jerusalem")))

    assert shown(tracker) == ("de", MONDAY_TO_FRIDAY)


def test_what_is_stored_wins_and_what_cannot_be_read_falls_back_to_the_zone(real_home):
    factory = create_session_factory("sqlite://")
    tracker = tracker_in(ZoneInfo("Asia/Jerusalem"), factory)
    asyncio.run(tracker.save_settings(SettingsChange(store_country="jp", workdays=[2])))
    assert shown(tracker) == ("jp", {2})

    with factory() as session:
        session.get(SettingRecord, "store_country").value = "zz"
        session.get(SettingRecord, "workdays").value = "every day"
        session.commit()
    assert shown(tracker) == ("il", SUNDAY_TO_THURSDAY)
