"""Dates and moments in words for the owner (pure): «15 декабря 2026», «пн, 12 окт», «сегодня в 07:58», «вчера в 18:32».

Also «4 ноября в 07:58» and «4 ноября 2025 в 07:58»; the words of the date lines of the Лента («Среда», «пт, 5 декабря»,
«9 янв»); the short words of the date pill of the Список («завтра», «18 дек», «12 мар 2027», «янв 2027», «1 кв. 2027»);
the owner's clock of a stored moment (`local_moment`) and the one rule of how the moment of an episode reads
(`episode_when`).

One home for everything that names a day or a time — the cards, the Feed, the messages, the copies of the database and
the last Russian check of a game (rule 7, so all of them reach it without the database). The words of a release still to
come at a suggestion of the Поиск («выйдет 18 дек», «выйдет в 1 кв. 2027»: `release_ahead`) use the words of that pill.
"""

from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import TYPE_CHECKING

from app.tracker.models import EpisodeTiming
from app.tracker.seasons import Episode

if TYPE_CHECKING:  # `release_dates` names its dates with the words of this module
    from app.tracker.release_dates import ReleaseDate

_WEEKDAYS = ("пн", "вт", "ср", "чт", "пт", "сб", "вс")
_WEEKDAY_NAMES = ("Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье")

_MONTHS = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)
_MONTH_NAMES = (  # the nominative: a month alone
    "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
)
_SHORT_MONTHS = ("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")
_SHORT_MONTH_NAMES = ("янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")  # a month alone
NOT_ANNOUNCED = "не объявлена"


def month_name(month: int) -> str:
    """«январь»: a month by its number in the nominative, as an approximate date and the heading of a month name it."""
    return _MONTH_NAMES[month - 1]


def format_date(value: date | None) -> str:
    return f"{value.day} {_MONTHS[value.month - 1]} {value.year}" if value else NOT_ANNOUNCED


def format_short_date(value: date) -> str:
    """«15 дек 2026»: the form used when two dates stand side by side."""
    return f"{value.day} {_SHORT_MONTHS[value.month - 1]} {value.year}"


def format_weekday_date(value: date) -> str:
    """«пн, 12 окт»: a near day, as the next episode is announced."""
    return f"{_WEEKDAYS[value.weekday()]}, {value.day} {_SHORT_MONTHS[value.month - 1]}"


def format_weekday_day(value: date) -> str:
    """«пт, 5 декабря»: the small word of a date line of the Лента beside «Сегодня», «Завтра», «Вчера»."""
    return f"{_WEEKDAYS[value.weekday()]}, {value.day} {_MONTHS[value.month - 1]}"


def weekday_name(value: date) -> str:
    """«Среда»: the big word of a date line of the Лента for any other day."""
    return _WEEKDAY_NAMES[value.weekday()]


def past_day_words(day: date, today: date) -> tuple[str, str]:
    """The big and the small word of the date line of a day that came, in the Лента («Недавно») and in «Входящие»:
    «Сегодня» · «пт, 5 декабря», «Вчера» · «чт, 4 декабря», for the 5 days before them «Среда» · «3 декабря», then
    «3 ноября» · «вт», and with the year in another year: «3 ноября 2025» · «пн»."""
    ago = (today - day).days
    if ago == 0:
        return "Сегодня", format_weekday_day(day)
    if ago == 1:
        return "Вчера", format_weekday_day(day)
    if ago <= 6:
        return weekday_name(day), format_day_month(day)
    return format_day_month(day) if day.year == today.year else format_date(day), _WEEKDAYS[day.weekday()]


def format_short_day(value: date) -> str:
    """«9 янв»: the day of an exact date in a pill of «Позже», without the year."""
    return f"{value.day} {_SHORT_MONTHS[value.month - 1]}"


def format_near_day(value: date, today: date) -> str:
    """The exact day of a date pill of the Список, against the owner's `today`: «сегодня», «завтра», «18 дек» this year,
    «12 мар 2027» another year."""
    if value == today:
        return "сегодня"
    if value == today + timedelta(days=1):
        return "завтра"
    return format_short_day(value) if value.year == today.year else format_short_date(value)


def format_short_month(month: int, year: int) -> str:
    """«янв 2027», «май 2027»: a release known by its month, in a date pill of the Список."""
    return f"{_SHORT_MONTH_NAMES[month - 1]} {year}"


