"""No text of the app is written in one language (ADR 0027, spec 8.1 of stage 8.1), by reading the code with
`tools/texts.py`: a Russian string stands in a pair, in the log or in a module of data; the English half is English; a
phrase leaves its module through `str()`; the list of the files not yet done does not lag. And the reading itself."""

import ast
import importlib.util
import sys
from pathlib import Path

import pytest

from app.language import Phrase
from app.tracker.kinds import KINDS

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("texts", ROOT / "tools" / "texts.py")
texts = importlib.util.module_from_spec(_spec)
sys.modules["texts"] = texts  # its dataclasses look themselves up
_spec.loader.exec_module(texts)

FILES = {texts.name_of(path): path for path in texts.files()}
READ = {name: texts.read(path) for name, path in FILES.items()}

# Russian that is no text for a person, with the reason. A string a person reads is a pair, never a line here
DATA = {
    "app/tracker/candidate_words.py": "the rules that read posts and names",
    "app/tracker/candidates.py": "the rules that read posts and names",
    "app/tracker/name_forms.py": "the rules that read posts and names",
    "app/tracker/offers.py": "the rules that read posts and names",
    "app/tracker/text.py": "«ё» and «е» are one letter when two writings are compared",
    "app/tracker/genres.py": "the genres as the services write them (part 8.2)",
    "app/tracker/sources/igdb_genres.py": "the genres of IGDB, stored with a title (part 8.2)",
    "app/tracker/sources/igdb_games.py": "whether a query is written in Russian letters",
    "app/tracker/sources/zog_pages.py": "what is read on the pages of ZoG",
    "app/tracker/sources/shikimori_videos.py": "the names of the videos of Shikimori",
    "app/tracker/sources/tmdb_videos.py": "the names of the videos of TMDb",
    "app/tracker/sources/tmdb_series.py": "«Сезон N», the name TMDb gives a season: compared with it (part 8.2)",
    "app/tracker/drive_copies.py": "the folder in Google Drive: another name would begin a second one",
    "app/runtime.py": "words of the log",
    "app/healthcheck.py": "words of the log and the answer of the health check",
    "app/web/server.py": "the cause of a stop, told in the log",
    "app/web/auth.py": "words of the log",
    "app/web/sessions.py": "words of the log",
}

# Files with Russian outside a pair, by the ticket of stage 8.1 that takes them. A file leaves the list with its last such
# text; ticket 07 takes the list away
NOT_YET_DONE = {
    "02": (
        "app/tracker/anime_events.py", "app/tracker/anime_samples.py", "app/tracker/delivery.py",
        "app/tracker/failures.py", "app/tracker/feed_released.py", "app/tracker/feed_rows.py",
        "app/tracker/follow_ups.py", "app/tracker/game_events.py", "app/tracker/games.py",
        "app/tracker/movie_events.py", "app/tracker/platforms.py", "app/tracker/price_events.py",
        "app/tracker/prices.py", "app/tracker/russian.py", "app/tracker/russian_events.py",
        "app/tracker/season_words.py", "app/tracker/sequel_events.py", "app/tracker/series_messages.py",
        "app/tracker/test_samples.py", "app/tracker/wishlist_events.py",
    ),
    "03": (
        "app/bot/inbox_handlers.py", "app/bot/inbox_list.py", "app/bot/list_handlers.py",
        "app/bot/test_event_handlers.py", "app/bot/tracker_handlers.py", "app/tracker/actions.py",
        "app/tracker/backup_events.py", "app/tracker/cards.py", "app/tracker/login_events.py",
        "app/tracker/offer_cards.py", "app/tracker/results.py", "app/tracker/videos.py", "app/web/devices.py",
    ),
    "04": (
        "app/tracker/pollers/game.py", "app/tracker/preview_parts.py", "app/web/app.py", "app/web/archive.py",
        "app/web/archive_filters.py", "app/web/archive_groups.py", "app/web/faults.py", "app/web/feed.py",
        "app/web/filters.py", "app/web/frame.py", "app/web/hosts.py", "app/web/list_filters.py", "app/web/menu.py",
        "app/web/pages.py", "app/web/recent_adds.py", "app/web/score_choices.py", "app/web/search.py",
        "app/web/search_preview.py", "app/web/status_line.py", "app/web/title_list.py", "app/web/title_rows.py",
        "app/web/templates/archive.html", "app/web/templates/archive_results.html", "app/web/templates/base.html",
        "app/web/templates/delete_bar.html", "app/web/templates/delete_confirm.html",
        "app/web/templates/delete_question.html", "app/web/templates/failed.html", "app/web/templates/feed.html",
        "app/web/templates/feed_body.html", "app/web/templates/login.html", "app/web/templates/macros.html",
        "app/web/templates/menu.html", "app/web/templates/message.html", "app/web/templates/search.html",
        "app/web/templates/search_card.html", "app/web/templates/search_preview.html",
        "app/web/templates/title_list.html", "app/web/templates/title_list_results.html", "app/web/static/copy.js",
    ),
    "05": (
        "app/tracker/backup_rows.py", "app/tracker/drive_rows.py", "app/tracker/export_rows.py",
        "app/tracker/game_rows.py", "app/tracker/pollers/game_russian.py", "app/tracker/pollers/game_zog.py",
        "app/tracker/price_rows.py", "app/tracker/settings_store.py", "app/tracker/status_notes.py",
        "app/tracker/wishlist.py", "app/tracker/wishlist_rows.py", "app/tracker/zog_page.py", "app/web/address_line.py",
        "app/web/card.py", "app/web/card_blocks.py", "app/web/inbox.py", "app/web/settings.py",
        "app/web/settings_sections.py", "app/web/settings_sign_in.py", "app/web/templates/card.html",
        "app/web/templates/card_body.html", "app/web/templates/inbox.html", "app/web/templates/inbox_item.html",
        "app/web/templates/inbox_removed.html", "app/web/templates/settings.html",
        "app/web/templates/settings_copies.html", "app/web/templates/settings_pieces.html",
        "app/web/templates/settings_wishlist.html", "app/web/templates/trailer_link.html",
    ),
    "06": (
        "app/bot/main.py", "app/config.py", "app/container_start.py", "app/main.py", "app/startup_report.py",
        "app/utils/backup.py", "app/utils/restore.py", "start-bot.ps1", "stop-bot.ps1", "logs-bot.ps1",
        "restore-bot.ps1",
    ),
}
UNDONE = {name for names in NOT_YET_DONE.values() for name in names}

