"""Steam client: prices, languages and texts of games (`GetItems`), the name and description of one app (`appdetails`), the wishlist, the library and the page of a profile.

Public endpoints; only the library needs a key.
- Store items: GET https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?input_json=… — the purchase options
  of up to 100 apps in one request (spec 3.1 of part 6.2), or their supported languages (`languages=True`, spec 5.5 of
  stage 9.1b), or their names and descriptions (`basic=True`, spec 4.2 of stage 6.6); a failure raises `SteamError`, so «Steam is down» is never mistaken for «no price» or «no languages».
- App details: GET /api/appdetails?appids={appid}&l=russian&filters=basic (or `l=english`) — only a help when a game is added.
- The wishlist (ADR 0023: only read, no sign-in): GET …/IWishlistService/GetWishlist/v1/ and GetWishlistItemCount/v1/ by
  the number of a profile, and the page of a profile, GET https://steamcommunity.com/<path>/?xml=1, which tells its
  number (spec 3 of stage 6.6). A failure raises `SteamError`; its text never names the profile.
- The library (ADR 0026): GET …/IPlayerService/GetOwnedGames/v1/ by the number of a profile, with the owner's Web API key
  in the header `x-webapi-key` and never in the address, which `httpx` logs. No other request carries the key. A refused
  key is `SteamKeyRefused`.

What an answer means is the adapter's business (`app/tracker/sources/steam_*.py`).
"""

import json
import logging
import re
from collections.abc import Sequence
from typing import Any

import httpx

logger = logging.getLogger(__name__)

PROFILE_HOSTS = frozenset({"steamcommunity.com", "www.steamcommunity.com"})  # the page of a profile is read nowhere else
MAX_REDIRECTS = 5
_SENDABLE_KEY = re.compile(r"[!-~]+")  # what a header can carry; whether it is a key is for Steam to say
MAX_ITEMS = 100  # apps in one `GetItems` request; more is several requests, made by the caller


