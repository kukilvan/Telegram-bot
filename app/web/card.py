"""The card of a title: its details, the marks of seasons and platforms, «Следить» at a row of a follow list, the buttons.

The page (spec 9.2c · 3): the back bar «‹ <page>» with «⋯», the head card under the blurred cover of the poster (the
status pill in the kind's word and the status note under it, `status_notes`, on the owner's clock), each block
a card of its own with its colour mark, the actions card with the main button, the menu «⋯» («Открыть в …», «Удалить») and
the question of the deletion as HTML popovers. Where «‹» leads is `way_back`.
The blocks that depend on the kind (the films of a franchise, the platforms, the line of an expansion, the follow lists, the
source link) are made in `card_blocks`.
The row «Трейлер» · «Обзоры» of the head card holds addresses of YouTube from the start; while the source of the title has
not been asked, the page asks `card_trailer` for the found video, which never answers with an error (spec 6.2 of part 2 of 9.2e).
«Открыть в PlayStation Store» holds the store's own address in the same way: the page asks `card_playstation` whether the
store has the concept (KI-37); a redirect of ours leaves an empty page on the iPhone (KI-108).
Every press asks the core and answers with the whole card fresh
(HTMX puts it in the place of the old one; a plain form gets a redirect to the card). The buttons follow the table of
kinds and the status (table 4.3 of the spec of part 5.2, 9.2 of the spec of part 6.1); what the card holds, its data
decide: the template compares no kind and no status."""

import logging
from collections.abc import Awaitable, Callable
from datetime import tzinfo
from typing import NamedTuple

from fastapi import APIRouter, Form, Request, Response

from app.language import Phrase, say
from app.tracker.cards import PLAYSTATION_LABEL, TitleCard, status_word
from app.tracker import scores, status_notes
from app.tracker.core import (
    CARD_SIZE, FULL_SIZE, CannotScore, NotReleased, ScoreView, Tracker, UnknownPlatform, UnknownSeason, UnknownTitle,
    ZogPageRefused,
)
from app.tracker.kinds import KINDS, is_seasonal, not_out_text
from app.tracker.models import ARCHIVE_STATUSES, TitleStatus
from app.tracker.moment_words import format_date
from app.tracker.season_words import season_parts
from app.web import card_blocks, pages, way_back
from app.web.card_blocks import FollowError, ZogError
from app.web.card_blocks import address as _address
from app.web.score_choices import NO_SUCH_SCORE, ScoreChoice, score_choices, score_of

NOT_IN_LIST = Phrase("Этого тайтла нет в списке", "This title is not in the list")
ALREADY_GONE = Phrase("Этого тайтла уже нет в списке", "This title is not in the list anymore")
SEASON_GONE = Phrase("Этого сезона больше нет — карточка обновлена", "This season is gone — the card is updated")
PLATFORM_GONE = Phrase(
    "Этой платформы у игры больше нет — карточка обновлена", "The game no longer has this platform — the card is updated"
)
CANNOT_SCORE = Phrase(
    "Оценку ставят только просмотренному — карточка обновлена", "Only a watched title can be scored — the card is updated"
)
BY_SEASONS = Phrase("По сезонам", "Season average")
CLOSED_NOTE = Phrase(
    "Все вышедшие сезоны просмотрены, сериал закрыт. Чтобы вернуть его в список, снимите галочку сезона",
    "All released seasons are watched and the series has ended. To bring it back to the list, uncheck a season",
)

OVERVIEW_FOLD = 240  # a longer description is folded to three lines with «Ещё»
RELEASE_ROWS = (Phrase("В кино", "In cinemas"), Phrase("Цифровой релиз", "Digital release"))  # «Выход» of a film
NOT_SET = Phrase("не объявлен", "not announced")  # under a row of «Выход» without its date
SEASONS_MARK = "seasons"  # the codes of the colour marks of the blocks (spec 9.2c · 3, 2.9); the style knows them
FILMS_MARK = "films"
# The drawing of each status in its pill (spec 9.2c · 3, 4.2)
STATUS_ICONS = {
    TitleStatus.WANT: "bookmark",
    TitleStatus.IN_PROGRESS: "play",
    TitleStatus.WAITING: "clock",
    TitleStatus.TO_FINISH: "pause",
    TitleStatus.WATCHED: "check",
    TitleStatus.COMPLETED: "check",
    TitleStatus.DROPPED: "cross",
}

