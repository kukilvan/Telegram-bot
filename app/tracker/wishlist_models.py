"""Tables of the Steam wishlist and the Steam library: the profile with its last readings, a row per game seen in the wishlist, a row per game of the library.

The app's working state (spec 8 of stage 6.6, 4.4 of 6.7): the exports leave them out, the copies of the database hold them. No
foreign key to `titles`: a game the owner deleted stays remembered here after its title is gone. Read and written through
`wishlist_store`. Timestamps are naive UTC."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.tracker.models import TrackerBase, _stored_as_text


class WishlistProblem(StrEnum):
    """Why the last check did not end as it should."""

    HIDDEN = "hidden"  # Steam does not show the wishlist: «Сведения об играх» of the profile are closed
    STEAM = "steam"  # Steam did not answer, or its answer could not be read
    IGDB = "igdb"  # IGDB did not answer while the games were looked up
    NO_KEYS = "no_keys"  # the games are not connected: no keys of IGDB


class LibraryProblem(StrEnum):
    """Why the library was not read the last time it was asked for."""

    HIDDEN = "hidden"  # the key does not see it: «Сведения об играх» of the profile are closed
    KEY = "key"  # Steam does not take the key
    STEAM = "steam"  # Steam did not answer, or its answer could not be read


class WishlistOutcome(StrEnum):
    """What became of a game of the wishlist; none yet: it is new."""

    ADDED = "added"  # the tracker added it
    LISTED = "listed"  # it was in the tracker already, or the owner added it by hand
    MISSED = "missed"  # IGDB does not know it
    DECLINED = "declined"  # the owner deleted it: never added again


class WishlistRecord(TrackerBase):
    """The profile whose wishlist is followed: at most one row; no row — no profile."""

    __tablename__ = "steam_wishlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)  # always `wishlist_store.ONLY`
    profile: Mapped[str] = mapped_column(String(17))  # the number of the profile
    count: Mapped[int | None] = mapped_column(Integer)  # the games of the wishlist as last read; None: never read
    read_at: Mapped[datetime | None] = mapped_column(DateTime)  # the last reading that worked
    connected_at: Mapped[datetime | None] = mapped_column(DateTime)  # the message of the connection was queued
    next_check_at: Mapped[datetime] = mapped_column(DateTime)
    problem: Mapped[WishlistProblem | None] = mapped_column(_stored_as_text(WishlistProblem))
    library_count: Mapped[int | None] = mapped_column(Integer)  # the games of the library as last read; None: never read
    library_read_at: Mapped[datetime | None] = mapped_column(DateTime)  # its last reading that worked
    library_problem: Mapped[LibraryProblem | None] = mapped_column(_stored_as_text(LibraryProblem))


class WishlistGameRecord(TrackerBase):
    """A game seen in the wishlist, by its Steam number; the row stays when the game leaves the wishlist."""

    __tablename__ = "steam_wishlist_games"

    appid: Mapped[str] = mapped_column(String(16), primary_key=True)
    wished_at: Mapped[datetime] = mapped_column(DateTime)  # when the owner put it there
    present: Mapped[bool] = mapped_column(Boolean)  # in the wishlist as last read
    outcome: Mapped[WishlistOutcome | None] = mapped_column(_stored_as_text(WishlistOutcome))
    told: Mapped[bool] = mapped_column(Boolean, default=False)  # its message was queued, or it needs none
    igdb_id: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str | None] = mapped_column(String(500))  # Steam's, for the messages about a game IGDB does not know
    asked_at: Mapped[datetime | None] = mapped_column(DateTime)  # when IGDB was last asked


class LibraryGameRecord(TrackerBase):
    """A game of the Steam library as last read, by its Steam number."""

    __tablename__ = "steam_library_games"

    appid: Mapped[str] = mapped_column(String(16), primary_key=True)