class SteamError(RuntimeError):
    """Steam could not answer. `status` is the HTTP status of a 429 or a 5xx, `cause` the network exception (a timeout,
    no connection) or the reason the answer could not be read: `failures.reason_of` sorts the reason by them. Any other
    status (400, 403…) is neither, so the reason is «unknown»: Steam has no key to check."""

    def __init__(self, message: str, status: int | None = None, cause: BaseException | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.cause = cause


class SteamKeyRefused(SteamError):
    """Steam does not take the owner's Web API key, or it is no key at all."""


class SteamProvider:
    """Steam Store API client; `key` — the owner's Web API key, for the library alone."""

    BASE_URL = "https://store.steampowered.com"
    ITEMS_URL = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
    WISHLIST_URL = "https://api.steampowered.com/IWishlistService/GetWishlist/v1/"
    WISHLIST_COUNT_URL = "https://api.steampowered.com/IWishlistService/GetWishlistItemCount/v1/"
    LIBRARY_URL = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
    COMMUNITY_URL = "https://steamcommunity.com"

    def __init__(self, key: str = "") -> None:
        self._key = key
        self._client = httpx.AsyncClient(timeout=15.0)
        self.call_count = 0

    @property
    def has_key(self) -> bool:
        return bool(self._key)

    async def store_items(
        self, appids: Sequence[str], country: str, *, language: str = "russian", languages: bool = False,
        basic: bool = False,
    ) -> list[dict[str, Any]]:
        """The `store_items` of `GetItems` for the apps `appids` (numbers of digits) in the store of `country`, in
        `language` (Russian), with every purchase option — or, with `languages`, with their supported languages only,
        or, with `basic`, with the name and the short description only: as Steam sent them, one request, no repeats. No
        apps — no request."""
        if len(appids) > MAX_ITEMS:
            raise ValueError(f"at most {MAX_ITEMS} apps in one GetItems request, not {len(appids)}")
        if not appids:
            return []
        if languages:
            data = {"include_supported_languages": True}
        else:
            data = {"include_basic_info": True} if basic else {"include_all_purchase_options": True}
        query = {
            "ids": [{"appid": int(appid)} for appid in appids],
            "context": {"language": language, "country_code": country.upper()},
            "data_request": data,
        }
        resp = await self._ask(self.ITEMS_URL, {"input_json": json.dumps(query)}, "GetItems")
        try:
            items = resp.json()["response"]["store_items"]
        except (ValueError, KeyError, TypeError) as exc:
            raise SteamError(f"Steam GetItems answered with no store_items: {type(exc).__name__}", cause=exc) from exc
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise SteamError("Steam GetItems answered with store_items that are no list of records")
        return items

    async def wishlist(self, profile: str) -> Any:
        """The answer of `GetWishlist` for the number of a profile, as Steam sent it."""
        return await self._ask_json(self.WISHLIST_URL, {"steamid": profile}, "GetWishlist")

    async def wishlist_count(self, profile: str) -> Any:
        """The answer of `GetWishlistItemCount` for the number of a profile, as Steam sent it."""
        return await self._ask_json(self.WISHLIST_COUNT_URL, {"steamid": profile}, "GetWishlistItemCount")

    async def owned_games(self, profile: str) -> Any:
        """The answer of `GetOwnedGames` for the number of a profile, as Steam sent it: without the free games, which
        nobody buys. `SteamKeyRefused`: Steam does not take the key."""
        if not _SENDABLE_KEY.fullmatch(self._key):  # a Russian letter typed into it: no header can carry it
            raise SteamKeyRefused("the Steam key cannot be sent: it is empty or has characters no key has")
        return await self._ask_json(self.LIBRARY_URL, {"steamid": profile}, "GetOwnedGames", key=self._key)

    async def profile_page(self, path: str) -> str:
        """The page of the profile at `path` (`profiles/<number>` or `id/<name>`) as XML text. Redirects are followed
        within steamcommunity.com only: one that leads elsewhere is a failure and is not asked."""
        url = httpx.URL(f"{self.COMMUNITY_URL}/{path}/", params={"xml": "1"})
        for _ in range(MAX_REDIRECTS + 1):
            resp = await self._ask(url, None, "profile page", redirects=True)
            if not resp.is_redirect:
                return resp.text
            try:
                url = url.join(resp.headers.get("location", ""))
            except httpx.InvalidURL as exc:
                raise SteamError("Steam profile page redirects to no address", cause=exc) from exc
            if url.scheme != "https" or url.host not in PROFILE_HOSTS:
                raise SteamError("Steam profile page redirects to another site")
        raise SteamError("Steam profile page redirects too many times")

    async def _ask_json(self, url: str, params: dict[str, str], what: str, *, key: str = "") -> Any:
        resp = await self._ask(url, params, what, key=key)
        try:
            return resp.json()
        except ValueError as exc:
            raise SteamError(f"Steam {what} answered with no JSON", cause=exc) from exc

    async def _ask(
        self, url: str | httpx.URL, params: dict[str, str] | None, what: str, *, redirects: bool = False, key: str = "",
    ) -> httpx.Response:
        """One request, with `key` in its header when there is one; anything but a `200` (or, with `redirects`, a
        redirect) raises `SteamError` naming `what`, a 401 or a 403 to a key — `SteamKeyRefused`."""
        try:
            self.call_count += 1
            resp = await self._client.get(url, params=params, headers={"x-webapi-key": key} if key else None)
        except httpx.HTTPError as exc:
            raise SteamError(f"Steam {what} failed: {type(exc).__name__}", cause=exc) from exc
        if resp.status_code == 429 or resp.status_code >= 500:
            raise SteamError(f"Steam {what} failed (HTTP {resp.status_code})", resp.status_code)
        if key and resp.status_code in (401, 403):
            raise SteamKeyRefused(f"Steam {what} refused the key (HTTP {resp.status_code})")
        if resp.status_code != 200 and not (redirects and resp.is_redirect):
            raise SteamError(f"Steam {what} failed (HTTP {resp.status_code})")
        return resp

    async def app_details(self, appid: str, language: str = "russian") -> dict[str, Any] | None:
        """The basic details of an app in `language` (`name`, `short_description`…), as Steam names the product.

        Only a help when a game is added: a failure, a timeout or `success: false` (no such app) is None and an `info`
        line in the log, and the game is added by what IGDB knows."""
        try:
            self.call_count += 1
            resp = await self._client.get(
                f"{self.BASE_URL}/api/appdetails",
                params={"appids": appid, "l": language, "filters": "basic"},
            )
            resp.raise_for_status()
            entry = resp.json().get(str(appid)) or {}
            details = entry.get("data")
            if not entry.get("success") or not isinstance(details, dict):
                logger.info("Steam has no app %s", appid)
                return None
            return details
        except Exception as e:  # whatever goes wrong, the game is added without Steam
            logger.info("Steam appdetails failed for %s: %s", appid, type(e).__name__)
            return None

    async def close(self):
        """Close the HTTP client."""
        await self._client.aclose()
