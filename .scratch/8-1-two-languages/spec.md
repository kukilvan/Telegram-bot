# Spec 8.1: the interface and the bot in two languages

Status: in review

Built from `.scratch/8-github-template/description.md` (accepted), part 8.1; section 12 says what this spec adds to it. Words come from `CONTEXT.md`, the English ones from `docs/english-texts.md` (new). ADRs: 0027 (new, how the texts are kept), 0001 (one instance, one owner), 0007 (one process), 0004 and rule 12 (no new script), 0017 (checks on the test bot). The names, descriptions and genres of the titles, English posts and the block «Русский язык» in English are part 8.2.

## 1. What was checked (2026-12-25)

- **The texts:** 1258 Russian strings in 103 modules (`app/tracker` 801, `app/web` 256, `app/bot` 106, the rest 95), 264 of them with values inside; 382 names of modules hold them. In the templates about 130 lines, in `copy.js` 4, in the PWA manifest 2.
- **Not texts for a person:** 35 log lines; the word lists of the candidate rules, the genres of IGDB and their merging, what is read from ZoG, Shikimori and TMDb.
- **The way of keeping pairs was tried** on copies of the repo: 292 constants became phrases, and the present tests passed (ADR 0027 has the table).
- **An event worded twice was tried** on the series events: one check, run once in each language, gave the same events, keys and facts; only the text differed. Payload: `{"text": "📺 Silo — вышла серия 4 из 10\n…", "season": 2, "episode": 4, "en": {"text": "📺 Silo — episode 4 of 10 is out\n…"}}`.
- **Two places read a ready text back** and would break in English: the folding of episodes in a summary (`delivery._EPISODE_MARK`) and the event line of «Недавно» (`feed_rows.event_line`). Section 4.3.
- **Core modules at their limit of 400 lines** (a test holds it): `delivery` 399, `settings_store` 398, `feed_rows` 381, `game_follow_ups` 400. The tickets that touch them split them first.
- **Not tried:** the look of the longer English words on a narrow phone, KI-103 with a `<details>`. Both are in the self-checks of the tickets.

## 2. The language of the instance

### 2.1 Where it comes from

1. The choice in Settings: the row `language` of the table `settings`, `"ru"` or `"en"`. No migration.
2. Else `APP_LANGUAGE` in `.env`: `ru` or `en`, any letter case, outer spaces dropped.
3. Else Russian. So every instance of today stays Russian with nothing done, the owner's NAS too.

A value that is neither: a line in the log, once, and the next step of the list. The row is written only by a choice; a new instance with `APP_LANGUAGE=en` follows `.env` until then.

### 2.2 `app/language.py`

Standard library only, so everything may import it. It holds:
- `Language` (`RU`, `EN`), `current()`, `using(language)` — another language for a block of code (the wording of events, the tests);
- `say(ru, en) -> str` and `Phrase(ru, en)` (ADR 0027). `Phrase` gives the text of now in `str()`, f-strings, templates, `+`, `format`, slices and letter case;
- `counted(5, "title", "titles")` → «5 titles», «1 title»;
- `start(database, env_value)` — steps 1–3, reading the row with `sqlite3` read-only; any failure to read is step 2. It is the first thing `app.main.run` does, before the settings are checked, so a failed start is reported in the right language.

The language of now is one value of the process: set by `start` and, after its commit, by the save of Settings. Creating a `Tracker` does not touch it.

### 2.3 What goes by `.env` only

The scripts, the restore and the start of the container run outside the app, often before a database exists. They read `APP_LANGUAGE` and nothing else, so one restore never mixes languages. Someone who chose English in Settings and wants English scripts writes `APP_LANGUAGE=en`; `.env.example` says so.

### 2.4 The choice in Settings

- Section «Приложение и вход», its first field: the label **«Язык · Language»** (in English «Language · Язык»), a list with «Русский» and «English», each in its own language always.
- The hint: «Кнопки и сообщения сменятся сразу. Названия и описания тайтлов пока остаются как есть» / “Buttons and messages change at once. Names and descriptions of titles stay as they are for now”. Part 8.2 changes its second sentence.
- A group of its own (`language`), saved by its change like the others. The answer to HTMX is `HX-Redirect` to `/settings?open=app`: the whole page comes in the new language, with the section open and the notice «Сохранено» / “Saved”. Without HTMX — the redirect of today.
- A value that is not in the list: «Язык: выберите язык из списка» / “Language: choose a language from the list”.
- Other pages open at that moment stay as they are; what they load next comes in the new language, a reload puts the rest right.

## 3. What a person reads

