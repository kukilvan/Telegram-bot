"""Franchises as the first version of the bot counted them (pure): the seasons of a franchise by their names, the current one, the summary.

Split from the client (`shikimori`), whose `build_franchise_summary` uses it. The tracker does not: it walks the chain of
the entries (`app/tracker/sources/shikimori_chain.py`).
"""

from dataclasses import dataclass
from datetime import datetime, timezone

SEASON_KINDS = {"tv", "ona"}
MIN_SEASON_DURATION = 15  # minutes; filters out chibi ONAs and short specials


@dataclass
class FranchiseSummary:
    """Summary of a Shikimori franchise."""
    franchise_key: str
    title_ru: str | None
    title_romaji: str | None
    seasons: list[dict]  # sorted TV/ONA seasons
    current: dict  # current season
    current_index: int  # 1-based
    total_seasons: int
    total_episodes_aired: int  # sum across all seasons


def _extract_base_title(items: list[dict]) -> str | None:
    """Extract base title from the first TV/ONA item (main series)."""
    for item in items:
        if item.get("kind") in SEASON_KINDS:
            name = item.get("name", "")
            if name:
                return name
    return None


def _name_matches_base(name: str, base_title: str) -> bool:
    """Check if a name matches the base title (for season filtering)."""
    if not name or not base_title:
        return False
    name_lower = name.lower().strip()
    base_lower = base_title.lower().strip()
    # Direct match or starts with base title
    if name_lower == base_lower:
        return True
    if name_lower.startswith(base_lower + ":") or name_lower.startswith(base_lower + " "):
        return True
    # Check for "Season N", "Part N", "2", "3" etc. at the end
    # e.g., "Jujutsu Kaisen Season 4", "Jujutsu Kaisen 2", "Jujutsu Kaisen Part 2"
    for suffix in [" season ", " season", " part ", " part", " 2", " 3", " 4", " 5"]:
        if name_lower.endswith(suffix) and name_lower[:-len(suffix)].strip() == base_lower.strip():
            return True
    return False


def get_seasons(items: list[dict]) -> list[dict]:
    """Filter and sort seasons from franchise items."""
    # First filter by kind and duration
    candidates = [
        a for a in items
        if a.get("kind") in SEASON_KINDS
        and (a.get("duration") or 24) >= MIN_SEASON_DURATION
    ]
    if not candidates:
        return list(items)
    
    # Extract base title from the first TV/ONA item (main series)
    base_title = _extract_base_title(candidates)
    
    # Filter by name matching base title (excludes crossovers, unrelated entries)
    if base_title:
        seasons = [a for a in candidates if _name_matches_base(a.get("name", ""), base_title)]
        if seasons:
            candidates = seasons
    
    far = datetime.max.replace(tzinfo=timezone.utc)
    return sorted(candidates, key=lambda a: _aired_date(a) or far)


def pick_current_season(items: list[dict]) -> dict | None:
    """Pick the current/latest season from a franchise list."""
    seasons = get_seasons(items)
    if not seasons:
        return None
    ongoing = [a for a in seasons if a.get("status") == "ongoing"]
    if ongoing:
        return max(ongoing, key=lambda a: _aired_date(a) or datetime.min.replace(tzinfo=timezone.utc))
    anons = [a for a in seasons if a.get("status") == "anons"]
    if anons:
        return min(anons, key=lambda a: _aired_date(a) or datetime.max.replace(tzinfo=timezone.utc))
    return max(seasons, key=lambda a: _aired_date(a) or datetime.min.replace(tzinfo=timezone.utc))


def get_total_seasons(items: list[dict]) -> int:
    """Count total TV/ONA seasons in a franchise."""
    return len(get_seasons(items))


def _aired_date(item: dict) -> datetime | None:
    """Extract aired date from Shikimori anime item."""
    aired_on = item.get("airedOn")
    if aired_on and isinstance(aired_on, dict):
        date_str = aired_on.get("date")
        if date_str:
            try:
                return datetime.fromisoformat(str(date_str)).replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                pass
    next_ep = item.get("nextEpisodeAt")
    if next_ep:
        try:
            # Handle both ISO string and timestamp
            if isinstance(next_ep, str):
                return datetime.fromisoformat(next_ep).replace(tzinfo=timezone.utc)
            return datetime.fromtimestamp(int(next_ep), tz=timezone.utc)
        except (ValueError, TypeError, OSError):
            pass
    return None
