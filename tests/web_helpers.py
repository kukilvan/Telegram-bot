"""What the web tests share."""

import re
from collections.abc import Iterator


def without_icons(html: str) -> str:
    """The page without the drawings of the icons, so that a test can name a line exactly."""
    return re.sub(r"<svg\b.*?</svg>", "", html, flags=re.S)


def error_markup(text: str) -> str:
    """A red line of the app as `error_line` draws it, with the drawing of its icon taken out (`without_icons`)."""
    return f'<p class="error" role="alert"><span>{text}</span></p>'


def menu_item(html: str, address: str) -> tuple[str, bool]:
    """The name a screen reader reads for the item of the menu at `address` («Входящие (3)»: the badge itself is hidden
    from it) and whether it is the open one (`aria-current="page"`)."""
    found = re.search(rf'<a class="menu-item[^"]*" href="{re.escape(address)}"( aria-current="page")?>(.*?)</a>', html, re.S)
    assert found, address
    inner = re.sub(r'<span class="badge" aria-hidden="true">.*?</span>', "", without_icons(found.group(2)))
    return re.sub(r"<[^>]+>", "", inner).strip(), found.group(1) is not None


def badge(html: str) -> str | None:
    """The badge of «Входящие» as the eye sees it; None: there is none."""
    found = re.search(r'<span class="badge" aria-hidden="true">(.*?)</span>', html)
    return None if found is None else found.group(1)


NOTICE_ATTRIBUTES = (  # the notice's life (spec 3.5 of 9.2c · 1)
    'hx-get="/notice-seen" hx-trigger="load delay:5s, click from:document once, scroll from:window once" '
    'hx-swap="delete" hx-sync="this:drop"'
)


def notice_markup(text: str) -> str:
    """The notice as the macro `notice` draws it, with the drawing of its icon taken out (`without_icons`)."""
    return f'<p class="notice" role="status" {NOTICE_ATTRIBUTES}><span>{text}</span></p>'


def notice_text(html: str) -> str | None:
    """The words of the notice of a page or a fragment; None: it has none."""
    found = re.search(r'<p class="notice" role="status"[^>]*>.*?<span>(.*?)</span></p>', html, re.S)
    return None if found is None else found.group(1)


def all_routes(app) -> Iterator:
    """Every route of the app that has an address and methods, also those of the included routers (newer FastAPI keeps
    an included router as one entry of `app.routes` and not as its routes)."""
    stack = list(app.routes)
    while stack:
        route = stack.pop()
        inner = getattr(route, "original_router", None)
        if inner is not None:
            stack.extend(inner.routes)
        elif getattr(route, "methods", None):
            yield route


def card_status(html: str) -> str:
    """The word in the status pill of a card (spec 2.3 of 9.2c · 3), its drawing taken out."""
    found = re.search(r'<p class="status-pill status-[\w]+">.*?<span>([^<]+)</span></p>', html, re.S)
    assert found, "no status pill"
    return found.group(1)


def menu_buttons(html: str) -> list[str]:
    """The buttons of the menu «⋯» of a card that are buttons, not links («Удалить»)."""
    return re.findall(r'<button type="button" class="card-menu-item[^"]*"[^>]*>.*?<span>([^<]+)</span>', html, re.S)


def settings_section(html: str, key: str) -> str:
    """The markup of one section of Settings (spec 9.2c · 8, 2.2), its heading included."""
    start = html.index(f'<section class="card settings-section section-{key}">')
    return html[start:html.index("</section>", start)]
