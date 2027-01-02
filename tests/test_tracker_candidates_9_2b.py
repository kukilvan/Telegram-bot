"""The candidate rules of stage 9.2b (spec section 2): the owner's seven posts (`fixtures/inbox_posts_9_2b.md`), the
first four candidates of the 18 samples of idea 001, and every rule of section 2 on a made-up line."""

import re
from pathlib import Path

import pytest

from app.tracker.candidate_links import link_slugs, source_links
from app.tracker.candidate_words import COUNT_WORDS, STOP_NAMES
from app.tracker.candidates import Candidate, candidates, query_of
from app.tracker.offers import searched
from inbox_fakes import samples

POSTS_FILE = Path(__file__).parent / "fixtures" / "inbox_posts_9_2b.md"
FILLER = "Эта строка нужна только чтобы текст был длинным и не был названием"
ANCHOR = "Игра Fishy Island вот"  # a name that stays whatever the tested line drops


def posts() -> dict[int, tuple[str, tuple[str, ...], list[tuple[str, float]]]]:
    """Post number -> its text, its bold pieces and the candidates of the table of 2.10 in their written form."""
    found = {}
    for block in re.split(r"(?m)^(?=## Item )", POSTS_FILE.read_text(encoding="utf-8"))[1:]:
        number = int(re.match(r"## Item (\d+)", block).group(1))
        bold = re.search(r"(?m)^Bold pieces: (.*)$", block).group(1)
        pieces = tuple(re.findall(r"«((?:[^«»]|«[^«»]*»)*)»(?:;|$)", bold))
        table = re.search(r"(?m)^Candidates: (.*)$", block).group(1)
        expected = [(name, float(weight)) for name, weight in (row.rsplit(" ", 1) for row in table.split("; "))]
        found[number] = (re.search(r"```text\n(.*?)\n```", block, re.S).group(1), pieces, expected)
    return found


def of_post(number: int) -> list[tuple[str, float]]:
    text, bold, _ = posts()[number]
    return [(c.name, c.weight) for c in candidates(text, bold=bold, forwarded=True)]


def pairs(text: str, **kwargs) -> list[tuple[str, float]]:
    return [(c.name, c.weight) for c in candidates(text, forwarded=True, **kwargs)]


def later(line: str, **kwargs) -> list[tuple[str, float]]:
    """What `line` gives on a line that is not the first, besides the anchor."""
    found = pairs(f"{FILLER}\n{ANCHOR}\n{line}", **kwargs)
    return [(name, weight) for name, weight in found if name != "Fishy Island"]


def names(line: str, **kwargs) -> list[str]:
    return [name for name, _ in later(line, **kwargs)]


# --- the seven posts and the 18 samples ---------------------------------------------------------------------------------


def test_the_fixture_holds_the_seven_posts_with_their_bold_pieces():
    assert sorted(posts()) == [26, 27, 28, 29, 31, 32, 34]
    assert [len(posts()[number][1]) for number in sorted(posts())] == [1, 0, 6, 5, 1, 0, 1]


@pytest.mark.parametrize("number", [26, 27, 28, 29, 31, 32, 34])
def test_each_post_gives_the_candidates_of_the_table_in_its_written_form(number):
    assert of_post(number) == posts()[number][2]


@pytest.mark.parametrize("number, query", [
    (26, "Hollow Knight: Silksong"), (27, "Гарри Поттер"), (28, "Rust"), (29, "Divinity"), (31, "Dispatch"),
    (32, "Ведьмак 4"), (34, "Глиноликий"),
])
def test_the_search_of_the_tab_opens_the_first_candidate_of_each_post_in_its_normal_form(number, query):
    text, bold, _ = posts()[number]

    assert query_of(text, bold=bold, forwarded=True) == query


def test_a_quote_and_a_whole_bold_piece_are_strong_and_other_candidates_are_not():
    found = {c.name: c.strong for c in candidates(
        "Все ждут «Мастера и Маргариту». Вышла Divinity Original Sin\nА ещё Elden Ring", bold=("Elden Ring",),
        forwarded=True,
    )}

    assert found == {"Мастера и Маргариту": True, "Divinity Original Sin": False, "Elden Ring": True}
    assert Candidate("A", 1, 0, strong=True) == Candidate("A", 1, 0)  # not part of the comparison


