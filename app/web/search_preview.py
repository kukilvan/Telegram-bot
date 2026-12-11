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
"""

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse

from app.tracker.core import CARD_SIZE, BadExternalId, SourceFailed, SourceNotConfigured, TitlePreview
from app.tracker.kinds import KINDS
from app.web import card, card_blocks, pages, search
from app.web.pages import Button, Kind

BACK_WORD = "Поиск"  # «‹ Поиск»
BACK_TO_SEARCH = "Назад к поиску"
ADD = "Добавить в список"
NOT_FOUND_HEADING = "Не найдено"  # the message page of an unknown kind or an id of no source
RELEASE_MARK = "seasons"  # the colour marks of the part's card: «Выход» as on the card, «Платформы» as on the card
PLATFORMS_MARK = "platforms"

router = APIRouter()


@router.get("/search/preview", name="search_preview")
@pages.guarded
async def preview(request: Request, kind: str = "", id: str = "", q: str = "", inbox: str = "") -> Response:
    """The look of the suggestion `id` of the kind's source, or the card of the title it already is."""
    chosen = search.kind_of(kind)
    item = search.number_of(inbox)
    back = search.search_address(request, chosen or search.remembered(request), q, item)
    if chosen is None:
        return await _missing(request, back, pages.NO_SUCH_KIND)
    tracker = pages.tracker_of(request)
    try:
        title_id = await tracker.known_title(chosen, id)
        if title_id is not None:
            return RedirectResponse(str(request.app.url_path_for("card", title_id=title_id)), status_code=303)
        look = await tracker.preview(chosen, id)
    except KeyError:  # a kind the core has no source for
        return await _missing(request, back, pages.NO_SUCH_KIND)
    except BadExternalId:
        return await _missing(request, back, pages.NO_SUCH_NUMBER)
    except SourceNotConfigured:  # no mistake of a press: the launch settings lack the keys
        return await _failed(request, back, search.NOT_CONNECTED, error=False)
    except SourceFailed as exc:
        return await _failed(request, back, pages.report_source_failure(chosen, exc, "preview"))
    if look is None:
        return await _failed(request, back, pages.not_found(chosen), status_code=404)
    return await pages.page(
        request, "search_preview.html", current=str(request.app.url_path_for("search")), back=back,
        back_word=BACK_WORD, **_view(request, look, id, q, item),
    )


def _view(request: Request, look: TitlePreview, external_id: str, query: str, item: int | None) -> dict[str, object]:
    """What the template shows of the look; the form of the add carries what the search had."""
    return {
        "look": look,
        "line": search.row_line(look.name, look.original_name, look.year, ""),
        "genres": ", ".join(look.genres),
        "icon": KINDS[look.kind].icon,
        "poster_size": CARD_SIZE,
        "overview_folds": card.overview_folds(look.overview),
        "source": card_blocks.source_link(request, look.source),
        "part_mark": PLATFORMS_MARK if look.part.platforms else RELEASE_MARK,
        "add": {
            "address": str(request.app.url_path_for("add_title")), "kind": look.kind.value, "external_id": external_id,
            "query": query, "inbox": item, "source": search.FROM_PREVIEW, "caption": ADD,
        },
    }


async def _missing(request: Request, back: str, text: str) -> Response:
    """No look can be: the message page with «Назад к поиску»."""
    buttons = (Button(back, BACK_TO_SEARCH, Kind.SECONDARY),)
    return await pages.message_page(request, NOT_FOUND_HEADING, text, 404, buttons=buttons)


async def _failed(request: Request, back: str, text: str, *, error: bool = True, status_code: int = 200) -> Response:
    """The source could not give the look: the back bar and the card of the sentence with «Назад к поиску»."""
    return await pages.page(
        request, "search_preview.html", status_code=status_code, current=str(request.app.url_path_for("search")),
        back=back, back_word=BACK_WORD, look=None, text=text, error=error, back_caption=BACK_TO_SEARCH,
    )