router = APIRouter()
refreshing = pages.guarded_with_refresh("card", "title_id")  # an unexpected error on the card ends in «Обновить»


class ScoreField(NamedTuple):
    """The drop-down list of a score: a film, a season or a series. It saves when a choice is made."""

    address: str  # where the choice is sent
    choices: list[ScoreChoice]
    note: str  # under the list; empty: nothing


class SeasonLine(NamedTuple):
    id: int  # the record of the season: the mark is sent with it, so a renumbered anime season keeps its mark
    label: str  # «Сезон 3, часть 1», in bold
    detail: str  # under it: «Магическая битва · вышло 12 из 12», «анонсирован»
    pill: str  # the premiere of an announced season at the right: «8 июля 2027»; empty: none
    watched: bool
    can_mark: bool  # a season with nothing out has no mark
    address: str  # where the mark is sent
    score: ScoreField | None  # only a season with its mark has one


class Row(NamedTuple):
    """A row of «Выход»: the name in bold, a muted line under it, a date in a pill at the right."""

    name: str
    detail: str  # empty: none
    pill: str  # empty: none


class Action(NamedTuple):
    """A button of the actions card: the main one (the step forward) is filled, the others secondary."""

    caption: str
    address: str
    main: bool


class StatusPill(NamedTuple):
    word: str
    icon: str  # the name of its drawing in `icons.html`
    css: str  # «status-want»: the colour of the status


def _kind_line(card: TitleCard) -> str:
    """«🎬 Фильм · 2026 · Драма, фантастика»."""
    kind = KINDS[card.kind]
    parts = [f"{kind.icon} {kind.label}"]
    if card.year:
        parts.append(str(card.year))
    if card.genres:
        parts.append(", ".join(card.genres))
    return " · ".join(parts)


def _season_score(request: Request, title_id: int, season_id: int, current: int | None) -> ScoreField:
    address = _address(request, "card_season_score", title_id=title_id, season_id=season_id)
    return ScoreField(address, score_choices(current, "—"), "")


def _title_score(request: Request, card: TitleCard, view: ScoreView) -> ScoreField:
    """The score of the title. A series or an anime has «По сезонам: 9−» first: choosing it takes its own score off, and
    the average of the seasons shows again."""
    address = _address(request, "card_score", title_id=card.id)
    if not is_seasonal(card.kind):
        return ScoreField(address, score_choices(view.own, "—"), "")
    mean = say("пока нет", "none yet") if view.average is None else scores.label(scores.rounded(view.average))
    note = say("среднее по сезонам", "average of the seasons") if view.own is None else ""
    return ScoreField(address, score_choices(view.own, f"{BY_SEASONS}: {mean}"), note)


def overview_folds(overview: str) -> bool:
    """A description longer than `OVERVIEW_FOLD` characters is folded (one of exactly that many is not): the card's and
    the look's."""
    return len(overview) > OVERVIEW_FOLD


def _release_rows(card: TitleCard) -> list[Row]:
    """«Выход» of a film: «В кино» and «Цифровой релиз», each with its date in a pill or «не объявлен» under it."""
    return [
        Row(str(RELEASE_ROWS[number]), "" if day else str(NOT_SET), format_date(day) if day else "")
        for number, day in enumerate((card.theatrical_date, card.digital_date))
    ]


def _seen(out: list) -> str:
    """«посмотрено 2 из 4» over the seasons with something out; empty without one."""
    if not out:
        return ""
    watched = sum(row.watched for row in out)
    return say(f"посмотрено {watched} из {len(out)}", f"{watched} of {len(out)} watched")


