"""What runs before and beside the app speaks the language of `APP_LANGUAGE` (ticket 8.1.06): the four scripts and
`script-language.ps1` run for real in Windows PowerShell without Docker, the restore with its answers, the refusals of
`container_start`, the report of a failed start, the empty allowlist and the reasons of a wrong `APP_URL`."""

import logging
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import container_start as cs
from app import language
from app import main as app_main
from app.config import parse_app_url
from app.language import Language, both_texts
from app.startup_report import Decision, FailureRecord, Fingerprint, heading
from app.utils import restore
import test_restore
from test_restore import STAMP, FakeConsole, _asked, _data_folder, _database, _marker

ROOT = Path(__file__).resolve().parent.parent
RUSSIAN = re.compile("[А-Яа-яЁё]")
SCRIPTS = ("start-bot.ps1", "stop-bot.ps1", "logs-bot.ps1", "restore-bot.ps1")
windows = pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell scripts")
template = test_restore.template  # the fixture: one migrated database for the module
NOW_CLOCK = test_restore.NOW


# ---- the scripts ------------------------------------------------------------

def _powershell(folder: Path, script: str) -> str:
    """The stdout of a script of `folder`, run without Docker on the `PATH`."""
    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    shell = system / "System32" / "WindowsPowerShell" / "v1.0"
    env = dict(os.environ, PATH=os.pathsep.join([str(system / "System32"), str(system), str(shell)]))
    result = subprocess.run(
        [str(shell / "powershell.exe"), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(folder / script)],
        input=b"", capture_output=True, env=env, timeout=60,
    )
    return result.stdout.decode("utf-8", "replace")


def _folder(tmp_path: Path, env: str | None) -> Path:
    for name in (*SCRIPTS, "script-language.ps1"):
        shutil.copy(ROOT / name, tmp_path / name)
    if env is not None:
        (tmp_path / ".env").write_text(env, encoding="utf-8")
    return tmp_path


# What each script says first where there is no Docker
FIRST_LINES = {
    "start-bot.ps1": ("Не найден Docker", "Docker is not found"),
    "restore-bot.ps1": ("Не найден Docker", "Docker is not found"),
    "stop-bot.ps1": ("Не удалось остановить", "Could not stop, the error is above"),
    "logs-bot.ps1": ("Бот при этом продолжает работать", "To leave the log press Ctrl+C. The bot keeps running."),
}


@windows
@pytest.mark.parametrize("name", SCRIPTS)
def test_a_script_speaks_the_language_of_app_language(tmp_path, name):
    russian, english = FIRST_LINES[name]

    said = _powershell(_folder(tmp_path, "TELEGRAM_BOT_TOKEN=1:a\nAPP_LANGUAGE=en\n"), name)

    assert english in said and not RUSSIAN.search(said), said
    said = _powershell(_folder(tmp_path, "TELEGRAM_BOT_TOKEN=1:a\n"), name)
    assert russian in said and english not in said, said


@windows
def test_with_no_env_the_line_about_it_comes_in_both_languages(tmp_path):
    said = _powershell(_folder(tmp_path, None), "start-bot.ps1")

    assert "Нет файла .env: скопируйте .env.example в .env и заполните" in said
    assert "There is no .env file: copy .env.example to .env and fill it in" in said


@windows
@pytest.mark.parametrize("env, says", [
    ("APP_LANGUAGE=en\n", "EN"),
    ("APP_LANGUAGE= EN \n", "EN"),
    ('APP_LANGUAGE="en"\n', "EN"),
    ("APP_LANGUAGE='En'  # the scripts too\n", "EN"),
    ("export APP_LANGUAGE=en # comment\n", "EN"),
    ("APP_LANGUAGE=ru\nAPP_LANGUAGE=en\n", "EN"),  # the last line wins
    ("APP_LANGUAGE=en\nAPP_LANGUAGE=ru\n", "RU"),
    ("APP_LANGUAGE=\n", "RU"),
    ("APP_LANGUAGE=de\n", "RU"),
    ("#APP_LANGUAGE=en\n", "RU"),
    ("app_language=en\n", "RU"),  # the app in the container does not read this name
    ("\ufeffAPP_LANGUAGE=en\n", "EN"),
])
def test_the_scripts_read_app_language_as_the_app_does(tmp_path, env, says):
    _folder(tmp_path, env)
    (tmp_path / "ask.ps1").write_text(
        '. "$PSScriptRoot\\script-language.ps1"\nWrite-Host (Say "RU" "EN")\n', encoding="utf-8-sig"
    )

    assert _powershell(tmp_path, "ask.ps1").strip() == says


