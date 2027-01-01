"""The core is split into modules behind one facade (docs/coding-standards.md, rule 7).

These tests guard the shape: `core.py` only assembles and passes calls on, no module grows past its limit, the kind of a
title is chosen in one table, and the pure modules stay free of the database. The behaviour itself is covered by the
tests of the core.
"""

import ast
import inspect
from pathlib import Path

import pytest

from app.tracker import core, core_inbox, kinds, polling
from app.tracker.models import TitleKind
from app.tracker.pollers.base import Poller

TRACKER = Path(core.__file__).parent
MODULES = (
    "context", "settings_store", "storage", "queue", "titles", "statuses", "listing", "feed", "polling", "delivery_service",
    "test_samples", "core", "core_inbox", "prices", "price_rows", "sources/steam_prices", "follow_ups", "sources/igdb_follow_ups", "inbox",
    "candidates", "candidates_russian", "candidates_english", "candidate_pool", "candidate_links", "name_forms", "offers",
    "offer_analysis", "offer_ranking", "inbox_answers", "sources/tmdb_find", "backups", "google_drive", "drive_copies", "exports", "login_reports",
    "checks", "sources/steam_languages", "sources/zog_pages", "export_all", "previews", "trailers",
    "wishlist", "wishlist_adding", "wishlist_store", "sources/steam_wishlist", "library", "sources/steam_library",
    "translation",
)
POLLERS = sorted((TRACKER / "pollers").glob("*.py"))
SIZED = sorted(  # every module of the core, found by a glob, so a new one cannot grow unseen (KI-56, KI-63)
    path for path in TRACKER.rglob("*.py")
    if path.name not in ("core.py", "__init__.py") and "migrations" not in path.relative_to(TRACKER).parts
)
PURE = (
    "dedup", "delivery", "movie_events", "series_events", "anime_events", "sequel_events", "seasons", "progress", "failures",
    "cards", "season_words", "kinds", "scores", "text", "genres", "feed_rows", "feed_released", "zones", "platforms", "games", "game_events", "game_rows",
    "prices", "price_rows", "follow_ups", "candidates", "candidates_russian", "candidates_english", "candidate_pool", "offer_analysis", "posters", "moment_words", "backup_events", "backup_rows",
    "drive_rows", "drive_state", "export_rows", "login_events", "russian", "russian_events", "sources/zog_pages",
    "release_dates", "series_messages", "sources/shikimori_chain", "offer_cards", "candidate_words", "candidate_links",
    "series_moves", "anime_samples", "sources/igdb_companies", "name_forms", "offer_ranking", "sources/igdb_genres",
    "preview_parts", "franchise_films", "videos", "sources/tmdb_videos", "wishlist_rows", "wishlist_events", "sources/igdb_wishlist",
    "sources/steam_numbers", "sources/igdb_russian", "event_words", "event_lines", "folding",
    "asked_texts", "translation_rows",
)
FACADE = ("core.py", "core_inbox.py")  # the facade and the part of it that `Tracker` inherits
MAX_LINES = 400
FACADE_MAX_LINES = 470  # the facade grows by one pass-through method per feature (rule 7); the docstrings stay short
FACADE_MAX_WIDTH = 120


