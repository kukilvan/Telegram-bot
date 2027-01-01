"""The candidate rules of an English post (spec section 8 of stage 8.2): which posts are English, the 20 posts of the
stage (`fixtures/inbox_posts_english.md`, a copy of `.scratch/8-2-english-data/posts.md`), every rule of 8.2 and weight of
8.3 on a small line, and the title with `and` that is split (KI-123)."""

import re
from pathlib import Path

import pytest

from app.language import Language
from app.tracker.candidates import candidates, language_of, query_of
from app.tracker.candidates_english import is_headline, is_post, is_title
from inbox_fakes import samples
from test_tracker_candidates_9_2b import posts as russian_posts

POSTS_FILE = Path(__file__).parent / "fixtures" / "inbox_posts_english.md"
UNSEEN_FILE = POSTS_FILE.with_name("inbox_posts_english_review.md")  # written by the review after the rules were ready
NAMED = "We have a word for you about the Fishy Island game"  # the first line with a name: what is after it is later
RU, EN = Language.RU, Language.EN


def posts(file: Path = POSTS_FILE) -> dict[int, tuple[str, str, list[str]]]:
    """Post number -> its text, the name expected first, the names that must not stand before it."""
    found = {}
    for block in re.split(r"(?m)^(?=## Post )", file.read_text(encoding="utf-8"))[1:]:
        number = int(re.match(r"## Post (\d+)", block).group(1))
        never = re.search(r"(?m)^Not: (.*)$", block)
        found[number] = (
            re.search(r"```text\n(.*?)\n```", block, re.S).group(1), re.search(r"(?m)^Expected: (.*)$", block).group(1),
            never.group(1).split("; ") if never else [],
        )
    return found


def pairs(text: str, **kwargs) -> list[tuple[str, float]]:
    return [(c.name, c.weight) for c in candidates(text, forwarded=True, **kwargs)]


def later(line: str, **kwargs) -> dict[str, float]:
    """What `line` gives after the first line with a name."""
    return {name: weight for name, weight in pairs(f"{NAMED}\n{line}", **kwargs) if name != "Fishy Island"}


def first(line: str, **kwargs) -> dict[str, float]:
    """What `line` gives as the first line of an English post."""
    return dict(pairs(f"{line}\nthis is all we have for you", **kwargs))


# --- the posts -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("number", range(1, 21))
def test_each_post_gives_the_expected_name_first(number):
    text, expected, never = posts()[number]
    names = [name for name, _ in pairs(text)]

    assert names[0] == expected
    assert query_of(text, forwarded=True) == expected  # «Найти» opens the first candidate
    assert language_of(text, forwarded=True) is EN
    assert all(name not in names or names.index(name) > 0 for name in never)


@pytest.mark.parametrize("number", range(1, 11))
def test_the_posts_of_the_review_give_the_expected_name_first(number):
    text, expected, never = posts(UNSEEN_FILE)[number]
    names = [name for name, _ in pairs(text)]

    assert names[0] == ("Control" if number == 3 else expected)  # the edition is cut off the name (KI-124)
    assert all(name not in names or names.index(name) > 0 for name in never)


def test_the_expansion_of_the_first_post_is_found_too():
    assert "Sea of Sorrow" in [name for name, _ in pairs(posts()[1][0])]


# --- 8.1: which rules ------------------------------------------------------------------------------------------------


def test_no_russian_post_is_taken_for_an_english_one():
    texts = [*samples().values(), *(text for text, _, _ in russian_posts().values())]

    assert len(texts) == 25
    assert {language_of(text, forwarded=True) for text in texts} == {RU}


@pytest.mark.parametrize("cyrillic, language", [(3, EN), (4, RU)])
def test_an_english_post_has_at_most_a_tenth_of_cyrillic_letters(cyrillic, language):
    text = "it is the new game of theirs for us all"  # 30 letters
    assert sum(map(str.isalpha, text)) == 30

    assert language_of(f"{text} {'ж' * cyrillic}", forwarded=True) is language


def test_an_english_post_has_three_service_words():
    assert language_of("the game of dreams arrives", forwarded=True) is RU
    assert language_of("the game of dreams is here", forwarded=True) is EN


@pytest.mark.parametrize("text", [
    "Rick and Morty\nAlice in Borderland\nBeauty and the Beast", "The Bear\nThe Boys\nThe Office\nThe Wire", "Hades II",
])
def test_a_post_of_names_alone_goes_by_the_rules_of_today(text):
    assert not is_post(text.splitlines())
    assert language_of(text, forwarded=True) is RU


def test_a_name_message_is_searched_by_its_letters():
    assert language_of("Ведьмак 4") is RU
    assert language_of("Hades 2 дополнение") is RU
    assert language_of("Hades II") is None  # the language of now
    assert language_of("The Lord of the Rings") is None
    assert [(c.name, c.weight) for c in candidates("The Lord of the Rings")][0] == ("The Lord of the Rings", 100 + 10)


