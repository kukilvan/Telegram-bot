"""Shikimori pictures: one poster of an anime as the site keeps it, the original.

One `GET https://<site>/uploads/poster/animes/<entry>/<file>`, no key; the web asks it for the small posters it gives the
browser (`app/web/small_posters.py`, ADR 0025). The site is that of SHIKIMORI_BASE_URL, the `User-Agent` that of
SHIKIMORI_USER_AGENT. Redirects are not followed: any answer but 200 is a failure, and so are a timeout, no connection
and a file over 5 MB, which is dropped as soon as it passes the limit.
"""

import asyncio

import httpx

TIMEOUT_SECONDS = 10.0  # of the whole load, not of each piece of it
MAX_BYTES = 5 * 1024 * 1024


class PictureError(RuntimeError):
    """The picture was not given; the text is the reason for the log. `silent`: the site gave no answer at all (a timeout,
    no connection), so it would hardly give another picture now."""

    def __init__(self, reason: str, *, silent: bool = False) -> None:
        super().__init__(reason)
        self.silent = silent


class ShikimoriPictures:
    """The client; `transport` — a test's fake transport (None: the network)."""

    def __init__(
        self, site: str, user_agent: str, transport: httpx.AsyncBaseTransport | None = None,
        *, timeout: float = TIMEOUT_SECONDS,
    ) -> None:
        self._site = site
        self._timeout = timeout
        self._client = httpx.AsyncClient(
            timeout=timeout, follow_redirects=False, headers={"User-Agent": user_agent}, transport=transport
        )

    async def picture(self, entry: str, file: str) -> bytes:
        """The original of a poster: `entry` and `file` as in its address, checked by the caller. No picture —
        `PictureError`."""
        if self._client.is_closed:  # the app is stopping
            raise PictureError("closed")
        answered = False
        try:
            async with (
                asyncio.timeout(self._timeout),
                self._client.stream("GET", f"{self._site}/uploads/poster/animes/{entry}/{file}") as response,
            ):
                answered = True
                if response.status_code != 200:
                    raise PictureError(f"HTTP {response.status_code}")
                content = bytearray()
                async for piece in response.aiter_bytes():
                    content += piece
                    if len(content) > MAX_BYTES:
                        raise PictureError(f"over {MAX_BYTES} bytes")
                return bytes(content)
        except (httpx.HTTPError, TimeoutError) as error:
            raise PictureError(type(error).__name__, silent=not answered) from error

    async def close(self) -> None:
        await self._client.aclose()
