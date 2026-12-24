"""Steam adapter for the wishlist: the link of a profile the owner pastes, the number on its page, and the answers about its wishlist.

The network client (`SteamProvider`) is passed in. Every answer is read strictly (spec 3 of stage 6.6): what cannot be
read is a `SteamError`, never «the wishlist is empty», so a spoiled answer changes nothing. No message of an error names
the profile."""

import re
from datetime import datetime, timezone
from typing import Any, NamedTuple

from app.providers.steam import SteamError, SteamProvider

_NUMBER = r"[0-9]{17}"
_NAME = r"[A-Za-z0-9_-]{2,32}"
_REST = r"(?:[/?#].*)?"  # what follows the name or the number is not looked at
_SITE = r"(?:https?://)?(?:www\.)?"
_FLAGS = re.IGNORECASE | re.ASCII | re.DOTALL
_BARE = re.compile(_NUMBER)
_LINKS = (
    re.compile(rf"{_SITE}steamcommunity\.com/(profiles|id)/([^/?#]+){_REST}", _FLAGS),
    re.compile(rf"{_SITE}store\.steampowered\.com/wishlist/(profiles|id)/([^/?#]+){_REST}", _FLAGS),
)
_PARTS = {"profiles": re.compile(_NUMBER), "id": re.compile(_NAME)}
_PAGE_NUMBER = re.compile(rf"<steamID64>\s*({_NUMBER})\s*</steamID64>")
_PAGE_ERROR = "<error>"


class Wish(NamedTuple):
    """A game of the wishlist."""

    appid: str
    wished_at: datetime | None  # when it was put there, naive UTC; None: Steam did not say


def profile_path(text: str) -> str | None:
    """The address of a profile on steamcommunity.com, `profiles/<number>` or `id/<name>`, from what the owner typed: a
    link in one of the forms of spec 3.1 or the 17 digits alone; None for anything else. Made of the number or the name
    only, never of the text."""
    text = text.strip()
    if _BARE.fullmatch(text):
        return f"profiles/{text}"
    for link in _LINKS:
        if (found := link.fullmatch(text)) is not None:
            form, value = found.group(1).lower(), found.group(2)
            return f"{form}/{value}" if _PARTS[form].fullmatch(value) else None
    return None


def profile_number(page: str) -> str | None:
    """The number of the profile on its page (`?xml=1`); None: the page says there is no such profile. By a pattern, not
    by an XML parser: the page is outside text."""
    if (found := _PAGE_NUMBER.search(page)) is not None:
        return found.group(1)
    if _PAGE_ERROR in page:
        return None
    raise SteamError("the page of a Steam profile has neither a number nor an error")


def read_items(answer: Any) -> tuple[Wish, ...]:
    """The games in the answer of `GetWishlist`, each number once; none when it has no `items` (empty or hidden: the
    count tells)."""
    items = _response(answer, "GetWishlist").get("items", [])
    if not isinstance(items, list):
        raise SteamError("Steam GetWishlist answered with items that are no list")
    wishes: dict[str, Wish] = {}
    for item in items:
        number = item.get("appid") if isinstance(item, dict) else None
        if type(number) is not int or number <= 0:  # `True` is an int too
            raise SteamError("Steam GetWishlist answered with a game without a number")
        wishes.setdefault(str(number), Wish(str(number), _moment(item.get("date_added"))))
    return tuple(wishes.values())


def read_count(answer: Any) -> int | None:
    """The number in the answer of `GetWishlistItemCount`; None: there is none, Steam does not show the wishlist."""
    response = _response(answer, "GetWishlistItemCount")
    if "count" not in response:
        return None
    count = response["count"]
    if type(count) is not int or count < 0:
        raise SteamError("Steam GetWishlistItemCount answered with a count that is no number")
    return count


def _response(answer: Any, what: str) -> dict[str, Any]:
    response = answer.get("response") if isinstance(answer, dict) else None
    if not isinstance(response, dict):
        raise SteamError(f"Steam {what} answered with no response")
    return response


def _moment(value: Any) -> datetime | None:
    if type(value) is not int or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value, timezone.utc).replace(tzinfo=None)
    except (OverflowError, OSError, ValueError):  # no such date
        return None


class SteamWishlistSource:
    """The wishlist of a profile, on top of a `SteamProvider`-like client. A failure is `SteamError`."""

    def __init__(self, steam: SteamProvider) -> None:
        self._steam = steam

    async def profile(self, path: str) -> str | None:
        """The number of the profile at `path` (`profile_path`); None: there is no such profile."""
        return profile_number(await self._steam.profile_page(path))

    async def wishlist(self, profile: str) -> tuple[Wish, ...] | None:
        """The games of the wishlist, none when it is empty; None: Steam does not show it. An answer without games does
        not tell the two apart, so the count is asked then; games counted but not given are a failure."""
        if wishes := read_items(await self._steam.wishlist(profile)):
            return wishes
        count = read_count(await self._steam.wishlist_count(profile))
        if count:
            raise SteamError(f"Steam counts {count} games in the wishlist and gives none")
        return None if count is None else ()