@windows
def test_the_script_takes_yes_in_both_languages_and_any_case(tmp_path):
    answers = {"да": True, "Да": True, " ДА ": True, "yes": True, "Yes": True, "y": True, "Y": True,
               "": False, "no": False, "нет": False, "ye": False, "д": False, "yes please": False}
    _folder(tmp_path, "APP_LANGUAGE=en\n")
    asked = "".join(f'Write-Host (Test-Yes "{answer}")\n' for answer in answers)
    (tmp_path / "ask.ps1").write_text(
        '[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n. "$PSScriptRoot\\script-language.ps1"\n' + asked,
        encoding="utf-8-sig",
    )

    assert _powershell(tmp_path, "ask.ps1").split() == [str(taken) for taken in answers.values()]


@windows
def test_every_script_parses_in_windows_powershell(tmp_path):
    names = [*SCRIPTS, "script-language.ps1"]
    lines = "".join(
        f"$errors = $null\n[void][System.Management.Automation.Language.Parser]::ParseFile('{ROOT / name}', "
        f"[ref]$null, [ref]$errors)\nWrite-Host '{name}' $errors.Count\n" for name in names
    )
    (tmp_path / "parse.ps1").write_text(lines, encoding="utf-8-sig")

    assert _powershell(tmp_path, "parse.ps1").splitlines() == [f"{name} 0" for name in names]


def test_the_helper_has_a_byte_order_mark_and_writes_nothing():
    raw = (ROOT / "script-language.ps1").read_bytes()

    assert raw.startswith(b"\xef\xbb\xbf")
    assert b"Write-Host" not in raw and b"Write-Output" not in raw


# ---- the restore ------------------------------------------------------------

def _restore_setup(template, tmp_path: Path) -> Path:
    data = _data_folder(template, tmp_path)
    _database(template, data / "backups" / f"tracker_db_{STAMP}.db", marker="newest", titles=2)
    _database(template, data / "backups" / "tracker_db_20261107_075800_manual.db", marker="older")
    return data


@pytest.mark.parametrize("spoken", list(Language))
@pytest.mark.parametrize("answer", ["да", "Да", "yes", "Y", " y "])
def test_the_restore_takes_yes_in_both_languages(template, tmp_path, spoken, answer):
    data = _restore_setup(template, tmp_path)
    language.choose(spoken)

    assert _asked(data, FakeConsole("1", answer)) == 0
    assert _marker(data / "tracker.db") == "newest"


@pytest.mark.parametrize("answer", ["no", "нет", "n", "yess", "", None])
def test_anything_else_changes_nothing(template, tmp_path, answer):
    data = _restore_setup(template, tmp_path)
    before = _marker(data / "tracker.db")
    language.choose(Language.EN)
    console = FakeConsole("1", answer)

    assert _asked(data, console) == 0
    assert _marker(data / "tracker.db") == before
    assert console.said[-1] == "Canceled. Nothing was changed."


def test_the_asking_restore_in_english_holds_no_russian(template, tmp_path):
    data = _restore_setup(template, tmp_path)
    language.choose(Language.EN)
    console = FakeConsole("7", "1", "yes")

    assert _asked(data, console) == 0

    assert console.said[:3] == [
        "Database backups in data/backups (newest first):",
        "  1) today at 07:58",
        "  2) yesterday at 07:58 — made by hand",
    ]
    assert console.said[-2:] == [
        "The database is restored from the backup from today at 07:58.",
        "Ready. Start the bot: docker compose up -d",
    ]
    assert console.asked[-1].startswith("Restore the database to the backup from today at 07:58?")
    assert console.asked[-1].endswith("(yes/no): ")
    assert not RUSSIAN.search("".join(console.said + console.asked))