# Russian words that stay in an English text
KEPT_IN_ENGLISH = ("Трекер — копии", "Язык")


def test_every_russian_text_stands_in_a_pair_or_in_the_log():
    found = [
        f"{name}:{line}: {text}" for name, reading in READ.items() if name not in DATA and name not in UNDONE
        for line, text in reading.alone
    ]
    assert found == [], "write the text with `say` or `Phrase` (docs/coding-standards.md, rule 13)"


def test_the_two_lists_do_not_lag_behind_the_code():
    listed = [name for names in NOT_YET_DONE.values() for name in names] + list(DATA)
    assert len(listed) == len(set(listed))
    assert [name for name in listed if name not in READ] == [], "no such file"
    assert [name for name in listed if not READ[name].alone] == [], "no Russian outside a pair: take it off the list"


def test_every_pair_has_two_texts_and_the_second_is_not_russian():
    assert [f"{name}:{line}" for name, reading in READ.items() for line in reading.broken] == []

    def russian_in(text: str) -> bool:
        for word in KEPT_IN_ENGLISH:
            text = text.replace(word, "")
        return bool(texts.RUSSIAN.search(text))

    wrong = [
        f"{name}:{pair.line}: {pair.english!r}" for name, reading in READ.items() for pair in reading.pairs
        if not pair.english.strip() or russian_in(pair.english)
    ]
    assert wrong == []


# --- a phrase leaves its module through `str()` ------------------------------------------------------------------------

# The fields of the table of kinds that hold phrases: `KINDS[kind].label` leaves in the same way
KIND_FIELDS = {
    field for info in KINDS.values() for field, value in vars(info).items()
    if isinstance(value, Phrase) or (isinstance(value, dict) and any(isinstance(word, Phrase) for word in value.values()))
}
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
OUT = {"str", "say", "Phrase", "len", "bool"}  # the calls that read the text of now, or no text


