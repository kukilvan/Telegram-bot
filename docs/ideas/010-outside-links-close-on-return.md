# Idea 010: a page opened from the app closes when the owner comes back

Status: taken in by `.scratch/9-2e-small-wishes/description.md` (stage 9.2e)
Added: 2026-12-18

## Why

- On the owner's iPhone the tracker runs as an app from an icon on the home screen (added through Yandex Browser; on iPhone every browser and every such app runs on Safari's engine).
- Every outside link of the web has `target="_blank"`. In the app from the icon the iPhone opens such a link in its own temporary in-app tab, with a cross at the top left.
- What happened on 2026-12-18: the card of GTA 6 → «Страница перевода» → the page of ZoG (zoneofgames.ru) → the owner played the video at its bottom → the cross. The app came back, but the video went on: its sound, and the Dynamic Island showed it playing; a press on the Island brought the page back. The cross only hides the in-app tab, and a page that plays goes on in the background. Closing the app by a swipe did not stop it either; only the second swipe and about 10 seconds did.
- This is how the iPhone treats its in-app tab, not a fault of our code. What the owner wants: links open as now, but when they come back to the app, the page opened from it is closed for good, with its video.

## Scenario

1. On the iPhone, in the app from the icon, the owner opens the card of GTA 6 and presses «Страница перевода».
2. The page of ZoG opens as now, in the in-app tab. They play the video.
3. They press the cross (or come back to the tracker in any other way, the app switcher included).
4. The tracker is in front, as they left it. No sound, nothing on the Dynamic Island: the page was closed. To see it again they press the link again.

The same for every outside link: the stores under «Платформы» (Steam and the others), «Страница перевода», «Открыть в TMDb / Shikimori / IGDB» in the menu of the card and in the «Просмотр», the picture of a video post and «Пост ↗» in «Входящие», and, once idea 008 is built, «Трейлер» and «Обзоры».

## Behaviour

- Only in the app from the icon (the page runs standalone: `display-mode: standalone`, on the iPhone also `navigator.standalone`). In an ordinary browser tab, on the PC or on the phone, outside links open in a new tab exactly as now and nothing closes by itself.
- A press on an outside link in the app from the icon: the page opens where it opens now. The app keeps a handle of the window it opened.
- When the app becomes visible again (`visibilitychange` to `visible`, `pageshow`), it closes every window it opened and still holds. Nothing is shown about it: no notice, no question.
- Two links opened one after the other without coming back: both are closed on the return.
- The opened page gets no hold on the tracker: it has no `window.opener`, and nothing of where the press came from is sent (`noopener`, `Referrer-Policy: same-origin` stays).
- Without the script (not loaded, an error) every link works as now, by its own `href` and `target`.
- No new texts in the interface.

The fallback, only if the owner's check shows the iPhone gives no handle that can close its in-app tab:
- On the iPhone, in the app from the icon, an outside link opens in Yandex Browser as an ordinary tab, through its own address `yandexbrowser-open-url://<the address, encoded>`. The owner comes back by the app switcher or «◀ Трекер» at the top left; the tab stays in Yandex Browser and is closed there as any tab; whether its video stops when the owner leaves Yandex Browser is part of the check.
- If Yandex Browser is not on the phone (the page of the app did not go to the background within about 1.5 s), the link opens as now.
- On the PC and in an ordinary browser tab: as now.

## What changes in existing behaviour

- In the app from the icon an outside page no longer lives on after the owner comes back; they cannot go back to it, only open it again.
- To keep a handle of the window, the app opens outside links by a script, not only by `target="_blank"`. The links stay ordinary links in the markup.
- `docs/coding-standards.md` rule 12 allows one script of our own (`copy.js`, with the second job of ADR 0021 and the second script of ADR 0022); this is one more job, so ADR 0024 allows it. ADR 0004 (no front end of our own) is not overturned: the script is small and has one job.
- The bot does not change: its links open in Telegram.

## Data and external services

