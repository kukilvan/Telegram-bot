"""Which records of a search are variants and in which order (spec 4.5–4.7 of stage 9.2b, `offer_ranking`), on made-up
records: the match (Roman numbers, end, start only without an exact record, an expansion never by its start), the groups,
the popularity, the noise, 3 a candidate, the rounds, 5 in all, the weak variants last."""

from datetime import date
from types import SimpleNamespace

from app.tracker.models import TitleKind
from app.tracker.offer_ranking import (
    END, EXACT, MAX_OFFERS, PER_CANDIDATE, START, first_exact, group, listed, match, new_from, numbered_key, ranked,
)
from app.tracker.release_dates import NOT_ANNOUNCED, ReleaseDate

TODAY = date(2026, 12, 4)
NEW = new_from(TODAY)


def record(number, name, released=None, *, other=(), popularity=None, expansion=False, original=None):
    day = ReleaseDate.of_day(released) if isinstance(released, date) else (released or NOT_ANNOUNCED)
    return SimpleNamespace(
        kind=TitleKind.GAME, external_id=str(number), name=name, original_name=original or name,
        other_names=tuple(other), released=day, popularity=popularity, expansion=expansion,
    )


def numbers(records):
    return [r.external_id for r in records]


def ordered(name, records, years=()):
    return numbers(ranked([name], records, years=years, new_since=NEW))


# --- the match ----------------------------------------------------------------------------------------------------------


def test_a_lone_roman_number_from_ii_to_xx_is_its_arabic_one():
    assert numbered_key("The Witcher IV") == "the witcher 4" == numbered_key("The Witcher 4")
    assert numbered_key("Baldur's Gate III") == numbered_key("Baldur's Gate 3")
    assert numbered_key("Final Fantasy XX") == "final fantasy 20"
    assert numbered_key("Rocky I") == "rocky i" and numbered_key("Civilization XXI") == "civilization xxi"
    assert numbered_key("Vivid Idea") == "vivid idea"  # inside a word nothing changes

    assert match("The Witcher 4", record(1, "The Witcher IV")) == EXACT


def test_exact_end_and_start():
    sea = record(1, "Hollow Knight: Silksong - Sea of Sorrow")

    assert match("Hollow Knight Silksong", record(2, "Hollow Knight: Silksong")) == EXACT
    assert match("Sea of Sorrow", sea) == END
    assert match("Silksong - Sea of Sorrow", sea) == END  # after the first separator
    for separator in (": ", " - ", " – ", " — "):
        assert match("Part Two", record(3, f"Game{separator}Part Two")) == END
    assert match("Of Sorrow", sea) == 0  # no separator before it
    assert match("Гарри Поттер", record(4, "Гарри Поттер: Волшебники выпечки")) == START
    assert match("Гарри", record(5, "Гарриет")) == 0
    assert match("Ведьмак", record(6, "The Witcher", other=["Ведьмак"])) == EXACT  # any name of the record


def test_an_expansion_counts_by_exact_or_end_never_by_its_start():
    sea = record(1, "Hollow Knight: Silksong - Sea of Sorrow", expansion=True)

    assert match("Hollow Knight: Silksong", sea) == 0
    assert match("Sea of Sorrow", sea) == END
    assert match("Hollow Knight: Silksong - Sea of Sorrow", sea) == EXACT


def test_start_counts_only_when_the_answer_has_no_exact_record():
    rust = [record(1, "Rust Rails"), record(2, "Rust", date(2018, 2, 8), popularity=298), record(3, "Rust Moon")]

    assert ordered("Rust", rust) == ["2"]
    assert ordered("Rust", [rust[0], rust[2]]) == ["1", "3"]
    assert ordered("Nothing", rust) == []


# --- the order --------------------------------------------------------------------------------------------------------


def test_the_groups_are_a_year_of_the_item_new_no_date_then_the_rest():
    records = [
        record(1, "Exodus", date(2001, 1, 1)), record(2, "Exodus"), record(3, "Exodus", date(2025, 12, 1)),
        record(4, "Exodus", date(2027, 4, 7)), record(5, "Exodus", date(2024, 12, 4)),
    ]

    assert [group(r, {2027}, NEW) for r in records] == [3, 2, 1, 0, 1]  # 2024-12-04 is new to the day
    assert ordered("Exodus", records, years={2027}) == ["4", "3", "5"]  # 3 a candidate
    assert new_from(date(2028, 2, 29)) == date(2026, 2, 28)


def test_exact_then_end_then_start_and_more_popular_first_in_a_group():
    records = [
        record(1, "Control: Remastered", date(2026, 1, 1)),  # start
        record(2, "Something: Control", date(2026, 1, 1)),  # end
        record(3, "Control", date(2025, 1, 1), popularity=5),
        record(4, "Control", date(2025, 6, 1), popularity=50),
    ]

    assert ordered("Control", records) == ["4", "3", "2"]  # the start is gone: the answer has an exact record
    assert ordered("Control", records[:2]) == ["2", "1"]


def test_unknown_popularity_keeps_the_order_of_the_source():
    records = [record(1, "Блич", date(2025, 1, 1)), record(2, "Блич", date(2025, 2, 1)), record(3, "Блич", date(2025, 3, 1))]

    assert ordered("Блич", records) == ["1", "2", "3"]


def test_an_old_record_with_popularity_0_is_noise_while_the_candidate_has_another():
    dispatch = [
        record(339997, "Dispatch", date(2020, 5, 1), popularity=0), record(181624, "Dispatch", popularity=3),
        record(127531, "Dispatch", popularity=3), record(325609, "Dispatch", date(2025, 10, 22), popularity=388),
        record(181267, "Dispatch", date(2021, 1, 1), popularity=0),
    ]

    assert ordered("Dispatch", dispatch) == ["325609", "181624", "127531"]
    assert ordered("Dispatch", [dispatch[0], dispatch[4]]) == ["339997", "181267"]  # nothing else: kept
    assert ordered("Bleach", [record(1, "Bleach", date(2004, 10, 5)), record(2, "Bleach")]) == ["2", "1"]  # None ≠ 0
    assert PER_CANDIDATE == 3


def test_the_first_exact_record_of_the_bridge():
    vedmak = [
        record(107300, "Thronebreaker", date(2018, 10, 23), other=["Кровная вражда: Ведьмак. Истории"]),
        record(478, "The Witcher 2", date(2011, 5, 17), other=["Ведьмак 2: Убийцы королей"]),
        record(80, "The Witcher", date(2007, 10, 26), other=["Ведьмак"], popularity=848),
    ]

    assert first_exact("Ведьмак", vedmak, years=(), new_since=NEW).external_id == "80"
    assert first_exact("Ведьмак", vedmak[:2], years=(), new_since=NEW) is None


# --- the list ---------------------------------------------------------------------------------------------------------


def test_the_list_is_the_links_then_rounds_then_the_weak_ones_each_once_at_most_5():
    a = [record(f"a{n}", "A") for n in range(3)]
    b = [record(f"b{n}", "B") for n in range(2)]
    c = [record("a1", "A"), record("c1", "C")]  # «a1» again: it keeps its first place
    weak = [record("w", "W")]

    assert numbers(listed([], [a, b, c], weak)) == ["a0", "b0", "a1", "b1", "c1"]
    assert numbers(listed([record("link", "L")], [a[:1]], weak)) == ["link", "a0", "w"]
    assert numbers(listed([], [a[:1], []], weak)) == ["a0", "w"]
    assert numbers(listed([a[0]], [a], [])) == ["a0", "a1", "a2"]
    assert MAX_OFFERS == 5