def test_the_refusals_of_the_restore_in_english(template, tmp_path):
    language.choose(Language.EN)
    (tmp_path / "notes.txt").write_bytes(b"x")
    (tmp_path / "junk.db").write_bytes(b"junk")
    (tmp_path / "junk.7z").write_bytes(b"junk")
    newer = _database(template, tmp_path / "newer.db", revision="9999")
    refused = [
        restore.check(tmp_path / "gone.db", "", NOW_CLOCK),
        restore.check(tmp_path / "notes.txt", "", NOW_CLOCK),
        restore.check(tmp_path / "junk.db", "", NOW_CLOCK),
        restore.check(tmp_path / "junk.7z", "", NOW_CLOCK),
        restore.check(tmp_path / "junk.7z", "a password", NOW_CLOCK),
        restore.check(newer, "", NOW_CLOCK),
        restore.apply(newer, tmp_path, "", NOW_CLOCK, lambda: restore.BotState.RUNNING),
        restore.apply(newer, tmp_path, "", NOW_CLOCK, lambda: restore.BotState.UNKNOWN),
        restore.list_copies(tmp_path / "nothing", NOW_CLOCK),
        restore.list_copies(tmp_path / "nothing", NOW_CLOCK, asking=True),
        restore.run(["what"], tmp_path, "", NOW_CLOCK.now),
    ]

    for outcome in refused:
        assert outcome.lines and not RUSSIAN.search("".join(outcome.lines)), outcome.lines


@pytest.mark.parametrize("written, says", [("en", "is fine, titles in it: 0"), ("", "в порядке, тайтлов в ней: 0")])
def test_the_restore_goes_by_app_language_alone(template, tmp_path, monkeypatch, capsys, written, says):
    data = _restore_setup(template, tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("APP_LANGUAGE", written)

    assert restore.main(["check", str(data / "backups" / "tracker_db_20261107_075800_manual.db")]) == 0

    assert says in capsys.readouterr().out


# ---- the start of the container and of the app ------------------------------

def test_the_container_refuses_in_the_language_of_app_language(monkeypatch, capsys):
    monkeypatch.setenv("APP_LANGUAGE", "en")

    assert cs.main(["os"]) == 1  # the name of a module is checked before anything is changed

    assert capsys.readouterr().err.strip() == "Only a module of the app (app.…) can be run: os"


def test_the_other_words_of_the_container_start_in_english(tmp_path):
    language.choose(Language.EN)
    identity = cs.Identity(1000, 1000)
    with pytest.raises(cs.StartError) as bad_id:
        cs.read_identity({"PUID": "x"})
    said = [
        str(bad_id.value), str(cs.ROOT_WARNING), cs.choose_tz({"BOT_TIMEZONE": "No/Where"}, tmp_path)[1],
        cs.write_refusal_message(tmp_path, identity, None, user_line=True),
        cs.write_refusal_message(tmp_path, identity, (1, 2)),
    ]

    for text in said:
        assert not RUSSIAN.search(text.replace(str(tmp_path), "")), text


@pytest.mark.parametrize("reminder", [False, True])
def test_the_report_of_a_failed_start_in_both_languages(reminder):
    first_seen = datetime(2026, 12, 24, 9, 5, tzinfo=timezone.utc)
    record = FailureRecord("c", "f", first_seen, first_seen + timedelta(hours=1))
    decision = Decision(True, reminder, record, Fingerprint("c", "f"))

    russian = heading(decision, timezone.utc)
    language.choose(Language.EN)
    english = heading(decision, timezone.utc)

    assert russian.startswith("⚠️ <b>Бот ") and english.startswith("⚠️ <b>The bot ")
    assert not RUSSIAN.search(english)
    if reminder:
        assert "(с 24.12 09:05)" in russian and "(since 24 Dec at 09:05)" in english


def test_the_empty_allowlist_in_english():
    language.choose(Language.EN)

    assert str(app_main.EMPTY_ALLOWLIST).startswith("ALLOWED_TELEGRAM_USER_IDS is empty")
    assert not RUSSIAN.search(str(app_main.EMPTY_ALLOWLIST))


WRONG_ADDRESSES = [
    "192.168.1.5", "http://", "http://localhost:8080", "http://xn--.\u0436\u200d", "http://tracker.example:99999",
    "http://tracker.example/path", "http://[::1]x",
]


@pytest.mark.parametrize("raw", WRONG_ADDRESSES)
def test_the_reason_of_a_wrong_address_comes_in_the_language_of_now(raw):
    reason = parse_app_url(raw).reason
    russian, english = both_texts(reason)

    assert str(reason) == russian and RUSSIAN.search(russian)
    language.choose(Language.EN)
    assert str(reason) == english and not RUSSIAN.search(english)


def test_the_log_of_a_wrong_address_is_in_english_in_any_language(caplog):

    with caplog.at_level(logging.WARNING):
        assert app_main.app_links(parse_app_url("192.168.1.5")) is None

    assert not re.search("[А-Яа-яЁё]", caplog.text) and "192.168.1.5" not in caplog.text and "http:// or https://" in caplog.text
