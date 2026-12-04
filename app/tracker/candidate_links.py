"""The links of sources an inbox item carries, read into typed values (pure).

Links of Steam, the Meta store, TMDb, Shikimori and IMDb point at a record of a source (`source_links`); a jut.su or
jutsu.ru link and a link of the Meta store with a slug also hide a name in the address (`link_slugs`), which the rules of
`candidates` weigh. Nothing is looked up here: that is the work of `offers`.
"""

import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from app.tracker.models import TitleKind

MAX_LINKS = 3  # links of sources an item reads
URL = re.compile(r"https?://\S+|\b(?:www\.)?(?:t\.me|jut\.su|jutsu\.ru)/\S+", re.I)  # an address written in a text


@dataclass(frozen=True)
class SourceLink:
    """A link of a source read into what it points at: `source` is `steam`, `meta` (the Meta store), `tmdb_movie`,
    `tmdb_tv`, `shikimori` or `imdb`; `ref` the number (`tt…` for IMDb); `kind` the kind of title it gives (`None` for
    IMDb, whose lookup finds out); `prefix` the letter before a Shikimori number, if any; `slug` the name a Meta store
    address hides («asgards wrath 2»), searched when IGDB does not know the number (5.6 of 9.2b, KI-94)."""

    source: str
    ref: str
    kind: TitleKind | None
    prefix: str = ""
    slug: str = field(default="", compare=False)


def _addresses(text: str, links: tuple[str, ...]) -> list[str]:
    """The addresses of an item: the entities first (in order of appearance), then the URLs left in the text."""
    found = [address.strip().rstrip(").,;") for address in [*links, *URL.findall(text)]]
    return list(dict.fromkeys(address for address in found if address))


def _host_and_path(address: str) -> tuple[str, str]:
    """The host without `www.` in lower case and the path of an address; `("", "")` for one that cannot be read."""
    try:
        parts = urlsplit(address if "://" in address else f"https://{address}")
        host = parts.hostname or ""
    except ValueError:
        return "", ""
    return host.removeprefix("www."), parts.path


_NUMBER = r"(\d+)(?:-[^/]*)?(?:/|$)"
_TMDB_PREFIX = r"^/(?:[a-z]{2}(?:-[a-z]{2})?/)?"
_STEAM_HOST, _TMDB_HOST, _SHIKIMORI_HOST, _IMDB_HOST = (
    re.compile(host) for host in (r"store\.steampowered\.com", r"themoviedb\.org", r"shikimori\.[a-z]+", r"imdb\.com")
)
_STEAM_APP = re.compile(r"^/app/(\d+)", re.I)
_META_HOST = re.compile(r"(?:meta|oculus)\.com")
# «/experiences/<number>», with a slug or the word of an old store before the number and a language before it all; the
# search of the store, its front page and short share links are ordinary links (spec 7.1 of stage 6.5)
_META_APP = re.compile(r"^/(?:[a-z]{2}[-_][a-z]{2}/)?experiences/(?:(?!search/)[^/]+/)?(\d{6,})(?:/|$)", re.I)
_META_SLUG = re.compile(r"^/(?:[a-z]{2}[-_][a-z]{2}/)?experiences/(?!search/)([A-Za-z0-9][A-Za-z0-9_-]*)/\d{6,}(?:/|$)", re.I)
_META_STORE_WORDS = frozenset({"app", "quest", "rift", "go", "gear-vr"})  # what stands in place of a slug: no name
_JUT_PATH = re.compile(r"^/([A-Za-z0-9][A-Za-z0-9_-]*)")
_TMDB_MOVIE = re.compile(rf"{_TMDB_PREFIX}movie/{_NUMBER}", re.I)
_TMDB_TV = re.compile(rf"{_TMDB_PREFIX}tv/{_NUMBER}", re.I)
_SHIKIMORI_ANIME = re.compile(r"^/animes/([a-z]?\d+)(?:-[^/]*)?(?:/|$)", re.I)
_IMDB_TITLE = re.compile(r"^/(?:[a-z]{2}/)?title/(tt\d+)", re.I)
_GAME, _MOVIE, _SERIES, _ANIME = TitleKind.GAME, TitleKind.MOVIE, TitleKind.SERIES, TitleKind.ANIME
STEAM, META, IMDB = "steam", "meta", "imdb"  # the sources of links that are looked up in their own way (`offers`)
_LINK_RULES = (  # host, path, source, kind
    (_STEAM_HOST, _STEAM_APP, STEAM, _GAME),
    (_META_HOST, _META_APP, META, _GAME),
    (_TMDB_HOST, _TMDB_MOVIE, "tmdb_movie", _MOVIE),
    (_TMDB_HOST, _TMDB_TV, "tmdb_tv", _SERIES),
    (_SHIKIMORI_HOST, _SHIKIMORI_ANIME, "shikimori", _ANIME),
    (_IMDB_HOST, _IMDB_TITLE, IMDB, None),
)


def source_links(text: str, links: tuple[str, ...] = ()) -> tuple[SourceLink, ...]:
    """The first `MAX_LINKS` links of sources of an item (its text and the addresses of its entities), in order of
    appearance, each once. Host match ignores `www.`, the scheme and the case; looking them up is not done here."""
    found: dict[tuple[str, str], SourceLink] = {}
    for address in _addresses(text, links):
        host, path = _host_and_path(address)
        for host_rule, path_rule, source, kind in _LINK_RULES:
            match = host_rule.fullmatch(host) and path_rule.search(path)
            if not match:
                continue
            ref, prefix = match.group(1), ""
            if source == "shikimori":
                prefix, ref = re.match(r"([a-z]?)(\d+)", ref, re.I).groups()
            slug = (_slug(address) or "") if source == META else ""
            found.setdefault((source, ref), SourceLink(source, ref, kind, prefix.lower(), _spaced(slug)))
            break
    return tuple(found.values())[:MAX_LINKS]


def _slug(address: str) -> str | None:
    """The slug of an address that hides a name: a jut.su / jutsu.ru page, a page of the Meta store with a slug."""
    host, path = _host_and_path(address)
    if host in ("jut.su", "jutsu.ru"):
        match = _JUT_PATH.match(path)
        return match.group(1) if match else None
    match = _META_HOST.fullmatch(host) and _META_SLUG.search(path)
    return match.group(1) if match and match.group(1).lower() not in _META_STORE_WORDS else None


def link_slugs(text: str, links: tuple[str, ...] = ()) -> list[str]:
    """The names hidden in the links of an item, in order of appearance: `kikansha-no-mahou` of jut.su is «kikansha no
    mahou», `asgards-wrath-2` of the Meta store «asgards wrath 2» (KI-94). A name may come twice (two sites)."""
    found = (_slug(address) for address in _addresses(text, links))
    return [_spaced(slug) for slug in found if slug]


def _spaced(slug: str) -> str:
    return slug.replace("-", " ").replace("_", " ")
