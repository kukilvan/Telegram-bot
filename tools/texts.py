r"""The texts of the app in both languages, read from the code: the pairs of `say` and `Phrase` (`app/language.py`).

Prints the pairs of the named files as a table — where, Russian, English — to be read apart from the code:

    .venv\Scripts\python.exe tools\texts.py tracker/kinds.py moment_words templates/feed.html

A name is the end of a path, with or without the extension; without names — every file. `tests/test_two_languages.py`
uses the same reading to find a Russian text outside a pair. In a template a pair is `say("…", "…")`, in `copy.js` too,
in a script of PowerShell `Say '…' '…'`; what a script looks for (`-match '…'`, a line of the log) is no text.
"""

import ast
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUSSIAN = re.compile("[А-Яа-яЁё]")
SCRIPTS = ("start-bot.ps1", "stop-bot.ps1", "logs-bot.ps1", "restore-bot.ps1")
PAIR_CALLS = frozenset({"say", "Phrase"})
LOG_CALLS = frozenset({"debug", "info", "warning", "error", "critical", "exception"})


@dataclass(frozen=True)
class Pair:
    line: int
    russian: str
    english: str


@dataclass(frozen=True)
class Reading:
    """What one file says: its pairs, the Russian strings outside them (line, text) and the calls that are no pair."""

    pairs: tuple[Pair, ...]
    alone: tuple[tuple[int, str], ...]
    broken: tuple[int, ...] = ()  # the lines of `say` and `Phrase` without exactly two texts


def files() -> list[Path]:
    """Every file with texts for a person: the modules of `app/` but the migrations, the templates, `copy.js`, the scripts."""
    app = ROOT / "app"
    modules = [p for p in app.rglob("*.py") if not {"__pycache__", "migrations"} & set(p.relative_to(app).parts)]
    templates = list((app / "web" / "templates").glob("*.html"))
    return [*sorted(modules), *sorted(templates), app / "web" / "static" / "copy.js", *(ROOT / name for name in SCRIPTS)]


def name_of(path: Path) -> str:
    """«app/tracker/kinds.py»."""
    return path.relative_to(ROOT).as_posix()


def read(path: Path) -> Reading:
    source = path.read_text(encoding="utf-8-sig")
    return read_python(source) if path.suffix == ".py" else read_markup(source, path.suffix)


# --- Python ---------------------------------------------------------------------------------------------------------


def parents_of(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def called(node: ast.AST) -> str:
    """The last word of the name a call calls: `say`, `language.say` → «say»; no call: empty."""
    if not isinstance(node, ast.Call):
        return ""
    return node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""


def is_pair_call(node: ast.AST) -> bool:
    """`say(…)`, `Phrase(…)`, `language.say(…)`; `console.say(…)` prints a line and is no pair."""
    if called(node) not in PAIR_CALLS:
        return False
    return isinstance(node.func, ast.Name) or ast.unparse(node.func.value) == "language"


def is_log_call(node: ast.AST) -> bool:
    if called(node) not in LOG_CALLS or not isinstance(node.func, ast.Attribute):
        return False
    return ast.unparse(node.func.value).split(".")[-1].lower() in {"logging", "logger", "log", "_log"}


def text_of(node: ast.expr) -> str:
    """A text as a person would read it, a value inside as `{its code}`; any other expression — its code."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value) if isinstance(part, ast.Constant) else "{" + ast.unparse(part.value) + "}" for part in node.values
        )
    return ast.unparse(node)


def _docstrings(tree: ast.AST) -> set[ast.AST]:
    """The strings that stand as a statement of their own: docstrings and notes under a field."""
    return {node.value for node in ast.walk(tree) if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)}


def read_python(source: str) -> Reading:
    tree = ast.parse(source)
    parents, silent = parents_of(tree), _docstrings(tree)
    pairs, broken, alone = [], [], []
    for node in ast.walk(tree):
        if is_pair_call(node):
            if len(node.args) == 2 and not node.keywords and not any(isinstance(arg, ast.Starred) for arg in node.args):
                pairs.append(Pair(node.lineno, *map(text_of, node.args)))
            else:
                broken.append(node.lineno)
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str) and RUSSIAN.search(node.value)):
            continue
        if node in silent:
            continue
        above = node
        while above is not None and not (is_pair_call(above) or is_log_call(above)):
            above = parents.get(above)
        if above is None:
            alone.append((node.lineno, node.value))
    return Reading(tuple(sorted(pairs, key=lambda p: p.line)), tuple(sorted(alone)), tuple(sorted(broken)))


# --- templates, copy.js, PowerShell ---------------------------------------------------------------------------------

_COMMENTS = {
    ".html": re.compile(r"\{#.*?#\}|<!--.*?-->", re.S),
    ".js": re.compile(r"/\*.*?\*/|(?<![:'\"])//[^\n]*", re.S),
    ".ps1": re.compile(r"<#.*?#>|(?m:^\s*#[^\n]*)|(?m:\s#\s[^\n'\"]*$)", re.S),
}
_STRING = r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')"""
_PS_STRING = r"""(?:"(?:`.|""|[^"`])*"|'(?:''|[^'])*')"""
_PAIR = re.compile(rf"\bsay\(\s*({_STRING})\s*,\s*({_STRING})\s*\)", re.S)
_PS_PAIR = re.compile(rf"\bSay\s+({_PS_STRING})\s+({_PS_STRING})", re.S)
_PS_PATTERN = re.compile(rf"(?<=-match )(?:{_PS_STRING})")  # a line of the log a script looks for


def _blank(match: re.Match) -> str:
    return re.sub(r"[^\n]", " ", match[0])  # the lines keep their numbers


def read_markup(source: str, suffix: str) -> Reading:
    text = _COMMENTS[suffix].sub(_blank, source)
    form = _PS_PAIR if suffix == ".ps1" else _PAIR
    pairs = [Pair(text.count("\n", 0, m.start()) + 1, m[1][1:-1], m[2][1:-1]) for m in form.finditer(text)]
    left = form.sub(_blank, text)
    if suffix == ".ps1":
        left = _PS_PATTERN.sub(_blank, left)
    alone = [(number, line.strip()) for number, line in enumerate(left.splitlines(), 1) if RUSSIAN.search(line)]
    return Reading(tuple(pairs), tuple(alone))


# --- the table ------------------------------------------------------------------------------------------------------


def chosen(names: list[str]) -> Iterator[Path]:
    """The files whose path ends with one of the names («tracker/kinds.py», «app.tracker.kinds», «kinds»); all without names."""
    wanted = [name.replace("\\", "/").strip("/") for name in names]
    wanted += [name.replace(".", "/") for name in wanted]
    for path in files():
        name = name_of(path)
        if not names or any(f"/{form}".endswith(f"/{want}") for want in wanted for form in (name, name.rsplit(".", 1)[0])):
            yield path


def table(paths: list[Path]) -> str:
    def cell(text: str) -> str:
        return text.replace("\n", "⏎").replace("|", "\\|")

    lines = ["| Where | Russian | English |", "|---|---|---|"]
    for path in paths:
        lines += [f"| {name_of(path)}:{p.line} | {cell(p.russian)} | {cell(p.english)} |" for p in read(path).pairs]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    paths = list(chosen(argv))
    if not paths:
        print("no such file with texts: " + ", ".join(argv))
        return 1
    print(table(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
