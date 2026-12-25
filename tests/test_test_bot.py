"""The test bot on the PC (stage 7.4, ADR 0017): `setup-test-bot.ps1` and the real-token guard of `start-bot.ps1`.

Both scripts run for real in Windows PowerShell, each in its own copy in a temporary folder, with a `PATH` without
Docker: `start-bot.ps1` that passes the guard stops at «Не найден Docker», and the setup skips its check of a running
container.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell scripts")

ROOT = Path(__file__).resolve().parent.parent
REAL = "1111111111:AAreal_token_value_of_the_owners_bot_x"
TEST = "2222222222:AAtest_token_value_of_the_second_bot_y"
REAL_ENV = (
    "# the owner's settings\r\n"
    f"TELEGRAM_BOT_TOKEN={REAL}\r\n"
    "ALLOWED_TELEGRAM_USER_IDS=42\r\n"
    "GOOGLE_DRIVE_CLIENT_ID=client-id-value\r\n"
    "GOOGLE_DRIVE_CLIENT_SECRET=client-secret-value\r\n"
    "BACKUP_PASSWORD=backup-password-value\r\n"
    "APP_URL=http://192.168.1.5:8080\r\n"
)


def _powershell() -> str:
    return str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe")


def _run(folder: Path, script: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    shutil.copy(ROOT / script, folder / script)
    if script == "start-bot.ps1":  # its lines go through the second file
        shutil.copy(ROOT / "script-language.ps1", folder / "script-language.ps1")
    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    env = dict(os.environ, PATH=os.pathsep.join([str(system / "System32"), str(system),
                                                 str(system / "System32" / "WindowsPowerShell" / "v1.0")]))
    return subprocess.run(
        [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(folder / script)],
        input=(stdin or "").encode("utf-8"), capture_output=True, env=env, timeout=60,
    )


def _out(result: subprocess.CompletedProcess) -> str:
    return result.stdout.decode("utf-8", "replace") + result.stderr.decode("utf-8", "replace")


def _real_folder(tmp_path: Path) -> Path:
    (tmp_path / ".env").write_bytes(REAL_ENV.encode("utf-8"))
    data = tmp_path / "data"
    (data / "backups").mkdir(parents=True)
    (data / "tracker.db").write_bytes(b"base")
    (data / "backups" / "tracker_db_20261128_160009Z_manual.db").write_bytes(b"copy")
    (data / "google_drive_token.json").write_text("{}", encoding="utf-8")
    (data / "google_drive_state.json").write_text("{}", encoding="utf-8")
    (data / "web_secret").write_bytes(b"secret")
    return tmp_path


def _files(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


# ---- start-bot.ps1: the guard -----------------------------------------------

def test_start_refuses_the_real_token_before_docker_without_printing_it(tmp_path):
    (tmp_path / ".env").write_text(f'TELEGRAM_BOT_TOKEN = "{REAL}"\n', encoding="utf-8")
    (tmp_path / "real-bot-id").write_text("1111111111\n", encoding="utf-8")

    result = _run(tmp_path, "start-bot.ps1")

    assert result.returncode == 1
    assert "В .env токен настоящего бота" in _out(result) and "Ничего не запущено" in _out(result)
    assert "Не найден Docker" not in _out(result)  # refused before anything else
    assert "AAreal" not in _out(result) and "1111111111" not in _out(result)


def test_start_lets_the_test_token_pass(tmp_path):
    (tmp_path / ".env").write_text(f"TELEGRAM_BOT_TOKEN={TEST}\n", encoding="utf-8")
    (tmp_path / "real-bot-id").write_text("1111111111", encoding="utf-8")

    result = _run(tmp_path, "start-bot.ps1")

    assert "Не найден Docker" in _out(result)  # past the guard: the next check is Docker's
    assert "настоящего бота" not in _out(result)


def test_start_without_the_id_file_checks_nothing(tmp_path):
    (tmp_path / ".env").write_text(f"TELEGRAM_BOT_TOKEN={REAL}\n", encoding="utf-8")

    assert "Не найден Docker" in _out(_run(tmp_path, "start-bot.ps1"))


def test_start_does_not_take_an_id_that_only_begins_the_real_one(tmp_path):
    (tmp_path / ".env").write_text(f"TELEGRAM_BOT_TOKEN={REAL}\n", encoding="utf-8")
    (tmp_path / "real-bot-id").write_text("111", encoding="utf-8")  # the id ends at the colon

    assert "Не найден Docker" in _out(_run(tmp_path, "start-bot.ps1"))


def test_start_refuses_a_spoiled_id_file(tmp_path):
    (tmp_path / ".env").write_text(f"TELEGRAM_BOT_TOKEN={TEST}\n", encoding="utf-8")
    (tmp_path / "real-bot-id").write_text("not a number", encoding="utf-8")

    result = _run(tmp_path, "start-bot.ps1")

    assert result.returncode == 1 and "Файл real-bot-id испорчен" in _out(result)


def test_start_takes_the_last_token_line_as_the_app_does(tmp_path):
    (tmp_path / ".env").write_text(f"TELEGRAM_BOT_TOKEN={TEST}\nTELEGRAM_BOT_TOKEN={REAL}\n", encoding="utf-8")
    (tmp_path / "real-bot-id").write_text("1111111111", encoding="utf-8")

    assert "В .env токен настоящего бота" in _out(_run(tmp_path, "start-bot.ps1"))


# ---- setup-test-bot.ps1 ------------------------------------------------------

def test_setup_keeps_the_real_files_aside_and_makes_the_test_ones(tmp_path):
    folder = _real_folder(tmp_path)
    before = _files(folder / "data")

    result = _run(folder, "setup-test-bot.ps1", stdin=TEST + "\n")

    assert result.returncode == 0, _out(result)
    assert "Готово" in _out(result)
    assert "AA" not in _out(result) and "secret-value" not in _out(result)  # no value printed
    aside = folder / "real-bot"
    assert (aside / ".env").read_bytes() == REAL_ENV.encode("utf-8")  # untouched, byte for byte
    assert _files(aside / "data") == before
    assert (folder / "real-bot-id").read_text(encoding="utf-8") == "1111111111"

    env = (folder / ".env").read_bytes()
    assert not env.startswith(b"\xef\xbb\xbf")  # no byte-order mark: docker compose would read it into the first name
    text = env.decode("utf-8")
    assert f"TELEGRAM_BOT_TOKEN={TEST}\r\n" in text and REAL not in text
    assert "client-id-value" not in text and "client-secret-value" not in text and "backup-password-value" not in text
    assert "# GOOGLE_DRIVE_CLIENT_ID — не для тестового бота" in text
    assert "ALLOWED_TELEGRAM_USER_IDS=42\r\n" in text and "APP_URL=http://192.168.1.5:8080\r\n" in text

    test_data = _files(folder / "data")
    assert "google_drive_token.json" not in test_data and "google_drive_state.json" not in test_data
    assert test_data == {k: v for k, v in before.items() if not k.startswith("google_drive_")}


def test_after_the_setup_start_refuses_the_real_env_put_back(tmp_path):
    folder = _real_folder(tmp_path)
    assert _run(folder, "setup-test-bot.ps1", stdin=TEST + "\n").returncode == 0

    assert "Не найден Docker" in _out(_run(folder, "start-bot.ps1"))  # the test bot passes
    shutil.copy(folder / "real-bot" / ".env", folder / ".env")
    assert "В .env токен настоящего бота" in _out(_run(folder, "start-bot.ps1"))


@pytest.mark.parametrize("typed, says", [
    (REAL, "Это токен настоящего бота"),
    ("not a token", "Это не похоже на токен"),
    ("", "Это не похоже на токен"),
])
def test_setup_refuses_a_wrong_token_and_changes_nothing(tmp_path, typed, says):
    folder = _real_folder(tmp_path)
    before = _files(folder)

    result = _run(folder, "setup-test-bot.ps1", stdin=typed + "\n")

    assert result.returncode == 1 and says in _out(result) and "Ничего не изменено" in _out(result)
    assert {k: v for k, v in _files(folder).items() if k != "setup-test-bot.ps1"} == before
    assert not (folder / "real-bot").exists() and not (folder / "real-bot-id").exists()


def test_setup_runs_only_once(tmp_path):
    folder = _real_folder(tmp_path)
    (folder / "real-bot-id").write_text("1111111111", encoding="utf-8")

    result = _run(folder, "setup-test-bot.ps1", stdin=TEST + "\n")

    assert result.returncode == 1 and "Тестовый бот уже настроен" in _out(result)
    assert (folder / ".env").read_bytes() == REAL_ENV.encode("utf-8")


def test_setup_needs_the_real_token(tmp_path):
    folder = _real_folder(tmp_path)
    (folder / ".env").write_text("ALLOWED_TELEGRAM_USER_IDS=42\n", encoding="utf-8")

    result = _run(folder, "setup-test-bot.ps1", stdin=TEST + "\n")

    assert result.returncode == 1 and "нет токена настоящего бота" in _out(result)
    assert not (folder / "real-bot").exists()


def test_the_aside_folder_and_the_id_never_reach_git_or_the_image():
    for ignore in (".gitignore", ".dockerignore"):
        names = (ROOT / ignore).read_text(encoding="utf-8").split()
        assert "real-bot/" in names and "real-bot-id" in names, ignore