def _actions(request: Request, card: TitleCard) -> list[Action]:
    """The status buttons by the table of kinds and the status (9.2 of the spec of part 6.1): «Начал играть» from «Хочу»;
    the button of the final status from «Хочу» and «В процессе»; «Бросил» out of the archive; «Вернуть в список» from
    «Бросил» and from the final status of a kind with its button (a series that is «Просмотрено» comes back by taking a
    mark off: its marks gave it that status). Before the release (`card.released`: nothing of the title is out) there is
    no status button at all (the title can only be deleted, in «⋯»); a kind with «Начал играть» is dropped only once
    started. The main one is the step forward (spec 9.2c · 3, 2.7): «Начал
    играть», else the final button, else «Вернуть в список»."""
    kind = KINDS[card.kind]
    shown: list[tuple[str, str]] = []
    if card.status == TitleStatus.WANT and kind.start_press and card.released:
        shown.append((str(kind.start_press), "card_started"))
    if card.status in (TitleStatus.WANT, TitleStatus.IN_PROGRESS) and kind.finish_press and card.released:
        shown.append((str(kind.finish_press), "card_watched"))
    started = card.status != TitleStatus.WANT or not kind.start_press  # a game is dropped only after «Начал играть»
    if card.status not in ARCHIVE_STATUSES and card.released and started:
        shown.append((say("Бросил", "Dropped"), "card_dropped"))
    if card.status == TitleStatus.DROPPED or bool(kind.finish_press and card.status == kind.finished):
        shown.append((say("Вернуть в список", "Back to the list"), "card_restore"))
    forward = next((name for _, name in shown if name != "card_dropped"), "")
    return [Action(caption, _address(request, name, title_id=card.id), name == forward) for caption, name in shown]


def _status(card: TitleCard) -> StatusPill:
    return StatusPill(status_word(card.kind, card.status), STATUS_ICONS[card.status], f"status-{card.status.value}")


async def _owner_zone(request: Request) -> tzinfo | None:
    """The owner's zone for the status note, read where it is used (rule 2). A failure does not take the card down: the
    day is then on the UTC clock."""
    try:
        return (await pages.tracker_of(request).delivery_rules()).tz
    except Exception as exc:
        logging.warning("web: the owner's zone for the status note cannot be read: %r", exc)
        return None


def _view(
    request: Request, card: TitleCard, tz: tzinfo | None, notice: str = "", follow_error: FollowError = FollowError(),
    zog_error: ZogError = ZogError(),
) -> dict[str, object]:
    """What the card template shows, in the words of the page; the template compares no kind and no status. `tz`: the
    owner's zone (the status note)."""
    seasonal = is_seasonal(card.kind)
    platforms = card_blocks.platforms(request, card)
    follow_blocks = card_blocks.follow_blocks(request, card, pages.context_of(request).now(), follow_error)
    if follow_error.text and not any(block.error for block in follow_blocks):  # no block to say it
        notice = notice or follow_error.text
    seasons = []
    for row in card.season_rows:
        parts = season_parts(row, card.tz)
        seasons.append(SeasonLine(
            row.id, parts.label, parts.detail, parts.pill, row.watched, row.can_mark,
            _address(request, "card_season", title_id=card.id, season_id=row.id),
            _season_score(request, card.id, row.id, row.score) if row.watched else None,
        ))
    out = [row for row in card.season_rows if row.can_mark]
    show: dict[str, object] = {
        "card": card,
        "card_notice": notice,
        "poster_size": CARD_SIZE,
        "full_size": FULL_SIZE,
        "icon": KINDS[card.kind].icon,
        "kind_line": _kind_line(card),
        "status": _status(card),
        "status_note": status_notes.note(card, tz),  # the line under the pill (spec 9.2c · 3, 4.3); empty: none
        "seasonal": seasonal,
        "score": None if card.score is None else _title_score(request, card, card.score),
        "overview_folds": overview_folds(card.overview),
        "videos": card.videos,  # «Трейлер» and «Обзоры» as the core gave them
        "trailer_address": _address(request, "card_trailer", title_id=card.id),
        "seasons": seasons,
        "seen": _seen(out),
        "mark_all": any(r.can_mark and not r.watched for r in card.season_rows),
        "films": card_blocks.film_rows(request, card),
        "seasons_mark": SEASONS_MARK,
        "films_mark": FILMS_MARK,
        "platforms": platforms,
        "platforms_hint": str(card_blocks.PLATFORMS_HINT),
        "russian": card.russian,  # the block «Русский язык» as the core gave it: the line and the hints of a game
        "zog": card_blocks.zog_form(request, card, zog_error),  # its form «Страница на ZoG»; None — the game has none
        "steam": card.steam,  # the block «Steam» as the core gave it: only a game that prices are told about has one
        "release": [] if seasonal or platforms is not None else _release_rows(card),
        "actions": _actions(request, card),
        "closed_note": str(CLOSED_NOTE) if seasonal and card.status == TitleStatus.WATCHED else "",
        "parent": card_blocks.parent_of(request, card),
        "follow_blocks": follow_blocks,
        "source": card_blocks.source_link(request, card.source),
        "released_address": _address(request, "card_released_watched", title_id=card.id),
        "delete_address": _address(request, "card_delete", title_id=card.id),
    }
    return show


