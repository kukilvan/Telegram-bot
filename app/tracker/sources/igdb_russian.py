"""What IGDB says about Russian in a game (pure): the languages of its answer become a `russian.Support` or «no data».

Spec 5.5 of stage 9.1b: Russian is language 22 of `language_supports`, its text the support types 2 (subtitles) and 3
(interface), its voice type 1 (audio). A list of languages without Russian says «no Russian», no list says nothing."""

from typing import Any

from app.tracker.russian import Support

RUSSIAN_LANGUAGE = 22  # `language` of IGDB: Russian (`ru-RU`)
_VOICE_TYPES = {1}  # `language_support_type`: 1 audio
_TEXT_TYPES = {2, 3}  # 2 subtitles, 3 interface


def russian_support(raw: dict[str, Any]) -> Support | None:
    """What `language_supports` says about Russian (soft: an answer of a service): None — IGDB lists no languages; a
    list without Russian — both no."""
    entries = raw.get("language_supports")
    if not isinstance(entries, list) or not entries:
        return None
    types = {
        entry.get("language_support_type") for entry in entries
        if isinstance(entry, dict) and entry.get("language") == RUSSIAN_LANGUAGE
    }
    return Support(text=bool(types & _TEXT_TYPES), voice=bool(types & _VOICE_TYPES))
