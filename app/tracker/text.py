"""How the owner's text is compared: one function for the order «по названию», the search by name and the merging of
genres; and whether a season has a name of its own. Pure, no database."""

import re

_DEFAULT_SEASON_NAME = re.compile(r"(сезон|season)\s*\d+", re.IGNORECASE)  # as TMDb names a season, in either language


def key(text: str) -> str:
    """What makes two writings one: case does not matter and «ё» is «е». The code points then put digits first, Latin
    letters next, Cyrillic last. Spaces at the ends are not touched: whoever must ignore them (a genre, a search query)
    strips before."""
    return text.casefold().replace("ё", "е")


def by_name(name: str, number: int) -> tuple[str, int]:
    """The order «по названию» of the List: by `key`, titles of one name by their number. The sort key of a title."""
    return key(name), number


def own_season_name(name: str) -> str:
    """The name of a season when it is more than «Сезон N» («Магическая битва»); else empty."""
    own = name.strip()
    return "" if _DEFAULT_SEASON_NAME.fullmatch(own) else own