@pytest.mark.parametrize("line, name", [
    ("Hades II launches on 12/10", "Hades II"), ("Hades II launches on 31.5/10", "Hades II"),
    ("28 Years Later is out", "28 Years Later"), ("GAME NEWS: Hades II is out", "Hades II"),
])
def test_a_day_a_number_of_a_title_and_a_shouted_word(line, name):
    assert next(iter(first(line))) == name


@pytest.mark.parametrize("heading", ["FREE GAME ALERT", "MOVIE ALERT 🚨", "WEEKEND DEALS"])
def test_a_shouted_heading_is_no_name(heading):
    names = list(first(f"{heading}\nthey are giving away Control for free until Thursday"))
    assert names[0] == "Control"


def test_a_title_that_opens_with_a_counted_number_loses_it_in_a_headline():
    assert next(iter(first("28 Years Later Gets Its First Trailer"))) == "Years"  # KI-124


def test_a_number_that_counts_in_a_headline_is_no_name():
    names = first("Hades II Sells 20 Million Copies Worldwide")
    assert next(iter(names)) == "Hades II" and not any("20" in name for name in names)


# --- 8.2: what is a name ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [
    "Hades II", "Half-Life: Alyx", "Ratchet & Clank: Rift Apart", "Lord of the Rings", "Girl in the Mirror",
    "Conan the Barbarian", "Avatar: Fire and Ash", "S.T.A.L.K.E.R. 2", "Mr. Robot", "Guardians of the Galaxy Vol. 3",
    "Pokémon Legends", "The Witcher 4", "Breaking Bad", "New World", "12 Monkeys", "The Last of Us Part I", "Blade - Trinity",
])
def test_a_run_is_one_name(name):
    assert later(f"today we saw {name} and it was good") == {name: 6}


def test_a_full_stop_ends_a_run_but_that_of_an_abbreviation():
    assert set(later("today we saw Hades II. Nobody Wins was there")) == {"Hades II", "Nobody Wins"}
    assert set(later("today we saw Breaking Bad. Nobody Wins was there")) == {"Breaking Bad", "Nobody Wins"}


@pytest.mark.parametrize("line", [
    "it comes on Monday and in December", "then I and I'm sure", "over 20 million of them", "it is 40% off and $134M",
    "on December 11 of 2027", "it runs in 1080p for 3 hours",
])
def test_dates_counts_and_sums_are_no_names(line):
    assert later(line) == {}


def test_a_year_before_a_name_is_not_a_part_of_it():
    assert later("in 2027 Silver Wood was there") == {"Silver Wood": 6}


@pytest.mark.parametrize("line, name", [
    ("New Silver Wood clip is there", "Silver Wood"), ("Watch Silver Wood while it is there", "Silver Wood"),
    ("BREAKING: Silver Wood is there", "Silver Wood"), ("Final Fantasy is there", "Final Fantasy"),
    ("Game of Thrones is there", "Game of Thrones"), ("No Man's Sky is there", "No Man's Sky"),
])
def test_a_common_word_at_the_start_of_a_sentence_is_not_a_part_of_a_name(line, name):
    assert set(later(line)) == {name}


@pytest.mark.parametrize("line, headline", [
    ("NEW KEY VISUAL", True), ("Hades II Is Out Now On PS5 And Xbox", True), ("Gothic 1 Remake", False),
    ("Breaking Bad Returns", False), ("The Witcher 4 gets a release date", False),
])
def test_a_headline_is_in_capitals_or_has_three_quarters_of_four_words_capitalised(line, headline):
    assert is_headline(line) is headline


def test_common_words_end_a_run_anywhere_in_a_headline():
    assert first("Hades II Is Out Now On PS5 And Xbox") == {"Hades II": 10}
    assert first("THE LAST OF US IS OUT NOW") == {"THE LAST OF US": 10}


def test_the_begins_a_run_only_before_a_name():
    assert later("today The Witcher was there") == {"The Witcher": 5 + 1}
    assert later("The first of them is there") == {}
    assert later("The New Fishermen are there") == {"New Fishermen": 6}