# the first four of each sample as before this stage
FIRST_FOUR = {
    1: ["Ghost in the SQL Data"], 2: ["Dead-End Job", "Игры в кальмара", "Разделения"],
    3: ["Petit Planet", "Animal Crossing от HoYoverse", "Геншине"],
    4: ["Death Stranding: Isolations", "Сэмом", "E&H production"],
    5: ["Phantom Blade Zero", "Black Myth: Wukong", "Elden Ring"], 6: ["Блич"], 7: ["EXODUS", "Mass Effect"],
    8: ["Silent Hill: Townfall"], 9: ["Alien: Isolation 2", "Підтверджено"], 10: ["The Wolf Among Us Remastered"],
    11: ["Fishy", "Scary Baboon", "Enver", "России"], 12: ["Fabula Rasa", "Pixel Ripped", "XR Experience", "Best of Tech"],
    13: ["Магия вернувшегося должна быть особенной", "kikansha no mahou"],
    14: ["Реинкарнация безработного", "mushoku tensei"], 15: ["Phantom Blade Zero"],
    16: ["Tomb Raider: Legacy of Atlantis"], 17: ["ELDEN RING"], 18: ["Control: Resonant"],
}


@pytest.mark.parametrize("number", range(1, 19))
def test_the_first_four_candidates_of_each_sample_of_idea_001_are_as_before(number):
    assert [c.name for c in candidates(samples()[number])][:4] == FIRST_FOUR[number]


# --- 2.1 bold pieces -----------------------------------------------------------------------------------------------


def test_a_short_bold_piece_with_no_shorter_name_inside_is_a_name_as_a_whole():
    assert later("Тут Hades Two вот", bold=("Hades Two",)) == [("Hades Two", 6 + 8)]
    assert later("Игра года тут", bold=("Игра года",)) == [("Игра года", 8)]


def test_a_bold_piece_with_a_shorter_name_inside_is_split_and_the_name_gets_4():
    assert later("Анонсирован второй сезон Hades сегодня", bold=("второй сезон Hades",)) == [("Hades", 5 + 4)]


def test_a_bold_piece_of_more_than_six_words_is_never_a_name_and_its_name_gets_4_once():
    line = "Вот Hades Two и ещё раз Hades Two снова здесь"
    piece = "Вот Hades Two и ещё раз Hades Two"

    assert later(line, bold=(piece,)) == [("Hades Two", 6 + 6 + 2 + 4)]


def test_a_split_bold_piece_with_no_name_inside_gives_nothing():
    piece = "очень долго будет долбиться в самый старый процессор"

    assert later(f"Игра теперь {piece} тут", bold=(piece,)) == []


def test_a_middle_name_inside_a_bold_piece_counts():
    assert later("Вышла новая Дюна и все рады", bold=("новая Дюна",)) == [("Дюна", 2 + 4)]


def test_a_quote_that_is_the_whole_bold_piece_is_a_name_as_a_whole():
    assert later("Тут «Дюна» вот", bold=("«Дюна»",)) == [("Дюна", 3 + 8)]


def test_a_bold_piece_over_a_line_break_is_found_in_the_text():
    found = pairs(f"{FILLER}\nАнонс второго сезона\nHades Two уже скоро", bold=("второго сезона\nHades Two",))

    assert found == [("Hades Two", 6 + 4)]


# --- 2.2 Latin runs ------------------------------------------------------------------------------------------------


def test_a_full_stop_ends_a_run_after_a_word_of_four_letters_or_more():
    assert names("Тут Hades Online. Fishy Planet вот") == ["Hades Online", "Fishy Planet"]
    assert names("Тут Rust Engine. Facepunch вот") == ["Facepunch"]  # «Rust Engine» is an engine


@pytest.mark.parametrize("run", ["S.T.A.L.K.E.R. 2", "Mr. Robot", "itch.io Bundle", "Dr. Stone"])
def test_a_full_stop_after_a_short_word_goes_on(run):
    assert names(f"Тут {run} вот") == [run]


@pytest.mark.parametrize("word", [
    "день", "дня", "дней", "час", "часов", "минут", "секунды", "неделя", "месяцев", "год", "года", "лет", "раз", "место",
    "млн", "миллионов", "тыс", "процентов", "балла", "очков", "игроков", "копий", "штук", "рублей", "долларов", "евро",
    "из 10", "%",
])
def test_a_number_before_a_counting_word_is_no_part_of_the_name(word):
    assert re.fullmatch(COUNT_WORDS, word.split()[0])
    assert names(f"Вышел Hades: 2 {word} тому назад") == ["Hades"]


def test_a_number_with_a_decimal_part_before_a_counting_word_goes_too():
    assert names("Вышел Hades: 1,5 млн тому назад") == ["Hades"]
    assert names("Вышел Elden Ring: 10 из 10 тому назад") == ["Elden Ring"]


