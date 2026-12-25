"""What each kind of title is for the owner: one table, so a new kind cannot be added half-way.

A property that depends on the kind (its label, icon, the source it comes from, whether it has
seasons, the words of its statuses, its final status and the buttons of its statuses, how a refused mark of a title not
out reads, what its trailer is searched by, whether it has reviews) is read from `KINDS`, never decided by an `if` on the kind. Pure data, no database. The words of the statuses (spec 9.2c · 3, 4.1): the watching kinds share
one table (a film has only the statuses it can be in), the game has its own. The words are phrases in both languages
(`app/language.py`): take one through `str()`, an f-string or a template.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.language import Phrase, say
from app.tracker.models import TitleKind, TitleStatus


# The words of the statuses on the card, in a row of the Список, in the bot's card and in the exports (spec 9.2c · 3,
# 4.1); a pair a table lacks reads the filter word (`cards.status_word`)
WATCHING_WORDS: Mapping[TitleStatus, Phrase] = {
    TitleStatus.WANT: Phrase("Хочу посмотреть", "Want to watch"),
    TitleStatus.IN_PROGRESS: Phrase("Смотрю", "Watching"),
    TitleStatus.WAITING: Phrase("Жду новый сезон", "Waiting for a new season"),
    TitleStatus.TO_FINISH: Phrase("Досмотреть", "To finish"),
    TitleStatus.WATCHED: Phrase("Посмотрел", "Watched"),
    TitleStatus.DROPPED: Phrase("Бросил", "Dropped"),
}
MOVIE_WORDS: Mapping[TitleStatus, Phrase] = {
    status: WATCHING_WORDS[status] for status in (TitleStatus.WANT, TitleStatus.WATCHED, TitleStatus.DROPPED)
}
GAME_WORDS: Mapping[TitleStatus, Phrase] = {
    TitleStatus.WANT: Phrase("Хочу поиграть", "Want to play"),
    TitleStatus.IN_PROGRESS: Phrase("Играю", "Playing"),
    TitleStatus.COMPLETED: Phrase("Прошёл", "Completed"),
    TitleStatus.DROPPED: Phrase("Бросил", "Dropped"),
}


@dataclass(frozen=True)
class KindInfo:
    label: Phrase  # «Фильм»
    plural: Phrase  # «Фильмы»: the filter of the list
    icon: str  # in the list, on the card and at the start of an event message
    source_name: str  # the service the kind comes from, as error texts name it
    seasonal: bool  # has seasons: the status follows the owner's season marks
    local_times: bool  # the time of an episode is shown on the owner's clock (the source gives the exact moment)
    status_words: Mapping[TitleStatus, Phrase]  # the word of each status the kind can be in: «Хочу посмотреть»
    not_out: Phrase  # a title of the kind before its release: «Фильм ещё не вышел» (`not_out_text`)
    search_note: Phrase | str = ""  # the line under the switch of the search while the kind is chosen; empty: none
    finished: TitleStatus = TitleStatus.WATCHED  # the final status «done» that `mark_watched` gives
    finish_press: Phrase | str = ""  # the button of that status on the web card («Посмотрел»); empty: the status follows the marks
    start_press: Phrase | str = ""  # the button of «Играю» on the web card («Начал играть»); empty: none, `mark_started` refuses
    trailer_year: bool = False  # the search of its trailer names the year: films of one name are told apart by it
    reviews: bool = False  # once out, the card has «Обзоры» beside «Трейлер»
    web_only: bool = False  # moved between statuses only on the web: the bot card offers no status buttons


KINDS: Mapping[TitleKind, KindInfo] = {
    TitleKind.MOVIE: KindInfo(
        label=Phrase("Фильм", "Film"),
        plural=Phrase("Фильмы", "Films"),
        icon="🎬",
        source_name="TMDb",
        seasonal=False,
        local_times=False,
        status_words=MOVIE_WORDS,
        not_out=Phrase("Фильм ещё не вышел", "The film is not out yet"),
        finish_press=Phrase("Посмотрел", "Watched"),
        trailer_year=True,
    ),
    TitleKind.SERIES: KindInfo(
        label=Phrase("Сериал", "Series"),
        plural=Phrase("Сериалы", "Series"),
        icon="📺",
        source_name="TMDb",
        seasonal=True,
        local_times=False,
        status_words=WATCHING_WORDS,
        not_out=Phrase("Сериал ещё не вышел", "The series is not out yet"),
        search_note=Phrase(
            "Аниме лучше искать в «Аниме»: там сезоны и расписание серий точнее. "
            "Найденное здесь добавится как обычный сериал TMDb",
            "Anime is better searched under “Anime”: its seasons and episode dates are more exact there. "
            "What is found here is added as an ordinary TMDb series",
        ),
    ),
    TitleKind.ANIME: KindInfo(
        label=Phrase("Аниме", "Anime"),
        plural=Phrase("Аниме", "Anime"),
        icon="🎌",
        source_name="Shikimori",
        seasonal=True,
        local_times=True,
        status_words=WATCHING_WORDS,
        not_out=Phrase("Аниме ещё не вышло", "The anime is not out yet"),
    ),
    TitleKind.GAME: KindInfo(
        label=Phrase("Игра", "Game"),
        plural=Phrase("Игры", "Games"),
        icon="🎮",
        source_name="IGDB",
        seasonal=False,
        local_times=False,
        status_words=GAME_WORDS,
        not_out=Phrase("Игра ещё не вышла", "The game is not out yet"),
        search_note=Phrase(
            "Игры лучше искать по-английски: по-русски IGDB находит не всё",
            "Games are better searched in English: IGDB does not find all of them in Russian",
        ),
        finished=TitleStatus.COMPLETED,
        finish_press=Phrase("Прошёл", "Completed"),
        start_press=Phrase("Начал играть", "Started playing"),
        reviews=True,
        web_only=True,
    ),
}


def is_seasonal(kind: TitleKind) -> bool:
    return KINDS[kind].seasonal


def not_out_text(kind: TitleKind) -> str:
    """What the owner reads after a mark the core refused (`NotReleased`), in the bot and on the web."""
    return say(
        f"{KINDS[kind].not_out} — отметить можно после выхода", f"{KINDS[kind].not_out} — it can be marked after the release"
    )


def seasonal_kinds() -> tuple[TitleKind, ...]:
    return tuple(kind for kind in TitleKind if KINDS[kind].seasonal)