- No new data, no migration, no key, no `.env` name, nothing for `docs/nas-changes.md`, nothing paid.
- The fallback uses the address scheme of Yandex Browser for iOS (`yandexbrowser-open-url://`); whether the present version still takes it is checked on the owner's iPhone.
- The `Content-Security-Policy` does not change.

## Edge cases

- The owner comes back to the app without closing the in-app tab (the app switcher, a notice): the page is closed all the same — that is the wish.
- The opened page goes on to another site or opens a page of its own: only the window the app opened is closed; a window opened by that page is not ours to close.
- A link that hands over to an app of its own (YouTube, Steam, Telegram open their apps on the phone): no window is left in the tracker's hands, nothing to close; the other app is left as it is.
- The app was closed and opened again while the page was open: the handle is gone with the old app, the page is not closed by the new one; it stays as today (on 2026-12-18 it took a second swipe of the app). Rare once the closing works: the page is closed at the first return.
- The same link pressed twice: two windows, both closed on the return.
- The window was already closed by the owner: nothing happens.
- No network: the outside page shows its own error, as now; the app is not touched.
- A long press on a link («Открыть в новой вкладке», «Скопировать»): the iPhone's own menu, the script does not step in.
- A press with a modifier on the PC (Ctrl, the middle button): the browser's own behaviour, as now.

## Out of scope

- The links in the bot's messages.
- Stopping or pausing the video of the outside page itself: the app cannot reach into another site.
- Showing outside pages inside the tracker's own window.
- The PC and ordinary browser tabs.

## Decisions

- With the owner: the page closes itself on the return (not «leave as it is», not «open inside the app window»); all outside links; only in the app from the icon; build the closing at once and check it on the iPhone, without a separate trial page first; if the closing does not work on the iPhone, the fallback is Yandex Browser (not Safari, not the in-app tab as now).
- By the agent: the opened page must not get `window.opener` (the protection `noopener` gives today stays), so the script opens the window in a way that keeps the handle for the app and gives the page none — the spec picks the way that works on the iPhone; the closing runs on every return, with no notice; a link stays an ordinary link in the markup, marked for the script, so it works without the script; one more script job needs an ADR (rule of ADR 0022), hence ADR 0024; this sits in stage 9.2e with idea 008, whose «Трейлер» and «Обзоры» open YouTube and need the same.

## Owner check

On the iPhone, in the app from the icon:
1. The card of GTA 6 → «Страница перевода» → play the video at the bottom → the cross: the tracker is in front, no sound, the Dynamic Island is empty.
2. The same, but come back through the app switcher instead of the cross: the same result.
3. A store button under «Платформы» and «Пост ↗» in «Входящие»: they open, and the return closes them.
4. The same links in Yandex Browser in an ordinary tab, and on the PC: they open in a new tab as now, nothing closes by itself.
If step 1 fails, the fallback is built and checked: the link opens in Yandex Browser, the tracker stays as it was.

## Tests

- Every outside link of the templates (each `target="_blank"` today) carries the mark of the script and keeps `rel="noopener"`; no internal link carries it.
- `tests/test_web_faults.py`, `tests/test_web_layout.py`: the new script (or the new job of a present one) is the only change to the scripts allowed by rule 12; still no inline script, no `on…=`; the `Content-Security-Policy` is the same.
- The suite has no browser: the behaviour itself is checked by hand on the iPhone and the PC (as ADR 0022 says for its script).

## Open questions for the stage

- Does the iPhone, in an app from the icon, give `window.open` a handle that `close()` works on for its in-app tab? The first ticket finds out on the owner's iPhone; the answer decides between the closing and the fallback.
- Which way of opening keeps the handle and gives the page no `window.opener` on the iPhone (a blank window first, then its address; or `window.open` with the address and the opener cut after).
- A third file or one more job for `copy.js`: the spec decides.
- How the owner opens the test bot's web as an app from the icon on the iPhone for the check (the home address over `http`, `docs/test-bot.md`), since the in-app tab appears only there.
- Does Yandex Browser for iOS still take `yandexbrowser-open-url://` (only if the fallback is needed).
