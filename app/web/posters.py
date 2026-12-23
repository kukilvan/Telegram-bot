"""Posters for the browser: the address of a picture (a small poster of Shikimori comes from our own app) and the sites
the page may load pictures from (`img-src`).

The address of a picture of TMDb and IGDB, and that of the full-screen poster, is made by `app.tracker.posters`, shared
with the bot: the browser takes those straight from the sites. The bot never uses the addresses made here: Telegram
loads the posters itself and cannot sign in to the app (ADR 0025)."""

import ipaddress
import re
from urllib.parse import urlsplit

from app.tracker.core import (
    CARD_SIZE, IGDB_IMAGE_SITE, LIST_SIZE, TMDB_IMAGE_SITE, PosterSize, poster_url, shikimori_site, shikimori_subdomain,
)

# the widths a poster of Shikimori is shrunk to: 36 points of a phone with 3 dots each, and what TMDb gives for a card
WIDTHS = {"w108": 108, "w342": 342}
_WIDTH_OF = {LIST_SIZE: "w108", CARD_SIZE: "w342"}
_ENTRY = re.compile(r"[0-9]{1,12}")
_FILE = re.compile(r"[A-Za-z0-9_-]{1,100}\.(?:jpeg|jpg|png|webp)")
_POSTER_PATH = "/uploads/poster/animes/"


def picture_address(stored: str | None, size: PosterSize, site: str | None, *, small: bool) -> str | None:
    """The address of a picture for a page: `poster_url` of the core, but a poster of Shikimori in a row or on a card is
    `/poster/<width>/<entry>/<file>` of our own app (`small_posters`). `small` — whether the app can load them; the
    full size, a subdomain, another path or a query stay at the site."""
    width = _WIDTH_OF.get(size)
    if small and site and width and (found := _shikimori_poster((stored or "").strip())):
        return f"/poster/{width}/{found[0]}/{found[1]}"
    return poster_url(stored, size, site)


def is_poster(entry: str, file: str) -> bool:
    """Whether the two name a poster of an anime at Shikimori: the number of the entry and the name of the file."""
    return bool(_ENTRY.fullmatch(entry) and _FILE.fullmatch(file))


def _shikimori_poster(address: str) -> tuple[str, str] | None:
    """The entry and the file of `https://shikimori.<zone>/uploads/poster/animes/<entry>/<file>`; None: anything else."""
    if not address.startswith("https://") or shikimori_subdomain(address) != []:
        return None
    parts = urlsplit(address)
    entry, _, file = parts.path.removeprefix(_POSTER_PATH).partition("/")
    whole = parts.path.startswith(_POSTER_PATH) and not parts.query and not parts.fragment
    return (entry, file) if whole and is_poster(entry, file) else None


def image_sources(shikimori_base_url: str) -> tuple[str, ...]:
    """The sites pictures may be loaded from, for `img-src`: TMDb, IGDB, and Shikimori with its subdomains (the address
    is the start of SHIKIMORI_BASE_URL). A base address that is not an `https` site gives only TMDb and IGDB."""
    return (TMDB_IMAGE_SITE, IGDB_IMAGE_SITE, *_site_with_subdomains(shikimori_base_url))


def _site_with_subdomains(address: str) -> tuple[str, ...]:
    site = shikimori_site(address)
    if site is None:
        return ()
    try:
        ipaddress.ip_address(urlsplit(site).hostname or "")
    except ValueError:
        return (site, site.replace("https://", "https://*.", 1))
    return (site,)  # an address of numbers has no subdomains