def test_a_number_before_an_ordinary_word_stays_in_the_name():
    assert names("Вышел Fallout: 76 вчера тому назад") == ["Fallout: 76"]
    assert names("Вышел Fallout: 76 известный тому назад") == ["Fallout: 76"]  # «из» counts only as a whole word


def test_a_lone_from_after_a_kind_word_is_a_name():
    assert later("Вышел трейлер сериала From и все рады") == [("From", 6 + 4 - 1)]
    assert pairs("Вышел трейлер 4 сезона сериала From и все очень этому рады сегодня") == [("From", 6 + 4 + 4)]
    assert names("Вышел трейлер сериала From. Все рады") == ["From"]
    assert names("Вот From и ещё слова") == []


@pytest.mark.parametrize("verb", [
    "показали", "занялись", "заявляют", "говорят", "готовятся", "боятся", "уже начали", "официально показали",
    "уже официально показали",
])
def test_the_subject_of_a_plural_verb_loses_6(verb):
    assert later(f"Тут Hades Studio {verb} вот") == [("Hades Studio", 6 - 6)]


def test_a_middle_name_that_is_the_subject_of_a_plural_verb_loses_6():
    assert later("Это вот Джефф Кили уже начали") == [("Джефф Кили", 2 - 6)]


@pytest.mark.parametrize("after", [
    " выйдет скоро", " переезжает", " или Fishy", " если честно", " и всё", ", показали", ". Показали",
])
def test_a_singular_verb_a_joining_word_and_a_stop_take_nothing(after):
    assert dict(later(f"Тут Hades Online{after}"))["Hades Online"] == 6


def test_the_full_stop_of_an_abbreviation_does_not_end_the_sentence():
    assert later("Тут S.T.A.L.K.E.R. показали") == [("S.T.A.L.K.E.R", 6 - 6)]


# --- 2.4 Russian names ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["Человек-паук", "Санкт-Петербург", "Человека-паука", "Спайдер-Мен"])
def test_a_capitalised_russian_word_goes_on_after_a_hyphen(name):
    assert later(f"Вчера вышел новый {name} тут") == [(name, 2)]


def test_the_first_word_of_a_sentence_is_still_no_name():
    assert later("Купил что-то там") == []


# --- 2.5 no capital, no name ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("line, bold", [
    ("Тут ветка new-engine вот", ()),
    ("Тут «вау» вот", ()),
    ("Тут производительность кратно возросла вот", ("производительность кратно возросла",)),
    ("Тут new-engine вот", ("new-engine",)),
])
def test_a_name_with_no_capital_and_no_digit_is_dropped(line, bold):
    assert later(line, bold=bold) == []


def test_a_digit_is_enough():
    assert names("Тут «ведьмак 3» вот") == ["ведьмак 3"]


def test_a_name_message_in_lower_case_stays_a_candidate():
    assert [(c.name, c.weight) for c in candidates("ведьмак 3")] == [("ведьмак 3", 100)]
    assert [(c.name, c.weight) for c in candidates("ведьмак")] == [("ведьмак", 100)]


def test_the_fallback_of_the_first_line_and_a_slug_need_no_capital():
    assert pairs("очень длинная фраза про что-то такое. Вторая фраза тут") == [("очень длинная фраза про что-то такое", 1)]
    assert pairs("Тут", links=("https://jut.su/mushoku-tensei/",)) == [("mushoku tensei", 50)]


def test_a_dropped_name_merges_nothing():
    assert later("Тут Rust вот и Rust Engine там") == [("Rust", 5)]


# --- 2.6 what is never a title -------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [
    "Unity", "Unreal", "Unreal Engine", "Vulkan", "DirectX", "OpenGL", "FPS", "RTX", "DLSS", "FSR", "XeSS", "HDR", "VRR",
    "4K", "8K", "QHD", "Ray Tracing", "PvP", "PvE", "PvPvE", "MMO", "RPG", "JRPG", "ARPG", "CRPG", "MMORPG", "RTS",
    "MOBA", "AAA", "OST", "UI", "UX", "HD", "Early Access", "Steam Deck", "Next Fest", "TGA", "E3", "CD Projekt",
    "CD Projekt RED", "CD Project", "CD Project RED", "Ubisoft", "EA", "Valve", "Bethesda", "Capcom", "Square Enix",
    "Bandai Namco", "Sega", "Konami", "Warner Bros", "Riot", "Blizzard", "Activision",
])
def test_tech_events_and_studios_are_never_titles(name):
    assert name in STOP_NAMES
    assert later(f"Тут «{name}» вот") == []
    assert later(f"Тут {name} вот", bold=(name,)) == []