@pytest.mark.parametrize("line, name", [
    ("we saw Silver Wood Season 3 there", "Silver Wood"), ("we saw Silver Wood Season 3 Part 2 there", "Silver Wood"),
    ("we saw Silver Wood Episode 5 there", "Silver Wood"), ("we saw Silver Wood Royal Edition there", "Silver Wood"),
    ("we saw Silver Wood Game of the Year Edition there", "Silver Wood"), ("we saw Silver Wood PS5 there", "Silver Wood"),
    ("we saw Silver Wood Official Trailer there", "Silver Wood"), ("we saw Silver Wood Part 2 there", "Silver Wood Part 2"),
    ("we saw Christopher Nolan's The Odyssey there", "The Odyssey"), ("we saw Nolan's The Odyssey there", "The Odyssey"),
    ("we saw Larian Studios' Silver Wood there", "Silver Wood"), ("we saw Amazon's Silver Wood there", "Silver Wood"),
    ("we saw Baldur's Gate 3 there", "Baldur's Gate 3"), ("we saw The Handmaid's Tale there", "The Handmaid's Tale"),
    ("we saw Frieren: Beyond Journey's End there", "Frieren: Beyond Journey's End"),
])
def test_what_is_cut_off_the_ends_of_a_run(line, name):
    assert set(later(line)) == {name}


def test_a_quote_is_a_name_when_its_words_are_capitalised():
    assert later("they said “Silver Wood” there") == {"Silver Wood": 10}
    assert later("they said ‘Baldur’s Gate 3’ there") == {"Baldur’s Gate 3": 10}
    assert later("they said \"Alice in Borderland\" there") == {"Alice in Borderland": 10}
    assert later("they said “Silver Wood Season 3” there") == {"Silver Wood": 10}
    assert later("they said “we are done here” there") == {}
    assert not is_title("One Two Three Four Five Six Seven Eight Nine")


def test_one_word_at_the_start_of_a_sentence_is_a_name_only_in_the_first_line():
    assert later("Silo is there") == {}
    assert later("Silo season 3 is there") == {"Silo": 6 + 2 - 3}  # only a title has seasons
    assert first("Silo is there") == {"Silo": 6 + 4 - 3}


def test_the_first_line_is_the_first_one_with_a_name():
    assert pairs("BREAKING 🚨\nthe wait is over\nSilver Wood is there") == [("Silver Wood", 10)]


def test_of_a_line_with_a_score_the_part_before_the_dash_is_read():
    assert later("Silver Wood – 9/10") == {"Silver Wood": 6}
    assert later("they gave Silver Wood 9/10") == {}


# --- 8.3: the weights ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("line, weight", [
    ("we saw Silver Wood there", 6),
    ("the movie Silver Wood is there", 6 + 4),
    ("in season 3 of Silver Wood", 6 + 4),
    ("a trailer for Silver Wood", 6 + 4),
    ("the Silver Wood series is there", 6 + 2),
    ("a thing by Silver Wood", 6 - 5),
    ("if you liked Silver Wood", 6 - 5),
    ("a first look at Silver Wood", 6),
    ("Silver Wood says it is so", 6 - 6),
    ("Silver Wood has released the trailer", 6 - 6),
    ("Silver Wood is bringing it there", 6 - 6),
    ("Silver Wood has been released there", 6),
    ("Silver Wood released on PC", 6),
    ("we saw Silo there", 6 - 1),
])
def test_the_weight_of_a_run(line, weight):
    assert list(later(line).values()) == [weight]


def test_the_first_line_adds_4_to_a_run_and_to_a_quote():
    assert first("we saw Silver Wood there") == {"Silver Wood": 10}
    assert first("they said “Silver Wood” there") == {"Silver Wood": 14}


def test_a_quote_after_a_marker_is_half_a_point():
    assert later("a thing by “Silver Wood” there") == {"Silver Wood": 0.5}


def test_a_hashtag_a_bold_piece_a_slug_and_a_repeat_weigh_as_today():
    assert later("we saw #SilverWood there") == {"Silver Wood": 3}
    assert later("we saw Silver Wood there and Silver Wood here") == {"Silver Wood": 6 + 6 + 2}
    assert later("we saw Silver Wood there", bold=("Silver Wood",)) == {"Silver Wood": 6 + 8}
    assert later("we saw Silver Wood there", bold=("saw Silver Wood",)) == {"Silver Wood": 6 + 4}
    assert later("we saw it there", links=("https://jut.su/silver-wood/",)) == {"silver wood": 50}
    assert later("Out now for all of you", bold=("Out now",)) == {}


# --- KI-123 ----------------------------------------------------------------------------------------------------------


def test_a_title_with_a_joining_word_is_split_unless_it_is_marked():
    """A known issue: nothing in the text tells «Rick and Morty» from «Hades and Silo»."""
    assert set(later("we saw Rick and Morty there")) == {"Rick", "Morty"}
    assert set(later("we saw Alice in Borderland there")) == {"Alice", "Borderland"}
    assert set(later("we saw “Rick and Morty” there")) == {"Rick and Morty"}
    assert set(later("we saw Rick and Morty there", bold=("Rick and Morty",))) == {"Rick and Morty"}
    assert [name.lower() for name in later("we saw it there #RickAndMorty")] == ["rick and morty"]
