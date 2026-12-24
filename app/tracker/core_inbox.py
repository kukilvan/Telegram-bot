"""The methods of «Входящие» of the facade: `InboxDoor`, the part of `Tracker` that passes the calls on to the inbox.

`Tracker` (`core.py`) inherits it and sets the three parts it hands over to; the callers know `Tracker` alone. It keeps
the rules of the facade: hand-overs only, no SQL, no line longer than 120 characters (coding-standards.md, rule 7).
"""

from app.tracker.inbox import Inbox
from app.tracker.inbox_answers import InboxAnswers
from app.tracker.inbox_pictures import InboxPictures
from app.tracker.models import InboxEnding, TitleKind
from app.tracker.results import InboxEntry, InboxPicture, InboxReply, IncomingMessage, TakeIn


class InboxDoor:
    _inbox: Inbox
    _answers: InboxAnswers
    _pictures: InboxPictures

    async def take_in(self, message: IncomingMessage) -> TakeIn:
        """Write a message of the owner as an inbox item before anything is answered."""
        return await self._inbox.take_in(message)

    async def keep_inbox_picture(self, item_id: int, picture: InboxPicture, content: bytes) -> None:
        """The picture of the post of an item, a JPEG; the first one of an item stays."""
        await self._pictures.keep(item_id, picture, content)

    async def inbox_picture(self, item_id: int) -> bytes | None:
        """The JPEG of the post of an item; None when there is none."""
        return await self._pictures.content(item_id)

    async def inbox_pause_over(self, item_id: int) -> InboxReply:
        """The pause after the last message of an item is over: its variants, or «Что это?»."""
        return await self._answers.pause_over(item_id)

    async def inbox_unanswered(self) -> list[int]:
        """The waiting items of the last 12 hours whose pause got no answer (a restart): asked at the bot's start."""
        return await self._inbox.unanswered()

    async def answer_kind(self, item_id: int, kind: TitleKind) -> InboxReply:
        """The kind the owner chose for an item: its list of variants, or «Входящие»."""
        return await self._answers.answer_kind(item_id, kind)

    async def add_offer(self, item_id: int, number: int) -> InboxReply:
        """The title of a variant of an item is added; the item stays, more can be added from it."""
        return await self._answers.add_offer(item_id, number)

    async def end_inbox_item(self, item_id: int) -> InboxReply:
        """«Готово» (something added: the item is closed) or «Ничего из этого» (to «Входящие» «не выбрано»)."""
        return await self._inbox.end(item_id)

    async def forget_inbox_item(self, item_id: int, ending: InboxEnding = InboxEnding.REMOVED) -> bool:
        """«🗑 Не сохранять» (`NOT_SAVED`) and «Убрать»: the item is closed. False when there was none any more."""
        return await self._inbox.forget(item_id, ending)

    async def resolve_inbox(
        self, item_id: int, title_id: int | None = None, query: str = "", ending: InboxEnding = InboxEnding.ADDED
    ) -> None:
        """This title of the list, found in the Поиск by `query`, closes the item (`THIS_ONE`: «Это оно»); an item gone
        already is no error."""
        await self._inbox.forget(item_id, ending, title_id=title_id, query=query)

    async def restore_inbox_item(self, item_id: int) -> bool:
        """«Вернуть»: a closed item is in «Входящие» again. False when its hour is over or there is none."""
        return await self._inbox.restore(item_id)

    async def inbox_item(self, item_id: int) -> InboxEntry | None:
        """One item, whatever its state; None when it is gone (its buttons answer «Эта запись уже разобрана.»)."""
        return await self._inbox.item(item_id)

    async def inbox_items(self) -> list[InboxEntry]:
        """The items in «Входящие», the newest arrival first; the waiting one is in the chat, not here."""
        return await self._inbox.items()

    async def inbox_count(self) -> int:
        """How many items are in «Входящие»."""
        return await self._inbox.count()

    async def expire_inbox(self) -> int:
        """Items that waited 12 hours go to «Входящие» «без ответа», silently; those closed an hour ago are deleted."""
        return await self._inbox.expire()
