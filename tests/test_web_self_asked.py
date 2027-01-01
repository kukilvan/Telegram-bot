"""The addresses a page asks by itself, with no press of the owner (spec 7 of stage 6.7; the wish of the review of 6.6): every
such trigger of the templates is in the table below, and no answer to one sets a cookie — it comes at any moment, and would
put back the session as it was before a press made meanwhile."""

import re
from pathlib import Path

import pytest

import test_tracker_trailers as core_trailers
from test_tracker_trailers import game_out
from app.tracker.games import FULL
from test_web_card import HTMX, add, make_client

TEMPLATES = Path(__file__).resolve().parent.parent / "app" / "web" / "templates"

# the fixtures of the core's tests; assigned, not imported, so a test may take them by name and pyflakes stays quiet
anime, clock, factory = core_trailers.anime, core_trailers.clock, core_trailers.factory
films, games, shows, tracker = core_trailers.films, core_trailers.games, core_trailers.shows, core_trailers.tracker

# (the template, what its `hx-get` says) → the address, `{title}` a game of the list. A new trigger: a row here, and
# `request.session.modified = False` in its handler
SELF_ASKED = {
    ("card_body.html", "{{ trailer_address }}"): "/titles/{title}/trailer",
    ("card_body.html", "{{ store.ask }}"): "/titles/{title}/playstation",
    ("inbox_removed.html", "/notice-seen"): "/notice-seen",
    ("macros.html", "/notice-seen"): "/notice-seen",
    ("settings_translation.html", "{{ address }}"): "/settings/translation",
    ("settings_wishlist.html", "{{ block_address }}"): "/settings/steam-wishlist",
    ("telegram_note.html", "/telegram-note"): "/telegram-note",
}
# an event that needs no press: at the start of the trigger or after a comma
BY_ITSELF = re.compile(r"(?:^|,)\s*(?:every|load|revealed|intersect)\b")
TRIGGER = re.compile(r"""hx-trigger\s*=\s*(["'])(.*?)\1""", re.S)
# a trigger made of a variable: what it can be is looked at here by hand
MADE = {("settings.html", "{{ trigger }}, submit")}


def triggers():
    """(the template, the trigger, the text of its tag) of every trigger of the templates."""
    for path in sorted(TEMPLATES.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        for found in TRIGGER.finditer(text):
            tag = text[text.rindex("<", 0, found.start()):found.end()]
            yield path.name, found.group(2), tag


def test_every_trigger_that_needs_no_press_is_in_the_table():
    asked = []
    for name, trigger, tag in triggers():
        if BY_ITSELF.search(trigger):
            [address] = re.findall(r'hx-get="([^"]*)"', tag)  # a page asks by itself with a GET only
            asked.append((name, address))

    assert sorted(asked) == sorted(SELF_ASKED)


def test_a_trigger_made_of_a_variable_is_known_and_none_of_its_values_asks_by_itself():
    assert {(name, trigger) for name, trigger, _ in triggers() if "{{" in trigger} == MADE
    values = re.findall(r"""trigger\s*=\s*"([^"{]*)\"""", (TEMPLATES / "settings.html").read_text(encoding="utf-8"))
    assert values and not any(BY_ITSELF.search(value) for value in values)


def test_the_search_for_triggers_sees_each_form():
    for trigger in ("every 2s", "load", "load delay:5s, click", "click, every 60s", "change,load"):
        assert BY_ITSELF.search(trigger), trigger
    for trigger in ("change", "input delay:500ms, submit", "click from:#load"):
        assert not BY_ITSELF.search(trigger), trigger


@pytest.mark.parametrize("address", sorted(set(SELF_ASKED.values())))
def test_no_answer_to_them_sets_a_cookie(tracker, games, tmp_path, address):
    client = make_client(tracker, tmp_path)
    games.put("1", game_out((FULL, "2025-01-01")), "Hades II")
    title = add(tracker, "game", "1")

    for number in (title, 999):  # the title is gone: an answer too
        answer = client.get(address.format(title=number), headers=HTMX)
        assert answer.status_code in (200, 204) and "set-cookie" not in answer.headers
    assert "set-cookie" in client.get(f"/titles/{title}").headers  # an ordinary page renews it
