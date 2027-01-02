"""The look («Просмотр») of a suggestion in the browser (spec 9.2c · 5, section 4): the page of each kind — the back bar
to the same search, the head with the cover, the description with «Ещё» and «Открыть в …», «Выход» or «Платформы» and
«Добавить в список» with `from=preview` —, a title in the list as a 303 to its card, an unknown kind and a bad id, a
source that has nothing, failed or is not connected, and the add from the look coming back to the Поиск (or, failed,
to the look). On a fake core."""

import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import language
from app.runtime import Health
from app.tracker.cards import SourceRef
from app.tracker.core import (
    AddResult, BadExternalId, PreviewPart, SourceFailed, SourceNotConfigured, TitleNotFound, TitlePreview,
)
from app.tracker.models import TitleKind
from app.web import create_web_app
from app.web.card import OVERVIEW_FOLD
from app.web.posters import image_sources
from web_helpers import error_markup, menu_item, notice_text, without_icons

PASSWORD = "correct horse battery"
T0 = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
SEARCH = "/search?kind=movie&q=%D0%B4%D1%8E%D0%BD%D0%B0"  # «дюна»
IGDB_URL = "https://www.igdb.com/games/hollow-cocoon"
BROKEN = 13  # the number of a card the core cannot read

DUNE = TitlePreview(
    TitleKind.MOVIE, "Дюна", "Dune", 2021, ("Фантастика", "Приключения"), "/dune.jpg", "Пол Атрейдес…",
    SourceRef("tmdb_movie", "438631"),
    PreviewPart("Выход", ("В кино — 16 сентября 2021", "Дома — 22 октября 2021")),
)
PROPHECY = TitlePreview(
    TitleKind.SERIES, "Дюна: Пророчество", "Dune: Prophecy", 2024, ("Драма",), None, "", SourceRef("tmdb_tv", "90228"),
    PreviewPart("Выход", ("Сезонов: 2 · продолжается", "Сезон 2 — с 2027")),
)
JJK = TitlePreview(
    TitleKind.ANIME, "Магическая битва", "Jujutsu Kaisen", 2020, (), None, "", SourceRef("shikimori", "40748"),
    PreviewPart("Выход", ("Сезонов: 4 · фильмов: 1",)),
)
COCOON = TitlePreview(
    TitleKind.GAME, "Hollow Cocoon", "Hollow Cocoon", 2027, ("Платформер",), "https://images.igdb.com/c.jpg",
    "Жук…", SourceRef("igdb", "7001", IGDB_URL),
    PreviewPart("Платформы", platforms=(("ПК", "2027"), ("Switch 2", "дата не объявлена")), source_url=IGDB_URL),
)
LOOKS = {(look.kind, look.source.external_id): look for look in (DUNE, PROPHECY, JJK, COCOON)}


class FakeTracker:
    """The one door the pages use: the look, the title of the list by its id and the add, with a record of the calls."""

    def __init__(self, known=None, error=None, add_error=None):
        self.known = dict(known or {})
        self.error = error
        self.add_error = add_error
        self.created = True
        self.cards = {9: SimpleNamespace(id=9, name="Дюна: <Часть> вторая")}
        self.looked = []
        self.adds = []

    async def overview(self):
        raise RuntimeError("no status line in these tests")

    async def inbox_count(self):
        return 0

    async def inbox_item(self, item_id):
        return None

    async def known_title(self, kind, external_id):
        if not external_id.isdigit() or external_id.startswith("0"):
            raise BadExternalId(external_id)
        if kind is TitleKind.ANIME and self.error is KeyError:
            raise KeyError(kind)
        return self.known.get((kind, external_id))

    async def preview(self, kind, external_id):
        self.looked.append((kind, external_id))
        if self.error is not None and self.error is not KeyError:
            raise self.error
        return LOOKS.get((kind, external_id))

    async def add_title(self, kind, external_id):
        self.adds.append((kind, external_id))
        if self.add_error is not None:
            raise self.add_error
        return AddResult(5, created=self.created, name="Дюна")

    async def title_card(self, title_id):
        if title_id == BROKEN:
            raise RuntimeError("a broken snapshot")
        return self.cards.get(title_id)

    async def watchable_seasons(self, title_id):
        return []

    async def search(self, kind, query):
        return []


