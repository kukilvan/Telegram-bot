# Idea 007: the sections of the menu open at once

Status: taken in by `.scratch/9-2e-small-wishes/description.md` (stage 9.2e); changed by `.scratch/9-2e-small-wishes/spec-3-sections.md` on 2026-12-23: the causes of the delay are removed, the script is not written (ADR 0025)
Added: 2026-12-14

## Why

A press on a section of the menu (Лента, Список, Поиск, Входящие, Архив, Настройки) shows it after 0.5–1 s, always, on the PC and on the iPhone, both through the domain. The owner wants the wait not to be noticed: 200–300 ms at most.

## Scenario

1. The owner opens the tracker on the iPhone. The Лента loads as now. The other five sections load by themselves behind it.
2. They press «Список»: it is there at once. They choose «Игры», scroll down and press «Лента»: at once.
3. They press «Список» again: the same filter, the same place on the page. A moment later it has quietly renewed itself, and a title the bot has reported meanwhile shows its new state.
4. They press «Список» while it is open: the filter and the search are gone, the page is at its top.
5. They open a card from the Список (it loads as now) and press «‹ Список»: the Список is there at once, as they left it.
6. They press «Посмотрел» on the Лента and go to the Архив: the title is there.
7. In a lift without a network they press «Архив»: the last look of it shows, with the line «Нет связи» and «Обновить».

## Behaviour

- **The target:** from the press to the section on the screen 100 ms, never more than 300 ms, when the app holds a last look of it; on the PC and on the iPhone, through the domain. What comes from the server does not count: it arrives later and renews the page.
- **The last look:** the section as the owner left it: filter, search, unfolded groups and blocks, the scroll. It lives in the memory of the open app only. Closing the app or the tab and «Выйти» remove it; nothing is written to the device.
- **Loaded ahead:** after the first page has opened, the sections not seen yet load one after another, without holding up the open one.
- **Renewal:** each opened section asks the server for its current state and takes it in without a jump of the page; nothing moves when nothing has changed. The badge of «Входящие» is renewed with it.
- **Renewal never disturbs the owner:** it does not touch a field being typed in, an open menu or question, ticked boxes of «Выбрать и удалить несколько», an unsaved form of Настройки. It waits or is dropped.
- **After a change** (a status, a score, an added or deleted title, an item of «Входящие») the last looks of the other sections count as old and are loaded again.
- **The same section pressed again:** without filter and search, at the top, as a press on it opens it today.
- **«‹» of a card** and the browser's «Back» to a section show its last look too.
- **The address** in the browser's bar is the one of the open section with its filters, as now: a reload, a bookmark and a link from Telegram open the same.
- **The app comes back from the background** (the iPhone keeps it for hours): the open section renews quietly.
- **No network or no answer:** the last look stays with the line «Нет связи» and the button «Обновить»; the spec gives the exact text, with the hour of the last look.
- **No last look yet** (a press before the section has loaded): the section opens as soon as it comes, and the menu marks the pressed item at once, so the press is seen.
- **The script does not work or is switched off:** the menu is made of ordinary links, so the sections open as they do today.

## What changes in existing behaviour

- A section opened from the menu is a new page each time, without its filters and at its top; now it comes back as it was left, and the second press on it gives what the first gives today.
- The Лента says «nothing refreshes it» (`app/web/feed.py`); now it renews when it is opened again and when the app comes back.
- The web gets a second script of its own: ADR 0022, which extends ADR 0020. Rule 12 of `docs/coding-standards.md` and its tests follow with the ticket.
- The pages keep `Cache-Control: no-store`: the browser's own cache still holds none of them, and after «Выйти» «Back» shows no page.

## Data and external services

- No new data, no migration, no key, no `.env` name.
- No new requests to the sources: the sections read the base only. The Поиск loads ahead empty; its suggestions are asked only when the owner types.
- More requests to the app itself: up to six when it opens, one for each section opened. The answers of the test base are 5–67 KB each, about 210 KB together, before compression.

Measured on 2026-12-14:

| What | Time |
|---|---|
| The NAS from the home network: `/health`, `/login`, the style | 3–13 ms |
| Through the domain, an answer of the app that Cloudflare does not keep | 100–200 ms, most of it the way between Cloudflare and the NAS; the size hardly matters (2 KB and 63 KB differ by 10–50 ms) |
| Through the domain, the style and the scripts | about 10 ms: Cloudflare keeps them |
| The pages on the PC, a copy of the test base (58 titles): Лента 19, Список 37, Поиск 2, Входящие 22, Архив 9, Настройки 52 | ms, median of 15; the NAS is slower |
| The browser on the PC after the answer came | about 10 ms, without the posters |