class Module:
    """One module as this check needs it: its tree, the app's names it imports, the names it gives phrases or tables of
    them. Not followed: a loop over a table, a phrase kept in a field; the sweep in English is for those (spec 8.1)."""

    def __init__(self, name: str, source: str) -> None:
        self.name = name
        self.tree = ast.parse(source)
        self.parents = texts.parents_of(self.tree)
        self.imported: dict[str, tuple[str, str]] = {}  # the name here → the module and the name there
        self.modules: dict[str, str] = {}  # the name here → the module
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("app"):
                for alias in node.names:
                    self.imported[alias.asname or alias.name] = (node.module, alias.name)
                    self.modules[alias.asname or alias.name] = f"{node.module}.{alias.name}"
        self.assigned = [
            (target.id, node.value) for node in self.tree.body if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target]) if isinstance(target, ast.Name)
        ]
        self.phrases: set[str] = set()

    def is_phrase(self, node: ast.AST, everywhere: dict[str, "Module"]) -> bool:
        """Whether the node names a phrase, or a table of them, of this module or of another."""
        if isinstance(node, ast.Name):
            if node.id in self.phrases:
                return True
            home, name = self.imported.get(node.id, ("", ""))
            return home in everywhere and name in everywhere[home].phrases
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            home = self.modules.get(node.value.id, "")
            return home in everywhere and node.attr in everywhere[home].phrases
        return False

    def holds_phrases(self, value: ast.expr, everywhere: dict[str, "Module"]) -> bool:
        """`Phrase(…)`, a tuple, a list or a dict with one, another name of one."""
        if texts.called(value) == "Phrase" or self.is_phrase(value, everywhere):
            return True
        if isinstance(value, ast.Subscript):
            return self.holds_phrases(value.value, everywhere)
        inner = (
            value.elts if isinstance(value, (ast.Tuple, ast.List)) else value.values if isinstance(value, ast.Dict)
            else [value.value] if isinstance(value, ast.DictComp) else []
        )
        return any(self.holds_phrases(item, everywhere) for item in inner if item is not None)

    def of_kinds(self, node: ast.AST) -> bool:
        """`KINDS[…].label`, or `kind.label` after `kind = KINDS[…]`."""
        if not (isinstance(node, ast.Attribute) and node.attr in KIND_FIELDS):
            return False
        return _is_kind(node.value) or (isinstance(node.value, ast.Name) and node.value.id in self._kind_names())

    def _kind_names(self) -> set[str]:
        found = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple):
                        pairs = zip(target.elts, node.value.elts)
                    else:
                        pairs = [(target, node.value)]
                    found.update(name.id for name, value in pairs if isinstance(name, ast.Name) and _is_kind(value))
        return found

    def leaks(self, everywhere: dict[str, "Module"]) -> list[str]:
        return [
            f"{self.name}:{node.lineno}: {ast.unparse(node)}" for node in ast.walk(self.tree)
            if isinstance(getattr(node, "ctx", None), ast.Load)
            and (self.is_phrase(node, everywhere) or self.of_kinds(node)) and not self._reads_the_text_of_now(node)
        ]

    def _reads_the_text_of_now(self, node: ast.AST) -> bool:
        inside = self._function_of(node) is not None
        above = self.parents[node]
        while True:
            if isinstance(above, ast.FormattedValue) or texts.called(above) in OUT:
                return inside  # at the import it would be read once, in the language of that moment
            if isinstance(above, (ast.Compare, ast.UnaryOp, ast.If, ast.While, ast.For, ast.AsyncFor, ast.comprehension)):
                return True
            if isinstance(above, ast.IfExp) and above.test is node:
                return True
            if isinstance(above, ast.BoolOp) and above.values[-1] is not node:
                return True  # a condition: `kind.start_press and card.released`
            if isinstance(above, ast.BinOp):
                return inside
            if isinstance(above, ast.Attribute) and above.attr in texts_of_now():
                return inside
            if isinstance(above, ast.stmt):
                return not inside and not isinstance(self.parents[above], ast.ClassDef)  # a table or another name of it
            if inside and isinstance(above, ast.Call) and not isinstance(node, ast.Attribute):
                return False  # handed over as it is
            node, above = above, self.parents[above]

    def _function_of(self, node: ast.AST) -> ast.AST | None:
        while node is not None and not isinstance(node, FUNCTIONS):
            node = self.parents.get(node)
        return node


def texts_of_now() -> set[str]:
    from app import language

    return {name for name in language._OF_NOW if not name.startswith("__")}


def _is_kind(node: ast.AST) -> bool:
    return isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "KINDS"


def leaks_of(sources: dict[str, str]) -> list[str]:
    """The uses that hand a phrase over as it is; `sources`: the name of a module (`app.tracker.kinds`) → its text."""
    everywhere = {name: Module(name, source) for name, source in sources.items()}
    grew = True
    while grew:  # a name of a name of a phrase, through any number of modules
        grew = False
        for module in everywhere.values():
            for name, value in module.assigned:
                if name not in module.phrases and module.holds_phrases(value, everywhere):
                    module.phrases.add(name)
                    grew = True
    return [leak for module in everywhere.values() for leak in module.leaks(everywhere)]


def test_a_phrase_leaves_its_module_through_str():
    sources = {
        name.removesuffix(".py").replace("/", "."): path.read_text(encoding="utf-8")
        for name, path in FILES.items() if path.suffix == ".py"
    }
    assert leaks_of(sources) == [], "take the phrase through `str()`, an f-string or `say`"


HOME = 'from app.language import Phrase\nSAVED = Phrase("Сохранено", "Saved")\nDAYS = (Phrase("пн", "Mon"), Phrase("вт", "Tue"))\n'


