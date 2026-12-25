"""The list of a score on the card and in a row of the Архив: its choices and the reading of the one the form sends.

The first choice takes the owner's own score off, the rest are the scale from 10 down to 5. A list whose current score is
below 5 (given before the scale began at 5, spec 9.2c · 7, 7.1) has it as its last choice, selected, so that opening the
list changes nothing."""

from typing import NamedTuple

from app.language import Phrase
from app.tracker import scores

NO_SUCH_SCORE = Phrase("Такой оценки нет", "There is no such score")


class ScoreChoice(NamedTuple):
    value: str  # what the form sends: a step of the scale, or nothing
    label: str
    selected: bool


def score_choices(current: int | None, first: str) -> list[ScoreChoice]:
    """The choices of a list whose own score is `current` (None: not set, the first choice is selected); `first` names
    the first choice."""
    older = [current] if current is not None and current < scores.LOWEST_GIVEN else []
    return [ScoreChoice("", first, current is None)] + [
        ScoreChoice(str(step), scores.label(step), step == current) for step in (*scores.SCALE, *older)
    ]


def score_of(raw: str) -> int | None:
    """The step of the scale the form sent; nothing: take the score off. ValueError: not a step that can be given."""
    text = raw.strip()
    if not text:
        return None
    if not (text.isascii() and text.isdigit()):
        raise ValueError(text)
    return scores.check_given(int(text))
