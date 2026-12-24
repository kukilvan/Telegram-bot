# Answers for the spec of 6.7

Taken 2026-12-24, without the owner's data and without the key.

- `getitems-types.json` — real: `GetItems` with `include_basic_info`, in English, for the numbers of well-known games. 476620 is an additional app (`type` 14) of 476600, 3241970 a demo (`type` 1) of 3105440, 1106880 an open beta Steam calls a game (`type` 0) beside the game 858820, 885160 no app any more (`success` 15, `appid` 0: its number is in `id`).
- `library-shown.json` — the real shape of `GetOwnedGames` with made-up games and playtimes.
- `library-hidden.json` — the whole answer for a profile whose library the key does not see (HTTP 200).
- A refused key and no key at all: HTTP 401, `text/html`, no JSON.
