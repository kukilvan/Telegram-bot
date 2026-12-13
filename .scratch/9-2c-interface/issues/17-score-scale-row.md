# 17: The scale 5–10 in the whole app, and the score in a row of the Архив

Status: in review
Complexity: medium (one scale in one module, a list of choices on the card, one new route by a clear spec)
Blocked by: 16

Spec: `../spec-7-archive.md`. Sections: 1 (the rows of 17), 5, 7, 8, 9, the part «Ticket 17» of 10, 11.

Mockup: `../mockups/archive-chosen.html`, the part «Оценка в строке».

Terms: `CONTEXT.md` («Оценка», «Архив»). ADRs: 0004. Standards: rules 5, 6, 10, 11, 12.

## What to do

1. **`scores.py`**: `LOWEST_GIVEN`, `SCALE` of 16 steps, `check_given`; `check` and the labels stay for stored scores.
2. **`statuses.py`, `card.py`**: new scores by `check_given`; a list whose current score is below 5 has it as its last choice.
3. **The core**: `TitleSummary.seasons_score`.
4. **The row of the Архив**: the button with the transparent `<select>` over it, the four first choices (7.2).
5. **The route `archive_score`**: fresh results with the folds kept, the notices and the failures of 7.2.
6. **`style.css`**: the score button and its focus.
7. **Docs**: section 11, the parts of 17.

## Done when

- [ ] Every list of scores, on the card and in the Архив, goes from 10 to 5, with neither «5−» nor «10+».
- [ ] A score below 5 given earlier is shown and kept; a new one is refused.
- [ ] A score chosen in a row is saved, the row stands in its group, the notice names the score and the title.
- [ ] The unfolded groups stay unfolded after a score.
- [ ] The tests of spec 10 for this ticket pass; pyflakes is clean, the code map is rebuilt, the full suite is green.

## Tests to add

The part «Ticket 17» of spec section 10.

## Owner check

The session starts the test bot and writes the launch result in one line.

1. Open «Архив» on the phone and press «По оценке». Unfold «Без оценки» at the bottom: each row has the button «Оценить».
2. Press «Оценить» and choose «9»: the row leaves «Без оценки», a line at the top says «Оценка 9: «…»», and the number at «Оценка 9» grows by one.
3. Unfold «Оценка 9», press «9» of the same title and choose «8+»: the row goes to «Оценка 8».
4. Press the score once more and choose «Без оценки» at the top of the list (for a series with scored seasons it reads «По сезонам: …»): the score is gone.
5. Open the card of any film of the Архив: its list «Оценка» ends with 5.
6. Open the card of a series with a watched season: the list of the season ends with 5 too.

«Не так» looks like:
- scores below 5 in a list, though that title had none;
- the row stays in the old group;
- the unfolded group folds after a score;
- the page zooms in when you press the score on the iPhone.