def make_client(tracker, tmp_path):
    app = create_web_app(
        health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker,
        image_sources=image_sources("https://shikimori.io"), now=lambda: T0, shikimori_base_url="https://shikimori.io",
    )
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


def look(client, kind="movie", number="438631", **params):
    return client.get("/search/preview", params={"kind": kind, "id": number, "q": "дюна", **params})


def back_bar(html):
    found = re.search(r'<nav class="back-bar" aria-label="Просмотр">\s*<a class="back-link" href="([^"]+)">', html)
    return found.group(1) if found else None


def copy_names(html):
    return re.findall(r"<span [^>]*data-copy-name[^>]*>(.*?)</span>", html, re.S)


def preview_line(html):
    """The words of the line under the name, as the eye reads them."""
    return re.sub(r"<[^>]+>", "", re.search(r'<p class="preview-line">(.*?)</p>', html, re.S).group(1))


def hidden(html, name):
    found = re.search(rf'<input type="hidden" name="{name}" value="([^"]*)">', html)
    return found.group(1) if found else None


def test_the_look_of_a_film_has_the_back_bar_the_head_the_description_the_release_and_the_add(tmp_path):
    tracker = FakeTracker()
    response = look(make_client(tracker, tmp_path))

    html = without_icons(response.text)
    assert response.status_code == 200 and tracker.looked == [(TitleKind.MOVIE, "438631")]
    assert back_bar(html) == SEARCH.replace("&", "&amp;") and "<span>Поиск</span>" in html
    assert "more-button" not in html and "status-pill" not in html  # no «⋯», no status
    assert '<div class="cover"><img src="https://image.tmdb.org/t/p/w342/dune.jpg"' in html
    assert copy_names(response.text) == ["Дюна", "Dune"] and preview_line(html) == "Dune · 2021"
    assert re.search(r'<p class="preview-line"><span [^>]*>Dune</span> · 2021</p>', html)  # the year is outside
    assert '<p class="preview-genres">Фантастика, Приключения</p>' in html
    assert '<p class="overview">Пол Атрейдес…</p>' in html
    assert '<a class="preview-source" href="https://www.themoviedb.org/movie/438631" target="_blank" rel="noopener" data-outside>' \
        '<span>Открыть в TMDb</span></a>' in html
    assert '<section class="card block mark-seasons" aria-labelledby="part-heading">' in html
    assert '<h2 class="block-title" id="part-heading">Выход</h2>' in html
    assert '<span>В кино — 16 сентября 2021</span><span>Дома — 22 октября 2021</span>' in html
    assert '<form method="post" action="/titles">' in html and "<button type=\"submit\">Добавить в список</button>" in html
    assert (hidden(html, "kind"), hidden(html, "external_id"), hidden(html, "q"), hidden(html, "from")) == (
        "movie", "438631", "дюна", "preview",
    )
    assert menu_item(response.text, "/search")[1]  # the menu marks «Поиск» open


def test_the_look_has_the_notice_of_a_copy_and_the_window_of_its_poster(tmp_path):
    client = make_client(FakeTracker(), tmp_path)

    film = without_icons(look(client).text)
    bare = look(client, "series", "90228").text  # no poster

    assert '<p id="copied" class="notice" role="status" hidden><span></span></p>' in film and 'id="copy-hint"' in film
    assert 'class="poster-open" popovertarget="full-poster"' in film
    assert '<img src="https://image.tmdb.org/t/p/original/dune.jpg" alt="" loading="lazy">' in film
    assert "poster-open" not in bare and "full-poster" not in bare and 'id="copied"' in bare