**In two languages:** the pages with their hidden labels for screen readers and `<html lang>`; the login; messages, buttons, answers and the list of variants of the bot; the summary; «could not check», login and copy reports; Settings; the page «Не получилось» with the error details; the report of a failed start; the CSV; the scripts; the restore; the refusals of the container to start (`container_start`, the empty allowlist); the reasons of a wrong `APP_URL`; the samples of «Тестовое событие».

**Unchanged, in one language:** the log, the answers of `/health` and of the health check; the JSON export; the data of the titles; names of files; the folder «Трекер — копии» in Google Drive (another name would begin a second folder and split the rotation); `setup-test-bot.ps1`, which does not go into the template.

**The Russian does not change by a letter.**

### 3.1 Words that carry logic

| What | Rule |
|---|---|
| The menu under the chat («📋 Сводка сейчас» …) | the bot knows each button by both its texts, so a keyboard of the other language works and is never taken for an inbox item |
| Buttons under messages | they carry names of actions, not words: those of old messages keep working |
| «токен бота неверного вида» | a log line `start-bot.ps1` looks for: stays Russian |
| «да» of the restore | «да», `yes` and `y` are taken in both languages, any letter case |
| Order by name, search, merging of genres | unchanged, they work on names |

### 3.2 Forms

- **Plurals:** the Russian ones stay as they are; in English `counted`.
- **Dates:** `moment_words` and `release_dates` give the forms of `docs/english-texts.md`. A function that gives a form for a place inside a Russian phrase («марта 2027» after «с») gives the plain English one («March 2027»).
- **CSV:** the header is Name, Original name, Type, Status, Score, Year, Added, Finished; the separator is a comma in English (`;` is for Excel with Russian settings). The rest of the format is the same.
- **`copy.js`** holds its four texts in both languages and picks by `document.documentElement.lang`. No new script, no text in attributes.
- **The manifest:** a second file `manifest.en.webmanifest` (“Release tracker”, “Tracker”); the page links the one of its language. An app already installed keeps the name it was installed with.
- **The scripts** share `script-language.ps1` (UTF-8 with BOM), which reads `APP_LANGUAGE` and gives `Say 'русский' 'English'`. With no `.env` the line about it comes in both languages.

## 4. Messages about events

### 4.1 Stored in both languages

`DetectedEvent` gets `english`: the words of the same event in English — its `text` and those fields of `data` that differ (`line` of a discount, `via` of a platform). They are made by `event_words.both(build)`: the pure `build` is run in Russian, then in English, and the two lists are laid side by side. Another number of events or another key in English is a bug: the Russian goes out alone, with a line in the log.

- `payload["text"]` is always the Russian, whatever the language: an older version of the app reads the base as before. The English lies under `payload["en"]`.
- `event_words.payload_of(event)` builds the payload; it replaces the five places that build it today.
- Messages made without a check — «could not check», copies, the wishlist — are worded by `both` too. The login report is worded when it is sent and stores no text.

### 4.2 Read in one place

`event_words.worded(payload)`: in English the payload with its `en` laid over it, else as it is. It is called where events are read: the queue (`delivery_service._read_queue`) and the Лента (`feed._events`). So a waiting message, a folded one and «Недавно» follow the language of now.

An event with no `en` (found before this part) stays Russian; it leaves «Недавно» in 7 days.

### 4.3 The two places that read a text back

- **Folding of episodes:** the mark is « — вышла серия » or “ — episode ”. A text without the mark of now stands on its own line, not folded.
- **The event line of the Лента** cuts the name off by the same joints as today (« — », «: », a space and a small letter), so every English message has one of them after the name.

### 4.4 The texts

`{…}` are values; the first line is what the Лента shows. «Next» is “ · next: Mon, 12 Oct” or “ · next: not announced”.

