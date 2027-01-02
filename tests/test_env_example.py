"""`.env.example` and `.env.example.ru` say the same in two languages (spec 3.4 of stage 8.3) and list every variable the
code reads and no other (KI-49): the fields of `Settings`, the names of
`docker-compose.yml` and the names `app/container_start.py` reads. A line may be commented out; the names are the
words before `=`."""

import re
from pathlib import Path

from app.config import Settings
from app.container_start import ID_NAMES

ROOT = Path(__file__).resolve().parent.parent
LINE = re.compile(r"^#? ?([A-Z][A-Z0-9_]*)=", re.MULTILINE)
INTERNAL = {"ALLOWED_TELEGRAM_USER_IDS_RAW"}  # the second spelling of a field: the owner writes the first


def listed(text: str) -> set[str]:
    return set(LINE.findall(text))


ENGLISH, RUSSIAN = ((ROOT / name).read_text(encoding="utf-8") for name in (".env.example", ".env.example.ru"))
REQUIRED = ["TELEGRAM_BOT_TOKEN", "ALLOWED_TELEGRAM_USER_IDS", "TMDB_API_KEY", "WEB_PASSWORD"]


def assignments(text: str) -> list[str]:
    """The lines «NAME=value», the commented-out ones too, in their order."""
    return [line for line in text.splitlines() if LINE.match(line)]


def test_the_two_files_have_the_same_names_order_and_values():
    assert assignments(ENGLISH) == assignments(RUSSIAN)
    shape = [["#" if line.startswith("# ") and not LINE.match(line) else line for line in text.splitlines()] for text in (ENGLISH, RUSSIAN)]
    assert shape[0] == shape[1]  # the same blocks with as many lines of words


def test_each_file_is_in_its_language_and_every_name_has_its_words_above():
    russian = re.compile("[А-Яа-яЁё]")
    assert not russian.search(ENGLISH)
    for text in (ENGLISH, RUSSIAN):
        lines = text.splitlines()
        for number, line in enumerate(lines):
            if LINE.match(line):
                above = lines[number - 1]
                assert above.startswith("# ") and not LINE.match(above), line
                assert text is ENGLISH or russian.search(above), line


def test_the_four_required_names_are_on_top_and_the_rest_is_called_optional():
    for text, line in ((ENGLISH, "Everything below is optional"), (RUSSIAN, "Всё, что ниже, необязательно")):
        top, _, rest = text.partition(line)
        assert LINE.findall(top) == REQUIRED and rest


def test_nothing_of_the_workshop_is_a_value():
    values = dict(line.lstrip("# ").split("=", 1) for line in assignments(ENGLISH))
    assert values["BOT_TIMEZONE"] == "" and values["SHIKIMORI_USER_AGENT"] == "release-tracker"
    assert "your time zone" in ENGLISH.lower() and "country of the stores" in ENGLISH


def read_by_the_code() -> set[str]:
    names = set()
    for key, field in Settings.model_fields.items():
        alias = field.validation_alias
        names.add(alias.choices[0] if alias is not None else key.upper())
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    names.update(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", compose))
    names.update(ID_NAMES)
    return names - INTERNAL


def test_env_example_lists_every_name_the_code_reads_and_none_other():
    expected = read_by_the_code()
    found = listed((ROOT / ".env.example").read_text(encoding="utf-8"))
    assert expected - found == set(), "missing from .env.example"
    assert found - expected == set(), "named in .env.example, read by nobody"


def test_the_names_the_code_reads_are_the_ones_of_the_owner():
    names = read_by_the_code()
    assert {"TELEGRAM_BOT_TOKEN", "ALLOWED_TELEGRAM_USER_IDS", "SHIKIMORI_BASE_URL", "SHIKIMORI_USER_AGENT", "WEB_PORT",
            "WEB_HOST", "PUID", "PGID"} <= names
    assert "ALLOWED_TELEGRAM_USER_IDS_RAW" not in names


def test_the_check_fails_for_a_missing_and_for_an_alien_name():
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    expected = read_by_the_code()
    assert "TMDB_API_KEY" in listed(text)
    assert expected - listed(text.replace("TMDB_API_KEY=", "# nothing=")) == {"TMDB_API_KEY"}
    assert listed(text + "\nKINOPUB_ACCESS_TOKEN=x\n") - expected == {"KINOPUB_ACCESS_TOKEN"}