These explain 0.2–0.4 s. The rest of the owner's 0.5–1 s is **not found**: a page behind the sign-in was not measured through the domain (it needs the owner's password and the code of Cloudflare Access). Candidates: the check of Access, the processor of the NAS, the polling pass in the same process, the posters, the start of a new page in Safari.

## Edge cases

- The sign-in has ended or «Выйти на всех устройствах» was pressed elsewhere: the renewal gets the answer «sign in», and the login page opens; no last look stays.
- The sign-in of Cloudflare Access has ended: its answer leads to another site, so the section opens as a whole page, and Access shows its own page.
- The app was updated while it was open: the new answer names another style or script, so the whole page loads anew instead of being mixed with the old one.
- The loading ahead must not take the notice meant for the next page (`_take_notice` removes it at the first reading).
- A title shown in a last look was deleted: a press on it gives the usual page of a title that is gone.
- A press on a button of a last look: the server decides by the current state, as today.
- Two quick presses on different sections: the last pressed one is shown; a late answer of the other one does not replace it.
- A long Список or Архив: the last looks stay within the memory of a phone; the spec sets a limit if one is needed.
- Two tabs of the browser: each has its own last looks; a change in one is seen in the other after a renewal.
- One section fails to load ahead: nothing is shown, the press loads it as usual.
- The home address over `http`: works the same.

## Out of scope

- The cards and the «Просмотр»: they open as now.
- The very first opening of the app after it was closed.
- Work without a network: only the last look is seen, nothing can be changed.
- The bot.
- Cloudflare, the tunnel and the NAS: they belong to the NAS project. If the measurement finds the cause there, the stage writes it down for that project.

## Decisions

With the owner:
- The last look at once, then a quiet renewal (over an empty frame with grey lines, and over waiting for fresh data only).
- The six sections and «‹»; not the cards.
- The last looks live only while the app is open (over keeping them on the device).
- The filter and the place on the page come back; a second press on the open section resets them.
- The other sections load ahead, so the first visit is quick too.
- A second script of our own is allowed (ADR 0022).
- Stage 9.2e, **after** ideas 005 and 006.

By the agent:
- Measure first: the missing part of the delay may be a plain fault that can be put right for every page, the cards too.
- The limit of 300 ms holds for what the owner sees, not for the server's answer: the way through the domain alone takes 100–200 ms.
- Shown before asking, since no speed-up of the server can take away the way to it.
- «Нет связи» and the renewal after the background: without them the owner could take an old look for a fresh one.

## Owner check

On the test bot's web on the PC, then on the NAS through the domain, PC and iPhone:
1. Open the app, wait 3 seconds, press all six sections one after another: each is there at once.
2. Список → «Игры» → scroll down → Лента → Список: the filter and the place are kept. Press «Список» again: everything is reset.
3. Open a card from the middle of the Список, press «‹ Список»: the same place at once.
4. Press «Посмотрел» on the Лента, open the Архив: the title is there within a second.
5. On the iPhone switch on the airplane mode, press «Архив»: its last look and «Нет связи». Switch the mode off, press «Обновить»: the line is gone.
6. Настройки: change a field, do not save, wait 5 seconds: what was typed stays.
7. «Выйти», then «Back» in the browser: the login page, no sections.

## Tests

- The suite has no browser: what the server gives is tested, the script is checked by hand (as ADR 0020), on the PC and on the iPhone.
- The loading ahead takes no notice and changes nothing in the base.
- The answer to a renewal without a sign-in; after an update of the app (another style address).
- Every section has what the script needs, and the menu stays made of ordinary links.
- The static folder holds `htmx.min.js`, `copy.js` and the new script, nothing else; each page loads them with `defer`; the `Content-Security-Policy` is unchanged.
- The times before and after, by the same measurement, are written next to the spec.

## Open questions for the stage

- Where the rest of 0.5–1 s goes: measure a signed-in page through the domain in the browser pane (the owner signs in there) and on the iPhone, before the spec chooses the means.
- The script's own work, or HTMX with a small script around it; how the pieces of a page that HTMX has changed are kept and come back alive.
- How a renewal takes in the new page without a jump: the whole section, or only what differs.
- The back bar of idea 006 carries the page a card was opened from in the address, today it is read from the `Referer`: both have to give the right page when a section is opened without a new page.
- Compression of the app's answers: hardly a gain through the domain by the measurement; worth it or not at home.
- The name of «the last look» in the glossary («копия» is taken by the copies of the database).
