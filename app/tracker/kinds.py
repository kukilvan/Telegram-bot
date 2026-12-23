"""What each kind of title is for the owner: one table, so a new kind cannot be added half-way.

A property that depends on the kind (its label, icon, the source it comes from, whether it has
seasons, the words of its statuses, its final status and the buttons of its statuses, how a refused mark of a title not
out reads, what its trailer is searched by, whether it has reviews) is read from `KINDS`, never decided by an `if` on the kind. Pure data, no database. The words of the statuses (spec 9.2c · 3, 4.1): the watching kinds share
one table (a film has only the statuses it can be in), the game has its own.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.tracker.models import TitleKind, TitleStatus


# The words of the statuses on the card, in a row of the Список, in the bot's card and in the exports (spec 9.2c · 3,
# 4.1); a pair a table lacks reads the filter word (`cards.status_word`)
WATCHING_WORDS: Mapping[TitleStatus, str] = {
    TitleStatus.WANT: "Хочу посмотреть",
    TitleStatus.IN_PROGRESS: "Смотрю",
    TitleStatus.WAITING: "Жду новый сезон",
    TitleStatus.TO_FINISH: "Досмотреть",
    TitleStatus.WATCHED: "Посмотрел",
    TitleStatus.DROPPED: "Бросил",
}
MOVIE_WORDS: Mapping[TitleStatus, str] = {
    status: WATCHING_WORDS[status] for status in (TitleStatus.WANT, TitleStatus.WATCHED, TitleStatus.DROPPED)
}
GAME_WORDS: Mapping[TitleStatus, str] = {
    TitleStatus.WANT: "Хочу поиграть",
    TitleStatus.IN_PROGRESS: "Играю",
    TitleStatus.COMPLETED: "Прошёл",
    TitleStatus.DROPPED: "Бросил",
}


@dataclass(frozen=True)
class KindInfo:
    label: str  # «Фильм»
    plural: str  # «Фильмы»: the filter of the list
    icon: str  # in the list, on the card and at the start of an event message
    source_name: str  # the service the kind comes from, as error texts name it
    seasonal: bool  # has seasons: the status follows the owner's season marks
    local_times: bool  # the time of an episode is shown on the owner's clock (the source gives the exact moment)
    status_words: Mapping[TitleStatus, str]  # the word of each status the kind can be in: «Хочу посмотреть»
    not_out: str  # a title of the kind before its release: «Фильм ещё не вышел» (`not_out_text`)
    search_note: str = ""  # the line under the switch of the search while the kind is chosen; empty: none
    finished: TitleStatus = TitleStatus.WATCHED  # the final status «done» that `mark_watched` gives
    finish_press: str = ""  # the button of that status on the web card («Посмотрел»); empty: the status follows the marks
    start_press: str = ""  # the button of «Играю» on the web card («Начал играть»); empty: none, `mark_started` refuses
    trailer_year: bool = False  # the search of its trailer names the year: films of one name are told apart by it
    reviews: bool = False  # once out, the card has «Обзоры» beside «Трейлер»
    web_only: bool = False  # moved between statuses only on the web: the bot card offers no status buttons


KINDS: Mapping[TitleKind, KindInfo] = {
    TitleKind.MOVIE: KindInfo(
        label="Фильм",
        plural="Фильмы",
        icon="🎬",
        source_name="TMDb",
        seasonal=False,
        local_times=False,
        status_words=MOVIE_WORDS,
        not_out="Фильм ещё не вышел",
        finish_press="Посмотрел",
        trailer_year=True,
    ),
    TitleKind.SERIES: KindInfo(
        label="Сериал",
        plural="Сериалы",
        icon="📺",
        source_name="TMDb",
        seasonal=True,
        local_times=False,
        status_words=WATCHING_WORDS,
        not_out="Сериал ещё не вышел",
        search_note=(
            "Аниме лучше искать в «Аниме»: там сезоны и расписание серий точнее. "
            "Найденное здесь добавится как обычный сериал TMDb"
        ),
    ),
    TitleKind.ANIME: KindInfo(
        label="Аниме",
        plural="Аниме",
        icon="🎌",
        source_name="Shikimori",
        seasonal=True,
        local_times=True,
        status_words=WATCHING_WORDS,
        not_out="Аниме ещё не вышло",
    ),
    TitleKind.GAME: KindInfo(
        label="Игра",
        plural="Игры",
        icon="🎮",
        source_name="IGDB",
        seasonal=False,
        local_times=False,
        status_words=GAME_WORDS,
        not_out="Игра ещё не вышла",
        search_note="Игры лучше искать по-английски: по-русски IGDB находит не всё",
        finished=TitleStatus.COMPLETED,
        finish_press="Прошёл",
        start_press="Начал играть",
        reviews=True,
        web_only=True,
    ),
}


def is_seasonal(kind: TitleKind) -> bool:
    return KINDS[kind].seasonal


def not_out_text(kind: TitleKind) -> str:
    """What the owner reads after a mark the core refused (`NotReleased`), in the bot and on the web."""
    return f"{KINDS[kind].not_out} — отметить можно после выхода"


def seasonal_kinds() -> tuple[TitleKind, ...]:
    return tuple(kind for kind in TitleKind if KINDS[kind].seasonal)