async def _fresh_card(
    request: Request, title_id: int, notice: str = "", follow_error: FollowError = FollowError(),
    zog_error: ZogError = ZogError(),
) -> Response:
    """The block of the card as it is in the database now; the title may be gone meanwhile."""
    card = await pages.tracker_of(request).title_card(title_id) if pages.is_id(title_id) else None
    if card is None:
        return await pages.title_gone(request)
    view = _view(request, card, await _owner_zone(request), notice, follow_error, zog_error)
    return pages.fragment(request, "card_body.html", **view)


async def _press(
    request: Request, title_id: int, act: Callable[[Tracker], Awaitable[object]], *, refused: str = "", typed: str = ""
) -> Response:
    """A press on the card: `act` asks the core. The title gone is the fragment of 1.4; a season or a platform that is
    gone, a score nobody can set now or one off the scale (`refused`: the core is not asked), a status mark of a title
    that is not out is the fresh card with a line about it. A link of the form «Страница на ZoG» the core refuses
    (`typed`: what the owner typed) is the error under its field, the text staying in it."""
    if not pages.is_id(title_id):
        return await pages.title_gone(request)
    notice = refused
    zog_error = ZogError()
    if not refused:
        try:
            await act(pages.tracker_of(request))
        except UnknownTitle:
            return await pages.title_gone(request)
        except UnknownSeason:
            notice = str(SEASON_GONE)
        except UnknownPlatform:
            notice = str(PLATFORM_GONE)
        except CannotScore:
            notice = str(CANNOT_SCORE)
        except NotReleased as early:
            notice = not_out_text(early.kind)
        except ZogPageRefused as no_good:
            zog_error = ZogError(typed, no_good.text)
    if (notice or zog_error.text) and not pages.is_htmx(request):
        pages.notify(request, notice or zog_error.text)
    address = _address(request, "card", title_id=title_id)
    return await pages.answer(request, address, lambda: _fresh_card(request, title_id, notice, zog_error=zog_error))


@router.get("/titles/{title_id:int}", name="card")
@refreshing
async def show_card(request: Request, title_id: int) -> Response:
    card = await pages.tracker_of(request).title_card(title_id) if pages.is_id(title_id) else None
    if card is None:
        return await pages.title_gone(request, str(NOT_IN_LIST))
    view = _view(request, card, await _owner_zone(request))
    back = await way_back.of_card(request, card)
    return await pages.page(request, "card.html", current=_address(request, "list"), back=back, **view)


def _of_season(season_id: int, act: Callable[[Tracker], Awaitable[object]]) -> Callable[[Tracker], Awaitable[object]]:
    """`act` for a season of the title: a number too long for a season of ours is a season that is gone (KI-25)."""

    async def checked(tracker: Tracker) -> object:
        if not pages.is_id(season_id):
            raise UnknownSeason(season_id)
        return await act(tracker)

    return checked