def format_short_quarter(quarter: int, year: int) -> str:
    """«1 кв. 2027»: a release known by its quarter, in a date pill of the Список."""
    return f"{quarter} кв. {year}"


def release_ahead(released: "ReleaseDate", today: date) -> str:
    """«выйдет 18 дек», «выйдет 12 мар 2027», «выйдет в янв 2027», «выйдет в 1 кв. 2027», «выйдет в 2028»: a release of
    a suggestion that is still to come by the owner's `today` (spec 9.2c · 5, 3.3). A day after today, a month, a quarter
    or a year after this one; today or before, this month, quarter or year, or no date: empty (the row shows the year)."""
    year = released.year
    if year is None:
        return ""
    if released.day is not None:
        day = date(year, released.month, released.day)
        if day <= today:
            return ""
        return f"выйдет {format_short_day(day) if year == today.year else format_short_date(day)}"
    if released.month is not None:
        later = (year, released.month) > (today.year, today.month)
        return f"выйдет в {format_short_month(released.month, year)}" if later else ""
    if released.quarter is not None:
        later = (year, released.quarter) > (today.year, (today.month - 1) // 3 + 1)
        return f"выйдет в {format_short_quarter(released.quarter, year)}" if later else ""
    return f"выйдет в {year}" if year > today.year else ""


def local_moment(moment: datetime, tz: tzinfo | None) -> datetime:
    """A naive UTC moment as the owner's clock shows it (naive); without a time zone it stays as it is."""
    if tz is None:
        return moment
    return moment.replace(tzinfo=timezone.utc).astimezone(tz).replace(tzinfo=None)


def episode_when(episode: Episode, tz: tzinfo | None) -> tuple[date, time | None]:
    """The day and the hour of a dated episode; `tz`: the owner's zone for a kind with local times (anime), else None.
    The hour only for an exact moment with a zone; the day on the owner's clock, but a day-only one as stored."""
    if tz is None or episode.timing == EpisodeTiming.DAY:
        return episode.air_at.date(), None
    local = local_moment(episode.air_at, tz)
    return local.date(), local.time() if episode.timing == EpisodeTiming.EXACT else None


def format_episode_when(episode: Episode, tz: tzinfo | None) -> str:
    """«пн, 12 окт»; with the hour where `episode_when` gives one: «пн, 12 окт в 18:00»."""
    day, hour = episode_when(episode, tz)
    return format_weekday_date(day) + (f" в {hour:%H:%M}" if hour is not None else "")


def format_past_moment(moment: datetime, now: datetime) -> str:
    """When something last happened, on the owner's clock (both moments aware, in the same zone): «в 14:05» today,
    «вчера в 23:10», «26 окт в 09:05» before that, «26 окт 2025 в 09:05» in another year."""
    local = moment.astimezone(now.tzinfo)
    days = (now.date() - local.date()).days
    if days <= 0:
        return f"в {local:%H:%M}"
    if days == 1:
        return f"вчера в {local:%H:%M}"
    day = f"{local.day} {_SHORT_MONTHS[local.month - 1]}"
    return f"{day} {local.year} в {local:%H:%M}" if local.year != now.year else f"{day} в {local:%H:%M}"


def format_month_year(month: int, year: int) -> str:
    """«марта 2027»: a month known without its day, as «с марта 2027» reads (the start of a season in the look)."""
    return f"{_MONTHS[month - 1]} {year}"


def format_day_month(value: date) -> str:
    """«27 марта»: the day a part starts, as the card says «часть 2 — с 27 марта»."""
    return f"{value.day} {_MONTHS[value.month - 1]}"


def moment_in_words(moment: datetime, now: datetime) -> str:
    """`moment` (naive, on the owner's wall clock) in words, counted against `now`, the owner's wall clock (naive). Today and yesterday
    are named by the day on that clock; another day gives its date, with the year when it is not this year's. Both are on
    the same wall clock: a stored moment goes through `local_moment` (a copy's through `DeliveryRules.local`) first."""
    today = now.date()
    day = moment.date()
    clock = moment.strftime("%H:%M")
    if day == today:
        return f"сегодня в {clock}"
    if day == today - timedelta(days=1):
        return f"вчера в {clock}"
    year = "" if day.year == today.year else f" {day.year}"
    return f"{format_day_month(day)}{year} в {clock}"
