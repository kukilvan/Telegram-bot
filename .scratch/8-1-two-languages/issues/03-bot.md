# 03: The bot

Status: in review
Complexity: medium
Blocked by: 01, 02

Spec: `../spec.md`, sections 3, 3.1, 3.2, 4.1 (the last point), 5 (the «/» menu at start only), 7, 8.1, 8.2. Words: `docs/english-texts.md`.

After this ticket the bot speaks the language of now: menu, `/start`, cards, buttons, answers, «Входящие» in the chat, the reports of a login and of a copy. The message and the menu sent after a change of the language are ticket 07.

## What to do

1. Texts in two languages in `bot/tracker_handlers.py`, `inbox_handlers.py`, `inbox_list.py`, `list_handlers.py`, `test_event_handlers.py`, and in `tracker/actions.py`, `cards.py`, `offer_cards.py`, `results.py`, `videos.py`, `login_events.py`, `backup_events.py`, `web/devices.py` (the device named in a login report).
2. `videos.py`: the search of YouTube behind «Трейлер» and «Обзоры» asks «trailer», «review», «season» in English. Which trailer a source gives is data and stays (part 8.2).
3. The menu under the chat: the bot knows each button by both its texts (3.1), so a keyboard of the other language works and is never taken for an inbox item. The «/» menu (`set_my_commands`) is set at every start in the language of now.
4. Buttons under messages carry names of actions, not words: those of old messages keep working — check that none reads a text back.
5. The login report is worded when it is sent and stores no text; the copy reports are worded by `both` and stored in both languages (`backups.py`, `drive_copies.py`). Their samples in both languages too.
6. «да», `yes`, `y`: this is the restore (ticket 06), not the bot.
7. Take these files out of the list «not yet done»; new words to `docs/english-texts.md`.

## Done when

- [ ] In English no message, button, album caption or answer of the bot holds a Russian letter (but the data of the titles and what the owner sent).
- [ ] The old Russian keyboard works in English and the other way round; a press on it never becomes an inbox item.
- [ ] A post, a name or a link are read by the same rules in both languages; only the answers change.
- [ ] A login and a failed copy send their report in the language of now, and «Недавно» shows the copy report in it.
- [ ] The Russian did not change by a letter; the full suite is green but for the two known failures; pyflakes is clean.

Note: the third point of «Done when» says «Недавно» shows the copy report; it never does (an event without a title is not in the Лента), and the ticket changes nothing there.

## Tests to add

Both texts of each menu button; `/start`, a card, the list of variants and the errors in English; the login and copy reports in both languages; the search of «Трейлер» in both.

## Owner check

`APP_LANGUAGE=en` is in the PC's `.env`. For the samples and the chat card the session starts the bot without `APP_URL` (as in ticket 02), then puts it back.

1. In Telegram, the test bot: `/start` — the text and the menu under the chat are English. The «/» menu of Telegram says «Summary now».
2. «📚 My titles» → a title: the card in the chat and its buttons are English (the lines of a game's platforms become English with ticket 05).
3. Send the bot a name of a film, then a post with a title: the questions, the variants and «added» are English.
4. «🧪 Test event» → a copy report and a login report: English.
5. In the browser sign out of `http://localhost:8080` and sign in again: the report in Telegram is English.

«Не так» looks like: a Russian button or answer; an old button that does nothing; a menu press answered as if it were a title name.

Russian is checked after «ОК» and the update on the NAS: the menu and a card as before.

## For the session

Read the table of `tools/texts.py` for the modules of this ticket once more, apart from the code (spec 8.2).