| Event | English |
|---|---|
| Film: date · moved | 🎬 {name} — release date announced⏎In cinemas: {date} · 🎬 {name} — release moved⏎{old} → {new} |
| Film: in cinemas · digital | 🎬 {name} — out in cinemas · 🎬 {name} — out on digital |
| Sequel of a film | 🎬 Sequel announced: {sequel}⏎Sequel to “{name}”⏎Premiere: {date} |
| Season or part: date | 📺 {name} — date announced for season 2⏎Premiere: {date} (a part: “for season 2, part 1”) |
| Season or part: moved | 📺 {name} — season 2 has a new date⏎{old} → {new} |
| Season started · ended | 📺 {name} — season 2 has started⏎Episode 1 of 10 is out{next} · 📺 {name} — season 2 has ended⏎The last episode is out: 10 of 10 |
| Part started · ended | 📺 {name} — season 2, part 1 has started⏎Episode 1 is out{next} · 📺 {name} — season 2, part 1 has ended⏎The last episode of the part is out: 6; part 2 — {when} |
| Episode | 📺 {name} — episode 5 of 10 is out⏎Season 2{next} |
| Episode of a part | 📺 {name} — episode 5 is out⏎Season 2, part 1: 5 of 6 out{next} |
| Episodes folded | 📺 {name} — episodes 5–6 are out⏎{the second line of the latest} |
| Episode moved | 📺 {name} — episode 5 has a new date⏎Season 2 · {old} → {new} |
| Series closed · canceled | 📺 {name} — the series has ended⏎The last season: 4 · 📺 {name} — the series is canceled⏎… |
| Film of a franchise | 🎌 {name} — a film of the franchise is announced⏎“{film}” · {premiere} · 🎌 {name} — a film of the franchise is out⏎“{film}” |
| Game: date · moved | 🎮 {name}: date announced for {platforms} — {date} · 🎮 {name}: new date for {platforms} — {old} → {new} |
| Game: out · early access | 🎮 {name}: out on {platforms}{ on 5 October} · 🎮 {name}: out in early access on {platforms} |
| Expansion · game of the series | 🎮 Expansion announced: {new}⏎Expansion of “{game}”⏎Release: {date} · 🎮 New game of the series announced: {new}⏎Follows “{game}”⏎Release: {date} |
| Steam: discount · free | 🎮 {name}: 30% off on Steam — ₪279 → ₪195.30, until 3 November⏎The lowest price since the game was added · 🎮 {name}: free to keep on Steam until 3 November (usually ₪279) |
| Steam: several discounts | 🎮 Discounts on Steam:⏎{name} — 20% off, ₪110.95 → ₪88.76, until 5 November, the lowest since added |
| Steam: bundle · page | 🎮 {name}: in the bundle “{bundle}” on Steam (2 games) — ₪250 for the whole set · 🎮 {name}: now has a page on Steam |
| Russian in a game | 🎮 {name}: Russian text added · Russian voice added · Russian text and voice added · fan translation into Russian: text · voice · text and voice |
| Could not check | ⚠️ Could not check “{name}”: TMDb did not answer in time. I will try again in 60 min. |
| Summary | 📋 Summary · Mon, 12 Oct |
| Sign-in | 🔐 Sign-in to the app: Android, Chrome, today at 14:32, address {address}.⏎If this was not you, open Settings and press “Sign out on all devices”, then change WEB_PASSWORD in .env. |
| Copy not made | ⚠️ The backup was not made: no space on the disk. The latest one: yesterday at 18:32. I will try again in an hour. |

A price is written the way Steam gives it; the amounts above are samples.

All other English texts are written by the tickets by `docs/english-texts.md` and checked as in section 8.2.

## 5. The bot after a change of the language

In the background, beside the answer of the page:
1. the «/» menu of Telegram is set anew (`set_my_commands`);
2. one silent message goes to the owner's chat with the new keyboard, whatever the hour — it is an answer to a press: “I write in English now. The menu under the chat has changed too.” / «Теперь я пишу по-русски. Меню под чатом тоже сменилось.» Telegram changes that keyboard only with a message.

Telegram does not answer: a line in the log, nothing is queued. The old keyboard works (3.1), the next `/start` brings the new one, and the «/» menu is set at every start.

A choice of the language that is already on sends nothing. A language changed by `.env` or by a restored base sends no message.

## 6. KI-103: Enter opens the filter panel

The hidden box `list-filters-open` becomes a `<details>` whose `<summary>` is the filter icon: a browser opens it by Enter, Space and a press. The panel stays where it is and is shown by `.search-card:has(#list-filters-open[open])`. The `<details>` itself is not among the pieces HTMX replaces, so it stays open while the filters change; the icon with its badge inside it is replaced as today. On the PC the panel is always shown, as now.

If this does not hold on the phone-wide page of the test bot, KI-103 stays open and says why; the ticket is not held up by it.

## 7. Edge cases

| Case | What happens |
|---|---|
| A message waits in the queue, the language changes | it goes out in the new language (4.2) |
| One summary holds new events and old ones without `en` | the old lines stay Russian |
| A restored base has another language | that language works from the start after the restore |
| The row `language` is spoiled | `.env`, else Russian; one line in the log |
| The database cannot be read at the start | the report of the failure speaks the language of `.env` |
| An English title in Russian, a Russian title in English | the name as it is stored; the phrase around it is of the language |
| An event line in English whose title was renamed | the line whole, as today |
| A post, a name or a link sent to the bot | the same rules in both languages; the answers in the language of now |
| The genres in the Архив, «Сезон 2» as a name from TMDb | data: Russian until 8.2 |
| «Русский язык» of a game in the English interface | shown and told in English words; 8.2 takes it away |
| Long English words in the menu, pills and buttons | they wrap or are cut as the Russian ones are; no sideways scroll at 375 px |
| Two saves of different groups at once | each touches its own group, as today |