async def _quietly(
    request: Request, title_id: int, ask: Callable[[Tracker, int], Awaitable[str | None]]
) -> str | None:
    """The address a shown card asks the core for (`ask`), None — nothing new. An error nobody expected goes to the log and
    is None too: the owner pressed nothing, and the button in the card works. The answer renews no session cookie: it can
    come seconds later, and would put back the session as it was before a press made meanwhile."""
    request.session.modified = False
    if not pages.is_id(title_id):
        return None
    try:
        return await ask(pages.tracker_of(request), title_id)
    except Exception:
        logging.exception("web: an error while the card of title %s asked for an address", title_id)
        return None


@router.get("/titles/{title_id:int}/playstation", name="card_playstation")
async def find_playstation(request: Request, title_id: int) -> Response:
    """«Открыть в PlayStation Store» for a card already on the screen: the core checks the page of the game's concept (one
    `HEAD`, kept a day), and the answer is the same button with the page, or with the search when the store has no such
    concept (KI-37). A title that is gone, no game, a game without the link or an error: 204, as `card_trailer`."""
    url = await _quietly(request, title_id, Tracker.playstation_link)
    if url is None:
        return Response(status_code=204)
    store = card_blocks.StoreLine(str(PLAYSTATION_LABEL), url, _address(request, "card_playstation", title_id=title_id))
    return pages.fragment(request, "store_link.html", store=store)


@router.get("/titles/{title_id:int}/trailer", name="card_trailer")
async def find_trailer(request: Request, title_id: int) -> Response:
    """The button «Трейлер» with the found video in it, for a card already on the screen. Nothing new to say (the title is
    gone, the source failed or was silent for 10 s) or an error nobody expected: 204, HTMX changes nothing and the search
    stays in the button. The owner did not press anything, so no notice and no error page."""
    link = await _quietly(request, title_id, Tracker.trailer_link)
    if link is None:
        return Response(status_code=204)
    return pages.fragment(request, "trailer_link.html", trailer=link)


@router.post("/titles/{title_id:int}/seasons/{season_id:int}", name="card_season")
@refreshing
async def mark_season(request: Request, title_id: int, season_id: int, watched: str = Form("")) -> Response:
    """The check mark of a season, by the record of the season (not its number, which an anime season may lose): the
    state it is in after the press (the box is checked or not), not a switch, so a double click or a second tab gives
    what the screen shows."""
    act = _of_season(season_id, lambda tracker: tracker.set_season_watched(title_id, season_id, watched == "1"))
    return await _press(request, title_id, act)


@router.post("/titles/{title_id:int}/platforms/{platform}", name="card_platform")
@refreshing
async def mark_platform(request: Request, title_id: int, platform: str, playing: str = Form("")) -> Response:
    """The mark «играю здесь» of a platform of a game: like the mark of a season, the state after the press, not a
    switch. The core knows which platforms the game has: anything else is a platform that is gone."""
    mark = playing == "1"
    return await _press(request, title_id, lambda tracker: tracker.set_platform_playing(title_id, platform, mark))


@router.post("/titles/{title_id:int}/score", name="card_score")
@refreshing
async def score_title(request: Request, title_id: int, score: str = Form("")) -> Response:
    """The score of the title from its list (nothing: its own score off). The list saves when a choice is made."""
    try:
        step = score_of(score)
    except ValueError:
        return await _press(request, title_id, _nothing, refused=str(NO_SUCH_SCORE))
    return await _press(request, title_id, lambda tracker: tracker.set_title_score(title_id, step))


@router.post("/titles/{title_id:int}/seasons/{season_id:int}/score", name="card_season_score")
@refreshing
async def score_season(request: Request, title_id: int, season_id: int, score: str = Form("")) -> Response:
    """The score of a season, by the record of the season, from the list beside its mark."""
    try:
        step = score_of(score)
    except ValueError:
        return await _press(request, title_id, _nothing, refused=str(NO_SUCH_SCORE))
    act = _of_season(season_id, lambda tracker: tracker.set_season_score(title_id, season_id, step))
    return await _press(request, title_id, act)