def test_a_series_and_an_anime_show_their_release_lines_and_their_sources(tmp_path):
    client = make_client(FakeTracker(), tmp_path)

    series = without_icons(look(client, "series", "90228").text)
    anime = without_icons(look(client, "anime", "40748").text)

    assert "<span>Сезонов: 2 · продолжается</span><span>Сезон 2 — с 2027</span>" in series
    assert 'href="https://www.themoviedb.org/tv/90228"' in series and "<span>Открыть в TMDb</span>" in series
    assert '<span class="poster-icon" aria-hidden="true">📺</span>' in series and '<div class="cover"></div>' in series
    assert '<p class="overview">' not in series  # no description: only the link
    assert "<span>Сезонов: 4 · фильмов: 1</span>" in anime
    assert 'href="https://shikimori.io/animes/40748"' in anime and "<span>Открыть в Shikimori</span>" in anime
    assert preview_line(anime) == "Jujutsu Kaisen · 2020" and "preview-genres" not in anime


def test_in_english_the_look_of_an_anime_leads_to_myanimelist(tmp_path):
    language.choose(language.Language.EN)

    html = without_icons(look(make_client(FakeTracker(), tmp_path), "anime", "40748").text)

    assert 'href="https://myanimelist.net/anime/40748"' in html and "<span>Open on MyAnimeList</span>" in html
    assert "shikimori.io/animes" not in html


def test_a_game_shows_its_platforms_with_their_dates_and_its_igdb_page(tmp_path):
    html = without_icons(look(make_client(FakeTracker(), tmp_path), "game", "7001").text)

    assert '<section class="card block mark-platforms" aria-labelledby="part-heading">' in html
    assert '<h2 class="block-title" id="part-heading">Платформы</h2>' in html
    rows = re.findall(r'<li class="row preview-platform"><span class="row-name">(.*?)</span>'
                      r'<span class="row-detail">(.*?)</span></li>', html)
    assert rows == [("ПК", "2027"), ("Switch 2", "дата не объявлена")]
    assert f'href="{IGDB_URL}"' in html and "<span>Открыть в IGDB</span>" in html
    assert '<p class="preview-line">2027</p>' in html  # the name equals its original: the year alone
    assert html.count("data-copy-name") == 1


def test_a_long_description_folds_with_more(tmp_path, monkeypatch):
    long = DUNE.__class__(**{**DUNE.__dict__, "overview": "я" * (OVERVIEW_FOLD + 1)})
    monkeypatch.setitem(LOOKS, (TitleKind.MOVIE, "438631"), long)

    html = look(make_client(FakeTracker(), tmp_path)).text

    assert '<details class="overview">' in html and '<span class="overview-more">Ещё</span>' in html


def test_a_look_with_no_part_has_no_part_card(tmp_path, monkeypatch):
    bare = COCOON.__class__(**{**COCOON.__dict__, "part": PreviewPart(source_url=IGDB_URL)})
    monkeypatch.setitem(LOOKS, (TitleKind.GAME, "7001"), bare)

    html = look(make_client(FakeTracker(), tmp_path), "game", "7001").text

    assert "part-heading" not in html and "Добавить в список" in html


def test_the_back_bar_and_the_form_keep_the_query_and_the_item(tmp_path):
    html = look(make_client(FakeTracker(), tmp_path), inbox="12").text

    assert back_bar(html) == "/search?kind=movie&amp;q=%D0%B4%D1%8E%D0%BD%D0%B0&amp;inbox=12"
    assert hidden(html, "q") == "дюна" and hidden(html, "inbox") == "12"


def test_a_title_in_the_list_is_not_looked_at_its_card_opens(tmp_path):
    tracker = FakeTracker(known={(TitleKind.MOVIE, "438631"): 7})

    response = look(make_client(tracker, tmp_path))

    assert response.status_code == 303 and response.headers["location"] == "/titles/7"
    assert tracker.looked == []  # no source is asked


@pytest.mark.parametrize(("kind", "number", "text"), [
    ("comic", "1", "Такого типа нет"),
    ("movie", "007", "Такого номера тайтла не бывает. Поищите заново"),
    ("movie", "abc", "Такого номера тайтла не бывает. Поищите заново"),
])
def test_an_unknown_kind_or_a_bad_id_gets_the_message_page_with_back_to_the_search(tmp_path, kind, number, text):
    tracker = FakeTracker()
    response = look(make_client(tracker, tmp_path), kind, number)

    html = without_icons(response.text)
    assert response.status_code == 404 and tracker.looked == []
    assert '<section class="card message-card">' in html and f"<p>{text}</p>" in html
    assert re.search(r'<a class="button-link secondary" href="/search\?kind=\w+&amp;q=[^"]+">Назад к поиску</a>', html)