@pytest.mark.parametrize("engine", ["Rust Engine", "Source Engine 2", "Unreal Engine 5", "Мой Engine"])
def test_a_name_whose_last_word_is_engine_is_an_engine(engine):
    assert later(f"Тут «{engine}» вот") == []


def test_a_game_with_a_studio_or_engine_word_inside_its_name_passes():
    assert names("Тут Assassin's Creed Unity вот") == ["Assassin's Creed Unity"]
    assert names("Тут Engine Evolution вот") == ["Engine Evolution"]


# --- 2.7 hashtags --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("tag, name", [
    ("#HollowKnightSilksong", "Hollow Knight Silksong"), ("#Hollow_Knight", "Hollow Knight"), ("#Ведьмак", "Ведьмак"),
    ("#XCOMEnemy", "XCOM Enemy"), ("#ТихийДон", "Тихий Дон"), ("#GTA6", "GTA6"),
])
def test_a_hashtag_is_a_name_of_3_split_at_its_capitals(tag, name):
    assert later(f"Тут вот {tag} там") == [(name, 3)]


@pytest.mark.parametrize("tag", ["#новости", "#gaming", "#A", "#2026", "#PS5"])
def test_a_hashtag_that_is_never_a_title_is_dropped(tag):
    assert later(f"Тут вот {tag} там") == []


def test_a_hashtag_and_the_same_name_in_the_text_are_one_candidate():
    assert later("Тут Hades Two вот #HadesTwo") == [("Hades Two", 6 + 3 + 2)]


def test_a_name_after_a_kind_word_stops_at_a_hashtag():
    assert later("Вышел сериал Дюна #новости") == [("Дюна", 5)]


# --- 2.9 the slug of the Meta store --------------------------------------------------------------------------------


@pytest.mark.parametrize("address", [
    "https://www.meta.com/experiences/asgards-wrath-2/2603836099654226/",
    "https://meta.com/en-gb/experiences/asgards-wrath-2/2603836099654226?utm_source=x",
    "https://www.oculus.com/experiences/asgards_wrath_2/2603836099654226",
])
def test_the_slug_of_a_meta_store_link_is_a_candidate(address):
    assert link_slugs("", (address,)) == ["asgards wrath 2"]
    assert pairs("Тут", links=(address,)) == [("asgards wrath 2", 50)]
    [link] = source_links("", (address,))
    assert (link.source, link.ref, link.slug) == ("meta", "2603836099654226", "asgards wrath 2")  # searched (5.6, KI-94)


@pytest.mark.parametrize("address", [
    "https://www.meta.com/experiences/2603836099654226/",
    "https://www.oculus.com/experiences/quest/2603836099654226/",
    "https://www.oculus.com/experiences/app/2603836099654226",
    "https://www.meta.com/experiences/search/2603836099654226/",
    "https://www.meta.com/experiences/asgards-wrath-2/",
])
def test_a_link_without_a_slug_gives_no_name(address):
    assert link_slugs("", (address,)) == []
    assert all(link.slug == "" for link in source_links("", (address,)))


# --- what is searched ----------------------------------------------------------------------------------------------


def test_a_first_candidate_under_zero_is_still_searched():
    found = [Candidate("Джефф Кили", -4, 0), Candidate("Другой", -4, 5), Candidate("Третий", -5, 9)]

    assert [c.name for c in searched(found)] == ["Джефф Кили", "Другой"]


def test_a_bold_piece_with_a_handle_or_a_link_is_cleaned_as_the_text_and_split():
    line = "Анонс: Hades Two от @studio скоро https://example.com/x"
    assert later(line, bold=("Hades Two от @studio скоро https://example.com/x",)) == [("Hades Two", 6 + 4)]


# --- open known issues of the rules, pinned as they are now ------------------------------------------------------------


def test_a_bold_russian_title_with_a_capital_inside_a_sentence_is_split():
    """KI-96: «Игра престолов» is no candidate as a whole, its first word is."""
    found = pairs("Все ждут, когда Игра престолов вернётся на экраны", bold=("Игра престолов",))

    assert found[0][0] == "Игра" and "Игра престолов" not in [name for name, _ in found]


def test_a_noun_that_ends_like_a_plural_verb_costs_the_name_before_it_6():
    """KI-97: «модели» is read as a verb of the name before it."""
    assert ("Hades Online", 0) in later("Тут Hades Online модели")


def test_a_counting_stem_takes_a_word_that_counts_nothing():
    """KI-99: «разработчиков» begins like «раз», so the number leaves the name."""
    found = names("Fallout: 76 разработчиков ждут")

    assert "Fallout" in found and "Fallout: 76" not in found