async def _nothing(tracker: Tracker) -> None:
    """The act of a press the core is not asked about."""


@router.post("/titles/{title_id:int}/released-watched", name="card_released_watched")
@refreshing
async def mark_all_released(request: Request, title_id: int) -> Response:
    return await _press(request, title_id, lambda tracker: tracker.mark_all_released(title_id))


@router.post("/titles/{title_id:int}/started", name="card_started")
@refreshing
async def mark_started(request: Request, title_id: int) -> Response:
    """«Начал играть»; a kind without that button, or a title not in «Хочу», changes nothing."""
    return await _press(request, title_id, lambda tracker: tracker.mark_started(title_id))


@router.post("/titles/{title_id:int}/watched", name="card_watched")
@refreshing
async def mark_watched(request: Request, title_id: int) -> Response:
    """The button of the final status: «Посмотрел» of a film, «Прошёл» of a game (the table of kinds decides)."""
    return await _press(request, title_id, lambda tracker: tracker.mark_watched(title_id))


@router.post("/titles/{title_id:int}/dropped", name="card_dropped")
@refreshing
async def mark_dropped(request: Request, title_id: int) -> Response:
    return await _press(request, title_id, lambda tracker: tracker.mark_dropped(title_id))


@router.post("/titles/{title_id:int}/restore", name="card_restore")
@refreshing
async def restore(request: Request, title_id: int) -> Response:
    return await _press(request, title_id, lambda tracker: tracker.restore_title(title_id))


@router.post("/titles/{title_id:int}/follow", name="card_follow")
@refreshing
async def follow(
    request: Request, title_id: int, kind: str = Form(""), external_id: str = Form(""), block: str = Form("")
) -> Response:
    """«Следить» at a row of a block of the card (the sequel of a watched film, an expansion or a game of the series of a
    game): the title joins the list and the owner stays on this card, where the row now says «В списке» (several can be
    followed one after another). What went wrong is a line in the block the press came from."""
    if not pages.is_id(title_id):
        return await pages.title_gone(request)
    error = await pages.try_follow(request, kind, external_id)
    if error and not pages.is_htmx(request):
        pages.notify(request, error)
    address = _address(request, "card", title_id=title_id)
    return await pages.answer(request, address, lambda: _fresh_card(request, title_id, follow_error=FollowError(block, error)))


@router.post("/titles/{title_id:int}/zog", name="card_zog")
@refreshing
async def save_zog_page(request: Request, title_id: int, link: str = Form("")) -> Response:
    """«Сохранить» of «Страница на ZoG»: the core reads the link and asks the page once (up to 10 s). A link that is no
    good is the error under the field with the typed text in it; a game that left «Хочу» and «В процессе» gets the card
    without the form."""
    return await _press(request, title_id, lambda tracker: tracker.set_zog_page(title_id, link), typed=link)


@router.post("/titles/{title_id:int}/zog/reject", name="card_zog_reject")
@refreshing
async def reject_zog_page(request: Request, title_id: int) -> Response:
    """«Не та игра»: the game has no page on ZoG until the owner saves a link."""
    return await _press(request, title_id, lambda tracker: tracker.reject_zog_page(title_id))


@router.post("/titles/{title_id:int}/delete", name="card_delete")
@refreshing
async def delete(request: Request, title_id: int) -> Response:
    """After the owner said «Да, удалить» on the page: on to the list, with a line about what happened."""
    try:
        if not pages.is_id(title_id):
            raise UnknownTitle(title_id)
        result = await pages.tracker_of(request).delete_title(title_id)
    except UnknownTitle:
        pages.notify(request, str(ALREADY_GONE))
    else:
        pages.notify(request, say(f"Удалено: «{result.name}»", f"Deleted: “{result.name}”"))
    return pages.go(request, _address(request, "list"))