## 8. Tests

### 8.1 Automatic

- **The present tests stay as they are** and pass. Only tests of markup may change: the filter box (section 6) and the parts of the scripts that read their lines.
- **No text in one language** (`tests/test_two_languages.py`, by reading the code): every Russian string of `app/` stands inside `say` or `Phrase`, in a log call, in a comment, or in a module of a short list of data with the reason beside each; every Russian text of a template inside `say(…)`; the same for `copy.js` and the four scripts. The second text of a pair is not empty and has no Russian letters but in the names of 3 and «Язык». The tickets start with a list of modules not yet done; the last one empties it.
- **A phrase leaves its module through `str()`:** a name of a module that is a `Phrase` is used only inside an f-string, `str(…)`, `say`, another phrase or a template.
- **The sweep in English:** with titles that have English names every page, every answer to a press, every button and message of the bot, every sample of «Тестовое событие» and every error is made in English and holds no Russian letter.
- **Events:** for each detector the English has the same number of events and keys; the queue, the folding and «Недавно» in both languages; an event without `en`.
- **The language:** the order of 2.1, spoiled values, the save, the answer of the page, the message and the keyboard after it, both texts of each menu button.
- One fixture of `tests/conftest.py` puts Russian back after every test.

### 8.2 The English itself

- `tools/texts.py [module …]` prints the pairs of the named modules as a table: where, Russian, English.
- The session of a ticket reads the table of its modules once more, apart from the code: the meaning, the words of `docs/english-texts.md`, the style.
- The review reads the table of the whole app and looks at every page in English on the phone width and on the PC.

### 8.3 The owner, live

Each ticket is checked on the test bot, whose `.env` the session sets to `APP_LANGUAGE=en`; the last check puts Russian back. The owner looks that Russian is as it was and that English opens, reads and fits. Until the last ticket Settings have no choice of the language, so the NAS shows nothing half done.

## 9. Docs to update

- `.env.example`: `APP_LANGUAGE` with its meaning; `PROJECT_CONTEXT.md`, the table of `.env`.
- `docs/nas-changes.md`: the name is **not required, nothing to do**. The update command stops once all the same (exit 2), and a session of the NAS project lets it go on.
- `docs/coding-standards.md`: a rule «A text is a pair» with the two tests, and one line in rule 2 about the language.
- `CONTEXT.md`: the term **Язык** (language), added with this spec. `docs/english-texts.md`: new, added with this spec.
- `docs/backups.md`: the language of the restore. The guides themselves are translated in 8.3.

## 10. Known issues

- KI-103: section 6.
- KI-112 (the tests in many processes hang) was met again while this spec was tried; the entry has what is new.

## 11. Proposed tickets

| # | What | Complexity | After |
|---|---|---|---|
| 01 | The base: `app/language.py`, `APP_LANGUAGE`, the start; the static tests with the list of modules not yet done; `tools/texts.py`; dates, plurals, kinds and statuses. The owner sees the list with English statuses and dates | complex | — |
| 02 | Events in both languages: `event_words`, all the detectors and their texts, the queue, the summary, «Недавно», the samples | complex | 01 |
| 03 | The bot: menu, `/start`, cards, buttons, «Входящие» in the chat, errors, login and copy reports | medium | 01, 02 |
| 04 | Pages, first half: the frame, the login, Лента, Список, Архив, Поиск, Просмотр, messages of errors, `copy.js`, the manifest; KI-103 | medium | 01 |
| 05 | Pages, second half: the card with its blocks, «Входящие», the texts of Settings, the wishlist, the copies, the CSV | medium | 01, 04 |
| 06 | The scripts, the restore, the start of the container, the report of a failed start | medium | 01 |
| 07 | The switch: the field in Settings, the message and the menu after it; the sweep in English over everything, the empty list of the undone | medium | 02–06 |

Seven tickets and a review: with the spec and the slicing 10 sessions, as the description says.

## 12. What this spec adds to the description

- English is not offered in Settings until the last ticket; until then it is `APP_LANGUAGE` for the checks.
- A message about an event is stored in both languages, so the queue and «Недавно» change at once too. Events found before ticket 02 stay Russian for their 7 days.
- After a change of the language the bot sends one silent message: Telegram gives a new menu under the chat only with a message.
- The scripts and the restore go by `.env`, not by Settings.
- The CSV in English has commas.
- **For 8.3:** 35 log lines are Russian, and a stranger who reads the log with `logs-bot.ps1` will meet them («WEB_PASSWORD не задан…»). By the description the log stays; the spec of 8.3 decides whether they become English.