def test_a_kind_without_a_source_gets_the_message_page(tmp_path):
    response = look(make_client(FakeTracker(error=KeyError), tmp_path), "anime", "40748")

    assert response.status_code == 404 and "<p>Такого типа нет</p>" in response.text


def test_a_source_that_has_nothing_says_so_with_back_to_the_search(tmp_path):
    response = look(make_client(FakeTracker(), tmp_path), "movie", "1")

    html = without_icons(response.text)
    assert response.status_code == 404 and back_bar(html) == SEARCH.replace("&", "&amp;")
    assert error_markup("TMDb больше не знает этот тайтл. Поищите заново") in html
    assert '<a class="button-link secondary" href="/search?kind=movie&amp;q=%D0%B4%D1%8E%D0%BD%D0%B0">Назад к поиску</a>' in html
    assert "Добавить в список" not in html


def test_a_source_that_failed_names_itself(tmp_path):
    try:
        raise SourceFailed("tmdb_movie") from ConnectionError("down")
    except SourceFailed as exc:
        failed = exc

    html = without_icons(look(make_client(FakeTracker(error=failed), tmp_path)).text)

    assert error_markup("Не удалось связаться с TMDb. Попробуйте чуть позже") in html and "Назад к поиску" in html


def test_games_not_connected_are_a_hint_not_an_error(tmp_path):
    html = look(make_client(FakeTracker(error=SourceNotConfigured("igdb")), tmp_path), "game", "7001").text

    assert "<p>Игры не подключены: в файле настроек запуска (.env) нет ключей IGDB" in html
    assert 'role="alert"' not in html and "Назад к поиску" in html


def test_the_add_from_the_look_goes_back_to_the_search_with_the_notice(tmp_path):
    tracker = FakeTracker()
    client = make_client(tracker, tmp_path)

    response = client.post("/titles", data={"kind": "movie", "external_id": "438631", "q": "дюна", "from": "preview"})

    assert response.status_code == 303 and response.headers["location"] == SEARCH
    assert tracker.adds == [(TitleKind.MOVIE, "438631")]
    assert notice_text(client.get(SEARCH).text) == "Добавлено в список: «Дюна»"


def test_an_add_from_the_look_that_fails_goes_back_to_the_look_with_the_notice(tmp_path):
    client = make_client(FakeTracker(add_error=TitleNotFound("tmdb_movie:438631")), tmp_path)

    response = client.post("/titles", data={"kind": "movie", "external_id": "438631", "q": "дюна", "from": "preview"})

    assert response.status_code == 303
    assert response.headers["location"] == "/search/preview?kind=movie&id=438631&q=%D0%B4%D1%8E%D0%BD%D0%B0"
    assert notice_text(look(client).text) == "TMDb больше не знает этот тайтл. Поищите заново"


# --- opened from a card (spec 9.2e · 1, 7.1) ---------------------------------------------------------------------------

FROM_CARD = "/search/preview?kind=movie&id=438631&card=9"
SENT = {"kind": "movie", "external_id": "438631", "from": "preview", "card": "9"}


def test_the_look_opened_from_a_card_leads_back_to_it_by_its_name(tmp_path):
    html = without_icons(make_client(FakeTracker(), tmp_path).get(FROM_CARD).text)

    assert back_bar(html) == "/titles/9" and "<span>Дюна: &lt;Часть&gt; вторая</span></a>" in html
    assert menu_item(html, "/list") == ("Список", True) and menu_item(html, "/search") == ("Поиск", False)
    assert {name: hidden(html, name) for name in ("kind", "external_id", "from", "card", "q", "inbox")} == {
        **SENT, "q": None, "inbox": None,
    }


@pytest.mark.parametrize("card", ["77", "x", "", "9" * 40, str(BROKEN)])
def test_a_card_that_is_not_there_leaves_the_look_as_it_was(tmp_path, card):
    html = without_icons(make_client(FakeTracker(), tmp_path).get(f"/search/preview?kind=movie&id=438631&card={card}").text)

    assert back_bar(html) == "/search?kind=movie" and "<span>Поиск</span>" in html and hidden(html, "card") is None