def lines(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def imported_names(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    return names


@pytest.mark.parametrize("path", SIZED, ids=lambda p: p.relative_to(TRACKER).as_posix())
def test_no_part_of_the_core_is_longer_than_the_limit(path):
    assert lines(path) <= MAX_LINES


def test_the_facade_has_a_limit_of_its_own_and_no_line_is_wider_than_120_characters():
    assert lines(TRACKER / "core.py") <= FACADE_MAX_LINES
    wide = [
        f"{name}:{number}" for name in FACADE
        for number, text in enumerate((TRACKER / name).read_text(encoding="utf-8").splitlines(), 1)
        if len(text) > FACADE_MAX_WIDTH
    ]
    assert wide == []


@pytest.mark.parametrize("name", FACADE)
def test_the_facade_holds_only_assembly_and_hand_overs(name):
    source = (TRACKER / name).read_text(encoding="utf-8")
    sqlalchemy_names = {found for found in imported_names(TRACKER / name) if found.startswith("sqlalchemy")}

    assert sqlalchemy_names <= {"sqlalchemy.orm"}  # only the type of the session factory it is given
    assert "select(" not in source and ".execute(" not in source and "session." not in source


def test_every_public_method_of_the_facade_but_the_two_without_a_database_is_a_coroutine():
    # after the split no facade method names `session_factory`, so the source search of the async-interface test finds
    # nothing; this keeps rule 1 guarded by the type of the method itself
    ordinary = [
        name
        for name, method in inspect.getmembers(core.Tracker, predicate=inspect.isfunction)
        if not name.startswith("_") and not inspect.iscoroutinefunction(method)
    ]

    assert sorted(ordinary) == ["register_test_sample", "test_samples"]


def test_every_public_call_of_the_facade_is_handed_to_a_part():
    for name, method in inspect.getmembers(core.Tracker, predicate=inspect.isfunction):
        if name.startswith("_"):
            continue
        body = inspect.getsource(method).split('"""')[-1]  # what follows the docstring
        assert "self._" in body, name


def test_the_methods_of_the_inbox_come_to_the_facade_from_their_own_door():
    door = {name for name in vars(core_inbox.InboxDoor) if not name.startswith("_")}

    assert issubclass(core.Tracker, core_inbox.InboxDoor) and {"take_in", "inbox_items", "expire_inbox"} <= door
    assert not door & set(vars(core.Tracker))  # none is written twice


def test_the_core_does_not_ask_which_kind_a_title_is():
    offenders = []
    for path in [TRACKER / f"{name}.py" for name in MODULES if name not in ("polling",)] + POLLERS:
        for number, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = text.split("#")[0]
            if "TitleKind." in code and ("==" in code or "!=" in code or " in " in code or "{" in code):
                offenders.append(f"{path.name}:{number}")
    assert offenders == []


def test_every_kind_has_one_poller_with_the_same_set_of_actions():
    assert set(polling.POLLER_CLASSES) == set(TitleKind) == set(kinds.KINDS)
    for kind, poller_class in polling.POLLER_CLASSES.items():
        assert issubclass(poller_class, Poller), kind
        for action in (
            "snapshot_to_add", "first_seasons", "first_check", "store_extras", "apply", "feed", "card_part", "end_of_pass",
            "list_marks", "export_extras", "preview_part", "trailer_ids", "before_delete", "texts_asks",
        ):
            assert callable(getattr(poller_class, action)), (kind, action)


def test_the_pure_modules_know_nothing_of_the_database():
    for name in PURE:
        names = imported_names(TRACKER / f"{name}.py")  # `failures` reads httpx errors, but makes no call
        assert not {n for n in names if n.startswith(("sqlalchemy", "app.tracker.db", "app.providers"))}, name


def test_the_public_names_of_the_core_stay_importable_from_the_facade():
    for name in (
        "Tracker", "TestSample", "TitleNotFound", "UnknownEvent", "UnknownKind", "UnknownSeason", "UnknownTitle",
        "TitleSummary", "WatchableSeason", "AddResult", "DeleteResult", "ChangeResult", "SummaryResult",
        "TestEventResult", "DeliveryReport", "PollReport", "CannotScore", "ScoreView", "Feed", "FeedDay", "FeedTitle", "SettingsField",
        "UpcomingRow", "RecentRow", "FollowOffer", "Followable", "SettingsView", "SettingsChange", "SettingsRefused", "ZoneOption",
        "UnknownPlatform", "SourceNotConfigured", "IncomingMessage", "TakeIn", "InboxOutcome", "InboxReply", "VariantList", "VariantRow", "InboxEntry",
        "UnknownInboxItem", "InboxState", "InboxReason", "INBOX_REASONS", "MEDIA_WORDS", "WishlistBlock",
    ):
        assert hasattr(core, name), name


def test_titles_keeps_searching_adding_deleting_and_following_while_marks_and_rows_have_their_own_modules():
    moved = {
        "statuses": (
            "watchable_seasons", "toggle_season", "set_season_watched", "mark_all_released", "mark_watched",
            "mark_started", "set_platform_playing", "set_title_score", "set_season_score",
        ),
        "listing": ("list_titles", "overview", "title_card"),
    }
    titles = (TRACKER / "titles.py").read_text(encoding="utf-8")

    for module, names in moved.items():
        source = (TRACKER / f"{module}.py").read_text(encoding="utf-8")
        for name in names:
            assert f"async def {name}(" in source, (module, name)
            assert f"def {name}(" not in titles and f"def _{name}(" not in titles, (module, name)
    for name in ("search", "add_title", "delete_title", "follow", "follow_sequel"):
        assert f"async def {name}(" in titles, name


def test_the_glob_of_the_size_test_sees_every_module_of_the_core():
    names = {path.relative_to(TRACKER).as_posix() for path in SIZED}

    assert {"series_events.py", "games.py", "cards.py", "offers.py", "sources/shikimori_anime.py", "pollers/game.py"} <= names
    assert not names & {"core.py", "__init__.py", "pollers/__init__.py"}
    assert not any(name.startswith("migrations/") for name in names)
    assert set(f"{name}.py" for name in MODULES if name != "core") <= names
