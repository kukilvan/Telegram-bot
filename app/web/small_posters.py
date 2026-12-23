"""The small posters of Shikimori: the address `/poster/…`, the loading and shrinking of an original, the memory of the
results and of the failures.

Shikimori gives one size, the original of up to 530 KB, and forbids the browser to keep it, so a page with posters of
anime loaded them anew at every opening (KI-110). The app loads an original once, shrinks it and lets the browser keep
the result for a year: the name of the file changes with the picture, so an address always means one picture (ADR 0025,
spec 9.2e · 3, section 3). Which posters get such an address: `posters.picture_address`. Nothing is written to the disk."""

import asyncio
import io
import logging
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Protocol

from fastapi import APIRouter, Request, Response
from PIL import Image

from app.providers.shikimori_pictures import PictureError
from app.web.posters import WIDTHS, is_poster

LOADS_AT_ONCE = 4
KEPT = 400  # the last results: 6–7 KB of a row, about 45 KB of a card
FAILURE_SECONDS = 60
MAX_DOTS = 20_000_000
QUALITY = 82
FORMATS = ("JPEG", "PNG", "WEBP")
KEEP = "private, max-age=31536000, immutable"

router = APIRouter()


class PictureSource(Protocol):
    """What loads the originals (`ShikimoriPictures`)."""

    async def picture(self, entry: str, file: str) -> bytes:
        """The original of a poster; `PictureError` without one."""
        ...


@router.get("/poster/{width}/{entry}/{file}", name="poster")
async def poster(request: Request, width: str, entry: str, file: str) -> Response:
    """A small poster, or a bare 404: the icon of the kind stays in the frame. The site is never taken from the address."""
    posters: SmallPosters | None = request.app.state.web.small_posters
    known = posters is not None and width in WIDTHS and is_poster(entry, file)
    content = await posters.get(WIDTHS[width], entry, file) if known else None
    # No session cookie renewed, as for the picture of a post (`inbox_picture`). And the session counts as not read:
    # `Vary: Cookie` would make Safari load the poster again after every page, since each page renews the cookie
    request.session.modified = request.session.accessed = False
    if content is None:
        return Response(status_code=404)
    return Response(content, media_type="image/jpeg", headers={"Cache-Control": KEEP})


class SmallPosters:
    """The shrunk posters: loaded when first asked for, at most `LOADS_AT_ONCE` at a time, the last `KEPT` in memory.
    A poster that failed is not asked for again for `FAILURE_SECONDS`, and none is after the site gave no answer at all:
    those waiting their turn would each wait the whole timeout and hold the browser's connections to the app."""

    def __init__(self, source: PictureSource, clock: Callable[[], float] = time.monotonic) -> None:
        self._source = source
        self._clock = clock
        self._kept: OrderedDict[tuple[int, str, str], bytes] = OrderedDict()  # the oldest used first
        self._failed: dict[tuple[str, str], float] = {}  # a poster → until when it is not asked for
        self._silent_until = float("-inf")  # the same for every poster
        self._loads: dict[tuple[int, str, str], asyncio.Task[bytes | None]] = {}
        self._turns = asyncio.Semaphore(LOADS_AT_ONCE)

    async def get(self, width: int, entry: str, file: str) -> bytes | None:
        """The poster as a JPEG at most `width` dots wide; None: it cannot be had now. Two who ask at once share one
        load, and it goes on when the one who asked has left the page."""
        key = (width, entry, file)
        if key in self._kept:
            self._kept.move_to_end(key)
            return self._kept[key]
        load = self._loads.get(key)
        if load is None:
            load = self._loads[key] = asyncio.create_task(self._load(key))
            load.add_done_callback(lambda _: self._loads.pop(key, None))
        return await asyncio.shield(load)

    async def _load(self, key: tuple[int, str, str]) -> bytes | None:
        width, entry, file = key
        async with self._turns:
            now = self._clock()
            if now < self._silent_until or now < self._failed.get((entry, file), now):
                return None
            try:
                content = await asyncio.to_thread(shrink, await self._source.picture(entry, file), width)
            except PictureError as error:
                logging.warning("web poster: Shikimori did not give %s: %s", entry, error)
                self._remember_failure(entry, file, error.silent)
                return None
        self._kept[key] = content
        while len(self._kept) > KEPT:
            self._kept.popitem(last=False)
        return content

    def _remember_failure(self, entry: str, file: str, silent: bool) -> None:
        now = self._clock()
        self._failed = {poster: until for poster, until in self._failed.items() if until > now}
        self._failed[entry, file] = now + FAILURE_SECONDS
        if silent:
            self._silent_until = now + FAILURE_SECONDS


def shrink(original: bytes, width: int) -> bytes:
    """The picture as a JPEG at most `width` dots wide, its proportions kept, never enlarged; what is transparent becomes
    white. A file that is no picture of `FORMATS`, a spoiled one or one of over `MAX_DOTS` dots is a `PictureError`."""
    try:
        with Image.open(io.BytesIO(original), formats=FORMATS) as image:
            if image.width * image.height > MAX_DOTS:  # known from the header, before anything is decoded
                raise PictureError(f"{image.width}×{image.height} dots")
            if image.format != "JPEG":
                image = _on_white(image)
            image.thumbnail((width, image.height), Image.Resampling.LANCZOS)
            result = io.BytesIO()
            image.convert("RGB").save(result, "JPEG", quality=QUALITY)
            return result.getvalue()
    except PictureError:
        raise
    except Exception as error:  # Pillow answers a spoiled file with errors of many kinds, `SyntaxError` among them
        raise PictureError(f"not a picture ({type(error).__name__})") from error


def _on_white(image: Image.Image) -> Image.Image:
    seen = image.convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", seen.size, "white"), seen).convert("RGB")
