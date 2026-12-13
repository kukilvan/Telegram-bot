"""A save of one group of the settings (spec 9.2c · 8, 3.2): what was not sent stays as it is stored, the hours are checked
over the stored ones that were not sent, two groups at once both stand. Through the facade, on SQLite in memory; the two
threads on a file."""

import asyncio
import threading
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.tracker.core import SettingsChange, SettingsField, SettingsRefused, Tracker
from app.tracker.db import create_session_factory
from app.tracker.models import SettingRecord

NOW = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
FULL = {
    "tz_name": "Asia/Tokyo", "workdays": [0, 1], "summary_at": "16:00", "quiet_from": "22:00", "quiet_until": "06:00",
    "part_gap_weeks": "8", "my_platforms": ["pc", "xbox_series"], "store_country": "us",
}
STORED = {
    "timezone": "Asia/Tokyo", "workdays": [0, 1], "summary_at": "16:00", "quiet_from": "22:00", "quiet_until": "06:00",
    "part_gap_weeks": 8, "my_platforms": ["pc", "xbox_series"], "store_country": "us",
}
ONE = [  # a field alone, the setting it changes and the value stored
    ({"tz_name": "Europe/Paris"}, "timezone", "Europe/Paris"),
    ({"workdays": []}, "workdays", []),
    ({"summary_at": "9:30"}, "summary_at", "09:30"),
    ({"quiet_from": "23:00"}, "quiet_from", "23:00"),
    ({"quiet_until": "07:00"}, "quiet_until", "07:00"),
    ({"part_gap_weeks": "3"}, "part_gap_weeks", 3),
    ({"my_platforms": ["ps5"]}, "my_platforms", ["ps5"]),
    ({"store_country": "de"}, "store_country", "de"),
]


class FakeSender:
    async def send(self, message, actions=()):
        pass


def run(coro):
    return asyncio.run(coro)


def core(session_factory):
    return Tracker(session_factory, clock=lambda: NOW, sender=FakeSender(), sources={}, default_tz=ZoneInfo("UTC"))


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(session_factory):
    return core(session_factory)


def stored(session_factory):
    with session_factory() as session:
        return {r.key: r.value for r in session.scalars(select(SettingRecord))}


@pytest.mark.parametrize("sent, key, value", ONE, ids=[key for _, key, _ in ONE])
def test_a_field_alone_stores_only_itself(tracker, session_factory, sent, key, value):
    run(tracker.save_settings(SettingsChange(**sent)))
    assert stored(session_factory) == {key: value}  # nothing of the others on an empty base

    run(tracker.save_settings(SettingsChange(**FULL)))
    run(tracker.save_settings(SettingsChange(**sent)))
    assert stored(session_factory) == {**STORED, key: value}


def test_the_zone_of_the_launch_file_is_sent_as_an_empty_text_and_not_sent_is_another_thing(tracker, session_factory):
    run(tracker.save_settings(SettingsChange(**FULL)))

    run(tracker.save_settings(SettingsChange(workdays=[3])))
    assert stored(session_factory)["timezone"] == "Asia/Tokyo"

    run(tracker.save_settings(SettingsChange(tz_name="")))
    assert "timezone" not in stored(session_factory)


def test_nothing_sent_stores_nothing(tracker, session_factory):
    run(tracker.save_settings(SettingsChange()))
    assert stored(session_factory) == {}

    run(tracker.save_settings(SettingsChange(**FULL)))
    run(tracker.save_settings(SettingsChange()))
    assert stored(session_factory) == STORED


