"""The look («Просмотр») of a suggestion of the Поиск that is not in the list: its cover, description, release or platforms and «Добавить в список».

`GET /search/preview?kind=…&id=…&q=…&inbox=…` (spec 9.2c · 5, section 4). A title already in the list is not looked at:
the route answers a 303 to its card (the browser keeps the search as the `Referer`, so the card says «‹ Поиск»).
Otherwise the core asks the source once (`Tracker.preview`) and the page is laid out like a card with nothing that
needs the list: the back bar «‹ Поиск» to the same search, the head card with the blurred cover, the description with
«Ещё» and «Открыть в TMDb / Shikimori / IGDB» (`card_blocks.source_link`), the card of the kind's part («Выход» or
«Платформы») and «Добавить в список», a plain form to `add_title` with `from=preview`, which answers with the search
(`search.add`). An unknown kind or an id of no source gets the message page; a source that has nothing, failed or
is not connected gets the back bar and an error or hint card with «Назад к поиску» (4.4). The `q` and `inbox` of the
address only go back with the back bar and the add.

With `variant=<number>` beside `inbox=` the look was opened from a variant of that item (spec 9.2c · 6, 4.3): it goes
back to the unfolded item («‹ Входящие»), and its add is the add of the variant (`inbox_add`), so the item stays.

With `card=<number>` and neither `q` nor `inbox` the look was opened from a follow list of that card (spec 9.2e · 1, 7.1):
«‹ <name>» and «Назад в карточку» lead to it, the form carries the number, so the add comes back there too. A title that is
not in the list any more is as no `card=` at all.

With both `q` and `card` the look was opened from a Поиск that was opened from a card (7.3): it says «‹ Поиск», goes back and
adds to the same search, which keeps `card=` and so its own back bar.
"""

from typing import NamedTuple

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse

from app.language import Phrase
from app.tracker.cards import TitleCard
from app.tracker.core import CARD_SIZE, FULL_SIZE, BadExternalId, SourceFailed, SourceNotConfigured, TitlePreview
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind
from app.web import card as card_page, card_blocks, inbox as inbox_page, pages, search, way_back
from app.web.pages import Button, Kind

BACK_WORD = Phrase("Поиск", "Search")  # «‹ Поиск»
BACK_TO_SEARCH = Phrase("Назад к поиску", "Back to search")
BACK_WORD_INBOX = Phrase("Входящие", "Inbox")
BACK_TO_INBOX = Phrase("Назад ко «Входящим»", "Back to “Inbox”")
BACK_TO_CARD = Phrase("Назад в карточку", "Back to the card")
ADD = Phrase("Добавить в список", "Add to the list")
# the message page of an unknown kind or an id of no source
NOT_FOUND_HEADING = Phrase("Не найдено", "Not found")
RELEASE_MARK = "seasons"  # the colour marks of the part's card: «Выход» as on the card, «Платформы» as on the card
PLATFORMS_MARK = "platforms"

router = APIRouter()


class _Origin(NamedTuple):
    """The page the look was opened from."""

    address: str
    word: str  # of the back bar
    caption: str  # of the button of a failure
    section: str  # the address of the page the menu marks
    add: dict[str, object] | None = None  # the add form of a variant; None: the one of the Поиск


