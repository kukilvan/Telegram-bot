"""The style of the app, read as text: what no browser test here can see. The tokens of both themes and no colour
outside them, no style in the markup and the policy that forbids it, the icons and the red line (spec 9.2c · 1, ticket
01), the rows of filter links on a phone (KI-74)."""

import re
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader

from app.web.app import SECURITY_HEADERS
from web_helpers import error_markup, without_icons

WEB = Path(__file__).resolve().parent.parent / "app" / "web"
CSS = WEB / "static" / "style.css"
TEMPLATES = WEB / "templates"
# the table of spec 2.1: (light, dark)
TOKENS = {
    "--bg": ("#f2f3f6", "#111318"),
    "--card": ("#ffffff", "#1b1e25"),
    "--text": ("#16181d", "#eceef2"),
    "--muted": ("#5f6573", "#9aa1ae"),
    "--line": ("#e3e5ea", "#2a2e37"),
    "--accent": ("#3461e8", "#7c9cff"),
    "--on-accent": ("#ffffff", "#0f1424"),
    "--tint": ("color-mix(in srgb, var(--accent) 14%, transparent)",) * 2,
    "--bar": ("#ffffff", "#171a20"),
    "--red": ("#e5484d", "#e5484d"),
    "--red-text": ("#cd2b31", "#ff6369"),
    "--field": ("#f2f3f6", "#111318"),
    "--recent": ("#8b5cf6", "#a78bfa"),
    "--soon": ("#3461e8", "#7c9cff"),
    "--later": ("#8a909c", "#6f7684"),
}
TOKEN_BLOCK = re.compile(r"^(?:  )?:root \{\n(.*?)^(?:  )?\}", re.M | re.S)
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(|:[^;{}]*(?<![-\w])(?:white|black|red|gr[ae]y|blue)(?![-\w])")
ICONS = ["search", "inbox", "archive", "settings", "check", "alert", "error", "refresh", "copy", "logout", "chevron"]


def stylesheet():
    return CSS.read_text(encoding="utf-8").replace("\r\n", "\n")


def test_the_stylesheet_defines_every_token_of_the_spec_in_both_themes():
    css = stylesheet()
    blocks = [dict(re.findall(r"(--[\w-]+): ([^;]+);", body)) for body in TOKEN_BLOCK.findall(css)]

    assert len(blocks) == 2 and "@media (prefers-color-scheme: dark) {\n  :root {" in css
    light, dark = blocks
    for name, (in_light, in_dark) in TOKENS.items():
        assert (light.get(name), dark.get(name)) == (in_light, in_dark), name
    assert set(light) == set(dark)  # a token of its own for the sheet (a shadow) is redefined too
    assert re.search(r"^  color-scheme: light dark;$", css, re.M)


def test_the_stylesheet_names_no_colour_outside_the_tokens():
    rules = re.sub(r"/\*.*?\*/", "", TOKEN_BLOCK.sub("", stylesheet()), flags=re.S)

    assert not COLOUR.findall(rules)
    used = set(re.findall(r"var\((--[\w-]+)\)", stylesheet()))
    defined = set(re.findall(r"(--[\w-]+):", stylesheet()))
    assert used <= defined, used - defined


def test_no_template_has_a_style_attribute_or_a_style_element():
    templates = list(TEMPLATES.glob("*.html"))

    assert templates
    for template in templates:
        text = template.read_text(encoding="utf-8").lower()
        assert "style=" not in text and "<style" not in text, template.name
    assert "data:" not in stylesheet().split("*/", 1)[1]


def test_the_security_policy_is_as_it_was():
    assert SECURITY_HEADERS["Content-Security-Policy"] == (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )


def module(name):
    return Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True).get_template(name).module


@pytest.mark.parametrize("name", ICONS)
def test_every_icon_of_the_frame_is_a_drawing_that_a_screen_reader_skips(name):
    drawn = str(module("icons.html").icon(name))

    assert drawn.startswith("<svg ") and drawn.endswith("</svg>")
    assert 'viewBox="0 0 24 24"' in drawn and 'stroke="currentColor"' in drawn and 'aria-hidden="true"' in drawn
    assert re.search(r"<(path|circle|rect) ", drawn)


def test_a_red_line_has_its_icon_and_escapes_its_words():
    macros = module("macros.html")

    plain = str(macros.error_line("Не <вышло>"))
    linked = str(macros.error_line("Тайтла нет", ("/list", "Открыть Список")))

    assert plain.count("<svg ") == 1 and without_icons(plain) == error_markup("Не &lt;вышло&gt;")
    assert without_icons(linked) == error_markup('Тайтла нет. <a href="/list">Открыть Список</a>')
    assert str(macros.error_line("x", id="zog-error")).startswith('<p id="zog-error" class="error" role="alert">')
RULE = re.compile(r'\.filters a\[aria-current="true"\]\s*\{\s*order:\s*-1;\s*\}')


def narrow_blocks(css):
    """The bodies of the `@media (max-width: 40rem)` blocks, found by their braces."""
    bodies = []
    for start in re.finditer(r"@media \(max-width: 40rem\)\s*\{", css):
        depth, end = 1, start.end()
        while depth and end < len(css):
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        bodies.append(css[start.end():end - 1])
    return bodies


def test_the_chosen_filter_link_comes_first_in_its_row_under_40rem_only():
    css = CSS.read_text(encoding="utf-8")
    blocks = narrow_blocks(css)

    assert sum(len(RULE.findall(body)) for body in blocks) == 1
    for body in blocks:
        css = css.replace(body, "")
    assert not RULE.search(css)  # on a computer the order is as it was


def test_the_hidden_notice_of_a_copy_stays_hidden_and_the_window_of_the_poster_shows_only_open():
    css = stylesheet()

    assert ".notice[hidden] { display: none; }" in css  # `.notice` is a flex box: `hidden` alone would not hide it
    assert ".full-poster { display: none; }" in css and ".full-poster:popover-open {" in css
    assert "html:has(.full-poster:popover-open) { overflow: hidden; }" in css
    picture = re.search(r"^\.full-close img \{([^}]*)\}", css, re.M).group(1)
    assert "width: auto;" in picture and "object-fit: contain;" in picture  # a set width shows a broken-picture mark


def test_the_page_keeps_no_scroll_anchor():
    # KI-101: a swap that took the focused button away (then a boosted form, now the body of the copies) threw the page to
    # its end by the anchoring
    assert re.search(r"^html \{ overflow-anchor: none; \}$", stylesheet(), re.M)


@pytest.mark.parametrize("heading", [".block-head label", ".group-head label", ".section-head label", ".inbox-head"])
def test_a_double_click_on_a_folding_heading_selects_no_text(heading):
    # KI-106; `-webkit-` is Safari's
    [rule] = re.findall(rf"^{re.escape(heading)} \{{\n(.*?)^\}}", stylesheet(), re.M | re.S)

    assert "  user-select: none;\n" in rule and "  -webkit-user-select: none;\n" in rule


def test_only_the_folding_headings_cannot_be_selected():
    assert len(re.findall(r"^  user-select: none;$", stylesheet(), re.M)) == 4


def test_a_long_name_in_the_back_bar_is_one_line_cut_and_leaves_the_place_of_the_more_button():
    style = stylesheet()

    assert re.search(r"^\.back-link \{[^}]*min-width: 0;", style, re.M)
    assert re.search(r"^\.back-link span \{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; \}", style, re.M)
    assert re.search(r"^\.more-button \{ flex: none;", style, re.M)