@pytest.mark.parametrize("sent, clash", [
    ({"summary_at": "23:00"}, "Час сводки 23:00 попадает в тихие часы 22:00–06:00"),
    ({"quiet_from": "15:30"}, "Час сводки 16:00 попадает в тихие часы 15:30–06:00"),
    ({"quiet_until": "17:00", "quiet_from": "10:00"}, "Час сводки 16:00 попадает в тихие часы 10:00–17:00"),
    ({"quiet_until": "16:30"}, "Час сводки 16:00 попадает в тихие часы 22:00–16:30"),
])
def test_an_hour_is_checked_over_the_stored_ones_that_were_not_sent(tracker, session_factory, sent, clash):
    run(tracker.save_settings(SettingsChange(**FULL)))

    with pytest.raises(SettingsRefused) as refused:
        run(tracker.save_settings(SettingsChange(**sent)))

    assert refused.value.field == SettingsField.SUMMARY_AT
    assert refused.value.text == f"{clash} — сводка не придёт. Сдвиньте час сводки или тихие часы"
    assert stored(session_factory) == STORED


def test_hours_stored_before_the_check_that_clash_stop_no_other_group(tracker, session_factory):
    run(tracker.save_settings(SettingsChange(**FULL)))
    with session_factory() as session:  # as an earlier version let the owner store
        session.get(SettingRecord, "summary_at").value = "22:30"
        session.commit()

    for sent in ({"workdays": [2]}, {"tz_name": ""}, {"part_gap_weeks": "4"}, {"my_platforms": ["pc"]}, {"store_country": "il"}):
        run(tracker.save_settings(SettingsChange(**sent)))

    assert stored(session_factory)["workdays"] == [2] and stored(session_factory)["summary_at"] == "22:30"
    with pytest.raises(SettingsRefused):  # any of the hours still has to put them right
        run(tracker.save_settings(SettingsChange(quiet_from="22:15")))


def test_a_refusal_of_one_of_the_sent_fields_stores_none_of_them_and_names_the_first(tracker, session_factory):
    with pytest.raises(SettingsRefused) as refused:
        run(tracker.save_settings(SettingsChange(workdays=[1], quiet_until="x", part_gap_weeks="0", store_country="xx")))

    assert refused.value.field == SettingsField.QUIET and stored(session_factory) == {}
    with pytest.raises(SettingsRefused) as refused:  # the clash of the hours comes before the fields after them
        run(tracker.save_settings(SettingsChange(**{**FULL, "summary_at": "23:00", "part_gap_weeks": "0"})))
    assert refused.value.field == SettingsField.SUMMARY_AT


def test_the_press_hook_runs_once_in_a_save_and_not_in_a_refusal(tracker):
    calls = []
    tracker._settings.after_save = lambda session: calls.append(session.get(SettingRecord, "my_platforms").value)

    run(tracker.save_settings(SettingsChange(my_platforms=["ps5"])))
    with pytest.raises(SettingsRefused):
        run(tracker.save_settings(SettingsChange(my_platforms=[])))

    assert calls == [["ps5"]]  # with the new value already in the session


def test_two_groups_saved_at_once_from_two_cores_both_stand(tmp_path):
    url = f"sqlite:///{(tmp_path / 'tracker.db').as_posix()}"
    first, second = core(create_session_factory(url)), core(create_session_factory(url))
    start, errors = threading.Barrier(2), []

    def many(tracker, changes):
        try:
            start.wait()
            for change in changes:
                run(tracker.save_settings(change))
        except Exception as exc:  # a thread tells nobody by itself
            errors.append(exc)

    days = [SettingsChange(workdays=[day]) for day in range(7)]
    countries = [SettingsChange(store_country=code) for code in ("de", "il", "gb", "pl", "tr", "ua", "us")]
    threads = [threading.Thread(target=many, args=pair) for pair in ((first, days), (second, countries))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == [] and stored(create_session_factory(url)) == {"workdays": [6], "store_country": "us"}


def test_the_view_names_the_chosen_platforms_as_the_card_does(tracker):
    assert run(tracker.settings()).platforms_short == ("ПК", "PS5")

    run(tracker.save_settings(SettingsChange(my_platforms=["meta_quest", "switch_2", "ps5"])))

    assert run(tracker.settings()).platforms_short == ("PS5", "Switch 2", "Meta Quest")
