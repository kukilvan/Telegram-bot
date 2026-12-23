"""The outside links and the script that closes their pages in the app from the icon (ticket 9.2e.05, spec 2, ADR 0024).

The suite has no browser: what the script does on the phone is checked by hand."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "app" / "web"


def test_every_link_to_a_new_tab_carries_the_mark_and_nothing_else_does():
    links = 0
    for path in sorted((WEB / "templates").glob("*.html")):
        text = path.read_text(encoding="utf-8")
        marked = len(re.findall(r'target="_blank" rel="noopener" data-outside(?:="app")?(?=[\s>{])', text))

        assert len(re.findall(r"(?<![-\w])target=", text)) == marked, path.name  # `hx-target` is not a target
        assert text.count("data-outside") == marked, path.name
        links += marked
    assert links >= 6  # the stores, ZoG, the page at the source (card and «Просмотр»), the post's picture and «Пост ↗»


def test_outside_js_works_in_the_app_from_the_icon_only_and_on_marked_links():
    text = (WEB / "static" / "outside.js").read_text(encoding="utf-8")

    assert 'matchMedia("(display-mode: standalone)")' in text and "navigator.standalone === true" in text
    assert 'closest("a[data-outside]")' in text
    assert re.findall(r'addEventListener\("(\w+)"', text) == ["click", "visibilitychange", "pageshow", "pointerdown"]
    assert "page.opener = null" in text  # the opened page gets no hold on ours, as with `noopener`


def test_the_pages_an_app_of_the_phone_takes_are_left_to_their_links():
    pages = {name: (WEB / "templates" / f"{name}.html").read_text(encoding="utf-8") for name in ("card_body", "store_link", "trailer_link")}
    item = (WEB / "templates" / "inbox_item.html").read_text(encoding="utf-8")
    text = (WEB / "static" / "outside.js").read_text(encoding="utf-8")

    # the stores, and YouTube behind «Трейлер» and «Обзоры»
    for name, address in (("store_link", "store.url"), ("trailer_link", "trailer"), ("card_body", "videos.reviews")):
        assert f'href="{{{{ {address} }}}}" target="_blank" rel="noopener" data-outside="app"' in pages[name], name
    assert item.count('data-outside="app"') == item.count("data-outside") == 2  # the posts of Telegram
    assert 'link.getAttribute("data-outside") === "app"' in text


def test_outside_js_asks_nothing_and_keeps_nothing():
    text = (WEB / "static" / "outside.js").read_text(encoding="utf-8")

    for forbidden in ("eval(", "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "new Image", "htmx",
                      "localStorage", "sessionStorage", "indexedDB", "document.cookie", "innerHTML", "textContent"):
        assert forbidden not in text, forbidden