@router.get("/search/preview", name="search_preview")
@pages.guarded
async def preview(
    request: Request, kind: str = "", id: str = "", q: str = "", inbox: str = "", variant: str = "",
    card: str = "",
) -> Response:
    """The look of the suggestion `id` of the kind's source, or the card of the title it already is."""
    chosen = search.kind_of(kind)
    item = pages.number_of(inbox)
    opener = await search.opener(request, card, q, item)
    through = search.card_passed(card, item) if q else None  # the card the search was opened from
    back = _origin(request, chosen, q, item, pages.number_of(variant), opener, through)
    if chosen is None:
        return await _missing(request, back, str(pages.NO_SUCH_KIND))
    tracker = pages.tracker_of(request)
    try:
        title_id = await tracker.known_title(chosen, id)
        if title_id is not None:
            address = search.card_address(request, title_id, None if opener is None else opener.id)
            return RedirectResponse(address, status_code=303)
        look = await tracker.preview(chosen, id)
    except KeyError:  # a kind the core has no source for
        return await _missing(request, back, str(pages.NO_SUCH_KIND))
    except BadExternalId:
        return await _missing(request, back, str(pages.NO_SUCH_NUMBER))
    except SourceNotConfigured:  # no mistake of a press: the launch settings lack the keys
        return await _failed(request, back, str(search.NOT_CONNECTED), error=False)
    except SourceFailed as exc:
        return await _failed(request, back, pages.report_source_failure(chosen, exc, "preview"))
    if look is None:
        return await _failed(request, back, pages.not_found(chosen), status_code=404)
    return await pages.page(
        request, "search_preview.html", current=back.section, back=back.address, back_word=back.word,
        **_view(request, look, _add_form(
            request, look, id, q, item, through if opener is None else opener.id
        ) if back.add is None else back.add),
    )


def _origin(
    request: Request, kind: TitleKind | None, query: str, item: int | None, variant: int | None, opener: TitleCard | None,
    through: int | None,
) -> _Origin:
    """Where the look was opened: a card (`opener`), a variant of an item of «Входящие» when both numbers are there, else
    the Поиск (`through`: the card that search was opened from)."""
    if opener is not None:
        link = way_back.to_card(request, opener)
        return _Origin(link.address, link.label, str(BACK_TO_CARD), str(request.app.url_path_for("list")))
    if item is None or variant is None:
        address = search.search_address(request, kind or search.remembered(request), query, item, through)
        return _Origin(address, str(BACK_WORD), str(BACK_TO_SEARCH), str(request.app.url_path_for("search")))
    return _Origin(
        inbox_page.item_address(request, item), str(BACK_WORD_INBOX), str(BACK_TO_INBOX), str(request.app.url_path_for("inbox")),
        {"address": str(request.app.url_path_for("inbox_add", item_id=item, number=variant)), "fields": {}},
    )


def _add_form(
    request: Request, look: TitlePreview, external_id: str, query: str, item: int | None, card: int | None
) -> dict[str, object]:
    """The add of a suggestion: the form carries what the search had and `card`, the card the look or its search was
    opened from."""
    fields = {
        "kind": look.kind.value, "external_id": external_id, "q": query, "inbox": item or "", "card": card or "",
        "from": search.FROM_PREVIEW,
    }
    return {
        "address": str(request.app.url_path_for("add_title")),
        "fields": {name: value for name, value in fields.items() if value != ""},
    }


def _view(request: Request, look: TitlePreview, add: dict[str, object]) -> dict[str, object]:
    """What the template shows of the look."""
    return {
        "look": look,
        # apart: the original name is pressed to be copied, the year is never copied; hidden when it is the name
        "original": look.original_name if look.original_name != look.name else "",
        "genres": ", ".join(look.genres),
        "icon": KINDS[look.kind].icon,
        "poster_size": CARD_SIZE,
        "full_size": FULL_SIZE,
        "overview_folds": card_page.overview_folds(look.overview),
        "source": card_blocks.source_link(request, look.source),
        "part_mark": PLATFORMS_MARK if look.part.platforms else RELEASE_MARK,
        "add": {**add, "caption": str(ADD)},
    }


async def _missing(request: Request, back: _Origin, text: str) -> Response:
    """No look can be: the message page with the button back."""
    buttons = (Button(back.address, back.caption, Kind.SECONDARY),)
    return await pages.message_page(request, str(NOT_FOUND_HEADING), text, 404, buttons=buttons)


async def _failed(request: Request, back: _Origin, text: str, *, error: bool = True, status_code: int = 200) -> Response:
    """The source could not give the look: the back bar and the card of the sentence with the button back."""
    return await pages.page(
        request, "search_preview.html", status_code=status_code, current=back.section, back=back.address,
        back_word=back.word, look=None, text=text, error=error, back_caption=back.caption,
    )

