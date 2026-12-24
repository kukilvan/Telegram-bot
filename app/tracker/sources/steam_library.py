"""Steam adapter for the library: the games of the owner's account in the answer of `GetOwnedGames`, read strictly.

The network client (`SteamProvider`) is passed in with the owner's key (ADR 0026). An answer that cannot be read is a
`SteamError`, never «the library is empty», so a spoiled answer changes nothing (spec 4.1 of stage 6.7)."""

from typing import Any

from app.providers.steam import SteamError, SteamProvider


def read_library(answer: Any) -> frozenset[str] | None:
    """The Steam numbers of the games in the answer of `GetOwnedGames`, none when the library is empty; None: Steam does
    not show it."""
    response = answer.get("response") if isinstance(answer, dict) else None
    if not isinstance(response, dict):
        raise SteamError("Steam GetOwnedGames answered with no response")
    if "games" not in response and "game_count" not in response:
        return None
    games = response.get("games", [])
    if not isinstance(games, list):
        raise SteamError("Steam GetOwnedGames answered with games that are no list")
    if not games:
        count = response.get("game_count")
        if type(count) is not int or count != 0:  # `False` is an int too
            raise SteamError("Steam GetOwnedGames answered with no games and does not say the library is empty")
    numbers = [game.get("appid") if isinstance(game, dict) else None for game in games]
    if any(type(number) is not int or number <= 0 for number in numbers):
        raise SteamError("Steam GetOwnedGames answered with a game without a number")
    return frozenset(map(str, numbers))


class SteamLibrarySource:
    """The library of a profile, on top of a `SteamProvider`-like client. A failure is `SteamError`, a key Steam does not
    take — `SteamKeyRefused`."""

    def __init__(self, steam: SteamProvider) -> None:
        self._steam = steam

    @property
    def enabled(self) -> bool:
        """Whether there is a key; without one Steam is not asked."""
        return self._steam.has_key

    async def library(self, profile: str) -> frozenset[str] | None:
        """The Steam numbers of the games of the library; None: Steam does not show it."""
        return read_library(await self._steam.owned_games(profile))
