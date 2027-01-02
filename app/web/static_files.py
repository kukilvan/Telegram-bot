"""The files of `/static`: their addresses with the fingerprint of the content, and the leave to keep for a year what was asked by the current one.

Any other address of the folder (no `v`, an old `v`) answers as `StaticFiles` does: an old address must not be bound for
a year to a new content (spec 9.2e · 3, 5). The folder is open without a sign-in, and so is what Cloudflare keeps of it.

A picture in SVG has a policy of its own (`PICTURE_POLICY`): the logo of TMDb, which its terms forbid to change, keeps its
colours in a `<style>` inside the file, and a browser that applies the policy of the pages to it would draw it black."""

import hashlib
from pathlib import Path
from urllib.parse import parse_qs

from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

FOLDER = Path(__file__).resolve().parent / "static"
KEEP_FOR_A_YEAR = "public, max-age=31536000, immutable"
PICTURE_POLICY = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"  # styles alone, nothing else


def _fingerprint(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()[:12]


def static_address(name: str, folder: Path = FOLDER) -> str:
    """The address of a file of `/static` with the fingerprint of its content (`?v=…`): after an update the address is
    new, so a browser never shows a page with the style or the script it kept from before."""
    return f"/static/{name}?v={_fingerprint(folder / name)}"


class Static(StaticFiles):
    """`StaticFiles` that lets the browser keep for a year a file asked by its current fingerprint."""

    def __init__(self, folder: Path = FOLDER) -> None:
        super().__init__(directory=folder)
        # read once, as the addresses the pages name: the folder changes only with an update
        self._current = {f.relative_to(folder).as_posix(): _fingerprint(f) for f in folder.rglob("*") if f.is_file()}

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        asked = parse_qs(scope["query_string"].decode("latin-1")).get("v")
        if response.status_code in (200, 304) and asked == [self._current.get(Path(path).as_posix())]:
            response.headers["Cache-Control"] = KEEP_FOR_A_YEAR
        if path.endswith(".svg"):
            response.headers["Content-Security-Policy"] = PICTURE_POLICY
        return response
