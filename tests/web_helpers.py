"""What the web tests share."""

import re
from collections.abc import Iterator


def without_icons(html: str) -> str:
    """The page without the drawings of the icons, so that a test can name a line exactly."""
    return re.sub(r"<svg\b.*?</svg>", "", html, flags=re.S)


def error_markup(text: str) -> str:
    """A red line of the app as `error_line` draws it, with the drawing of its icon taken out (`without_icons`)."""
    return f'<p class="error" role="alert"><span>{text}</span></p>'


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
