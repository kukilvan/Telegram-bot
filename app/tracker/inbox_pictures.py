"""The pictures of the posts of «Входящие»: keeping one per inbox item, its sizes for the page, its content for the browser (spec 9.2c · 6, 8.2).

The bot loads the photo of a post, or one frame of its video, beside its answers and gives it here (`keep`). The first
picture of an item wins: an album and a forward after its comment send several. Only a JPEG of at most `MAX_BYTES` is
kept. The row goes with its item for good, an hour after the item was closed, so «Вернуть» brings the picture back too.

The page reads the sizes alone, for all its items at once (`pictures_of`); the content is read one at a time, for an
item that is not removed.
"""

import asyncio
import logging
from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.tracker.context import CoreContext
from app.tracker.inbox_choices import present
from app.tracker.models import InboxPictureRecord, InboxRecord
from app.tracker.results import InboxPicture

MAX_BYTES = 1024 * 1024
_JPEG = b"\xff\xd8\xff"  # how every JPEG begins


def pictures_of(session: Session, item_ids: Collection[int]) -> dict[int, InboxPicture]:
    """The pictures of these items without their content, in one read; an item without one is absent."""
    table = InboxPictureRecord
    rows = session.execute(
        select(table.item_id, table.width, table.height, table.video).where(table.item_id.in_(item_ids))
    )
    return {item_id: InboxPicture(width, height, video) for item_id, width, height, video in rows}


class InboxPictures:
    def __init__(self, ctx: CoreContext) -> None:
        self.ctx = ctx

    async def keep(self, item_id: int, picture: InboxPicture, content: bytes) -> None:
        """Store the picture of an item. An item that is gone or has a picture already changes nothing."""
        if not content.startswith(_JPEG) or len(content) > MAX_BYTES:
            logging.warning("the picture of inbox item %s is not kept: no JPEG or too large (%s bytes)", item_id, len(content))
            return
        await asyncio.to_thread(self._keep, item_id, picture, content)

    def _keep(self, item_id: int, picture: InboxPicture, content: bytes) -> None:
        with self.ctx.write_session() as session:
            if session.get(InboxRecord, item_id) is None or pictures_of(session, [item_id]):
                return
            session.add(InboxPictureRecord(
                item_id=item_id, content=content, width=picture.width, height=picture.height, video=picture.video,
            ))
            session.commit()

    async def content(self, item_id: int) -> bytes | None:
        """The JPEG of an item; None when it has none, or is gone or removed."""
        return await asyncio.to_thread(self._content, item_id)

    def _content(self, item_id: int) -> bytes | None:
        with self.ctx.session_factory() as session:
            if present(session, item_id) is None:
                return None
            return session.scalar(select(InboxPictureRecord.content).where(InboxPictureRecord.item_id == item_id))