@pytest.mark.parametrize("code, leaks", [
    ("def f(): return str(SAVED)", 0),
    ("def f(): return f'{SAVED}: {DAYS[0]}'", 0),
    ("def f(n): return str(DAYS[n] if n else SAVED)", 0),
    ("def f(): return say(SAVED, SAVED)", 0),
    ("def f(): return SAVED.format(a=1) + SAVED", 0),
    ("def f(x): return x == SAVED", 0),
    ("AGAIN = SAVED", 0),
    ("TABLE = {1: SAVED, 2: DAYS[0]}", 0),
    ("def f(): return SAVED", 1),
    ("def f(n): return DAYS[n]", 1),
    ("def f(n): return 'x' if n else SAVED", 1),
    ("def f(): return ', '.join([SAVED])", 1),
    ("def f(): button(text=SAVED)", 1),
    ("AGAIN = SAVED\ndef f(): return AGAIN", 1),
    ("TABLE = {1: SAVED}\ndef f(n): return TABLE.get(n)", 1),
    ("LINE = f'{SAVED}!'", 1),  # read once, at the import
    ("class Row:\n    word: str = SAVED", 1),
    ("def f(k): return KINDS[k].label", 1),
    ("def f(k):\n    kind = KINDS[k]\n    return [kind.label, f'{kind.icon} {kind.label}', kind.icon]", 1),
])
def test_the_check_sees_a_phrase_handed_over_as_it_is(code, leaks):
    module = f"from app.home import SAVED, DAYS\nfrom app.language import say\nfrom app.tracker.kinds import KINDS\n{code}\n"
    assert len(leaks_of({"app.home": HOME, "app.other": module})) == leaks


def test_the_check_sees_a_phrase_taken_from_its_module_by_a_point():
    code = "from app import home\ndef f(): return home.SAVED\ndef g(): return str(home.SAVED)\n"
    assert leaks_of({"app.home": HOME, "app.other": code}) == ["app.other:2: home.SAVED"]


# --- the reading of the texts -------------------------------------------------------------------------------------------


def test_what_the_reading_calls_a_russian_text_alone():
    code = '''"""Описание."""
import logging
A = "Текст"
B = Phrase("Текст", "Text")  # комментарий
def f(n):
    """Описание."""
    logging.warning("журнал %s", n)
    self._note.warning("не журнал")
    console.say("вопрос", 1)
    return say(f"Ещё {n}", f"{n} more"), language.say("Да", "Yes"), f"ещё {n}"
'''
    reading = texts.read_python(code)
    assert [text for _, text in reading.alone] == ["Текст", "не журнал", "вопрос", "ещё "]
    assert [(p.line, p.russian, p.english) for p in reading.pairs] == [
        (4, "Текст", "Text"), (10, "Ещё {n}", "{n} more"), (10, "Да", "Yes"),
    ]


def test_a_pair_without_its_second_text_is_broken():
    assert texts.read_python('A = Phrase("Текст")\nB = say("Да", "Yes", "Oui")\n').broken == (1, 2)


@pytest.mark.parametrize("suffix, source, alone, pairs", [
    (".html", '{# Заметка #}<p>{{ say("Да", "Yes") }}</p>\n<b title="{{ say(\'Нет\', "No") }}">Текст</b>', [2], 2),
    (".html", '{{ row("Имя") }}\n{{ row(say("Имя", "Name")) }}', [1], 1),
    (".js", '// Заметка\nshow(say("Скопировано", "Copied"));\nshow("Готово"); /* да */', [3], 1),
    (".ps1", "# Заметка\nWrite-Host (Say 'Готово' 'Done')\nWrite-Host \"Готово\"\n<# да\nда #>", [3], 1),
])
def test_the_reading_of_a_template_a_script_and_powershell(suffix, source, alone, pairs):
    reading = texts.read_markup(source, suffix)
    assert [line for line, _ in reading.alone] == alone and len(reading.pairs) == pairs


@pytest.mark.parametrize("name", ["kinds", "kinds.py", "tracker/kinds.py", r"app\tracker\kinds.py", "app.tracker.kinds"])
def test_the_table_is_asked_by_the_end_of_a_path(name):
    assert [texts.name_of(path) for path in texts.chosen([name])] == ["app/tracker/kinds.py"]


def test_the_table_has_a_line_for_every_pair():
    lines = texts.table([FILES["app/tracker/release_dates.py"]]).splitlines()
    assert lines[0] == "| Where | Russian | English |"
    assert len(lines) - 2 == len(READ["app/tracker/release_dates.py"].pairs)
    assert any(line.endswith("| дата не объявлена | date not announced |") for line in lines)