@pytest.mark.parametrize("beside, address, card", [
    ("&q=dune", "/search?kind=movie&amp;q=dune&amp;card=9", "9"),  # the search itself was opened from the card (7.3)
    ("&inbox=4", "/search?kind=movie&amp;inbox=4", None),
])
def test_a_search_or_an_item_beside_the_card_is_where_the_look_comes_back_to(tmp_path, beside, address, card):
    html = without_icons(make_client(FakeTracker(), tmp_path).get(FROM_CARD + beside).text)

    assert back_bar(html) == address and hidden(html, "card") == card


@pytest.mark.parametrize("created, text", [(True, "Добавлено в список: «Дюна»"), (False, "Этот тайтл уже в списке")])
def test_the_add_from_such_a_look_goes_back_to_the_card_with_the_notice(tmp_path, created, text):
    tracker = FakeTracker()
    tracker.created = created
    client = make_client(tracker, tmp_path)

    response = client.post("/titles", data=SENT)

    assert response.status_code == 303 and response.headers["location"] == "/titles/9"
    assert tracker.adds == [(TitleKind.MOVIE, "438631")] and notice_text(client.get("/search").text) == text


def test_a_failed_add_from_such_a_look_goes_back_to_it_with_the_card(tmp_path):
    client = make_client(FakeTracker(add_error=TitleNotFound("tmdb_movie:438631")), tmp_path)

    response = client.post("/titles", data=SENT)

    assert response.status_code == 303 and response.headers["location"] == FROM_CARD
    again = client.get(FROM_CARD).text
    assert notice_text(again) == "TMDb больше не знает этот тайтл. Поищите заново" and back_bar(without_icons(again)) == "/titles/9"


def test_an_add_whose_card_was_deleted_meanwhile_goes_to_the_search(tmp_path):
    response = make_client(FakeTracker(), tmp_path).post("/titles", data={**SENT, "card": "77"})

    assert response.status_code == 303 and response.headers["location"] == "/search?kind=movie"


def test_the_failures_of_such_a_look_have_the_button_back_to_the_card(tmp_path):
    button = '<a class="button-link secondary" href="/titles/9">Назад в карточку</a>'

    nothing = make_client(FakeTracker(), tmp_path).get("/search/preview?kind=movie&id=1&card=9")
    failed = make_client(FakeTracker(error=SourceFailed("tmdb_movie")), tmp_path).get(FROM_CARD)
    bad = make_client(FakeTracker(), tmp_path).get("/search/preview?kind=movie&id=abc&card=9")

    assert (nothing.status_code, failed.status_code, bad.status_code) == (404, 200, 404)
    assert button in nothing.text and button in failed.text and button in bad.text
    assert back_bar(without_icons(nothing.text)) == back_bar(without_icons(failed.text)) == "/titles/9"


@pytest.mark.parametrize("card, address", [("9", "/titles/5?card=9"), ("77", "/titles/5")])
def test_a_title_of_the_list_is_its_card_with_the_way_back(tmp_path, card, address):
    tracker = FakeTracker(known={(TitleKind.MOVIE, "438631"): 5})

    response = make_client(tracker, tmp_path).get(f"/search/preview?kind=movie&id=438631&card={card}")

    assert response.status_code == 303 and response.headers["location"] == address and tracker.looked == []


def test_the_source_link_is_built_from_a_source_ref_for_the_card_and_the_look_alike():
    from app.web.card_blocks import SourceLink, source_link

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(web=SimpleNamespace(shikimori_site=None))))

    assert source_link(request, SourceRef("tmdb_tv", "90228")) == SourceLink(
        "Открыть в TMDb", "https://www.themoviedb.org/tv/90228"
    )
    assert source_link(request, SourceRef("igdb", "7001", IGDB_URL)) == SourceLink("Открыть в IGDB", IGDB_URL)
    assert source_link(request, SourceRef("igdb", "7001", "https://evil.example/")) is None
    assert source_link(request, SourceRef("shikimori", "40748")) is None  # the site unknown
    assert source_link(request, None) is None
