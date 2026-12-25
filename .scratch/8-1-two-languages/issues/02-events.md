# 02: Messages about events in both languages

Status: in review
Complexity: complex
Blocked by: 01

Spec: `../spec.md`, sections 3.2, 4, 7, 8.1 («Events»), 8.2, 10. ADR 0027. Words: `docs/english-texts.md`.

After this ticket every event the tracker finds is stored in Russian and in English, and the queue, the summary, «Недавно» and the samples of «Тестовое событие» follow the language of now. Buttons under messages and the rest of the bot stay Russian until ticket 03.

## What to do

1. **Split first** the core modules at their limit of 400 lines that this ticket grows: `delivery.py` (399), `pollers/game_follow_ups.py` (400), `feed_rows.py` (381), and any other that would pass it.
2. `tracker/event_words.py` (spec 4.1, 4.2): `both(build)` (the pure `build` run in Russian, then in English; another number of events or another key — the Russian alone and a line in the log), `payload_of(event)` in place of the places that build a payload today, `worded(payload)`. `DetectedEvent` gets `english`.
3. `payload["text"]` is always the Russian; the English lies under `payload["en"]` (the fields of `data` that differ included: `line` of a discount, `via` of a platform). No migration.
4. `worded` where events are read: the queue (`delivery_service._read_queue`) and the Лента (`feed._events`).
5. The two places that read a text back (4.3): the folding of episodes and the event line of «Недавно», each by the mark of now.
6. The texts of the table of 4.4 and their neighbours in: `movie_events`, `sequel_events`, `series_events`, `series_messages`, `season_words`, `anime_events`, `anime_samples`, `game_events`, `games`, `follow_ups`, `price_events`, `prices`, `russian`, `russian_events`, `failures`, `wishlist_events`, `delivery`, `feed_rows`, `feed_released`, `platforms`, `test_samples`.
7. Messages made without a check — «could not check», the wishlist — are worded by `both` too (the login and copy reports are ticket 03).
8. Take these files out of the list «not yet done» of the static test; add to `docs/english-texts.md` every word it lacked.

## Done when

- [x] For each detector the English has the same number of events and the same keys; the Russian text and `data` did not change by a letter.
- [x] A waiting message, a folded one and «Недавно» follow a change of the language; an event without `en` stays Russian (7 days in «Недавно»).
- [x] Every English message has « — » or «: » after the name (spec 4.3), so «Недавно» cuts it off.
- [x] A price is written the way Steam gives it.
- [x] The full suite is green but for the two known failures; pyflakes is clean; no core module is over 400 lines.

## Tests to add

Spec 8.1 «Events»: each detector in both languages; the queue, the folding and «Недавно» in both; an event without `en`; `both` with a build that returns another number of events.

## Owner check

The test bot is in link mode, which has no «Тестовое событие». The session comments out the `APP_URL` line of the PC's `.env` without printing it, starts the bot, and puts the line back and restarts before the session ends. `APP_LANGUAGE=en` stays.

1. In Telegram, the test bot: send `/start`, press «🧪 Тестовое событие», take a few samples one after another: an episode, a film, a game, a discount.
2. Each message is English, the name of the title comes first. Buttons under it are still Russian — expected.
3. Press «📋 Сводка сейчас» if something waits: the heading is «📋 Summary · …» and the lines are English; two episodes of one season fold into «episodes 5–6 are out».
4. `http://localhost:8080` → «Лента»: the lines of the rows are English; the headings are still Russian — expected.

«Не так» looks like: a Russian phrase inside a message; an empty or cut message; two lines where one folded line was expected.

Russian is checked after «ОК» and the update on the NAS: a summary and «Недавно» read as before.

## For the session

Read the table of `tools/texts.py` for the modules of this ticket once more, apart from the code (spec 8.2). If the tests run in parallel and hang, see KI-112.
