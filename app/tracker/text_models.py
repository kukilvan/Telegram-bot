"""The table `title_texts`: the texts of a title in one language, as its source gave them (ADR 0028).

Written and read by `title_texts` alone; everybody else reads the columns of `titles`, which hold the language of now."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.language import Language
from app.tracker.models import TrackerBase, _stored_as_text


class TitleText(TrackerBase):
    """The texts of a title in one language; a null field: the source has none in it. An empty one («», `[]`): it has
    none, and the title showed none when its columns left that language (`title_texts._leave`)."""

    __tablename__ = "title_texts"

    title_id: Mapped[int] = mapped_column(
        ForeignKey("titles.id", ondelete="CASCADE"), primary_key=True, autoincrement=False
    )
    language: Mapped[Language] = mapped_column(_stored_as_text(Language, length=8), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(500))
    overview: Mapped[str | None] = mapped_column(Text)
    genres: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    poster_path: Mapped[str | None] = mapped_column(String(255))
    # when the source gave these texts (UTC); null: not known, the row is older than the column or made of the columns
    asked_at: Mapped[datetime | None] = mapped_column(DateTime)
