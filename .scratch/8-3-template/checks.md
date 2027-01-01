# What was checked for the spec of 8.3 (2027-01-01)

## The trial template

`git archive` of `app`, `tests` (without `test_test_bot.py`), `tools`, the Docker files, the scripts, `docs/backups.md`, `docs/outside-access.md`, `docs/code-map.md`, `docs/adr`: 753 files, 11 MB.

- Windows, one process, with made-up keys: 8619 passed, 9 failed, 3 skipped, 716 s. Failed: the two known ones (`PROJECT_CONTEXT.md`, "Environment"); six of `test_restore.py` about `docs/nas-move.md` and `CONTEXT.md`; `test_web_login.py::test_the_glossary_names_the_search_and_settings_screens`.
- Linux, `python:3.12.16-slim` in Docker: 8605 passed, 7 failed (the same without the two known ones), 19 skipped (Windows PowerShell), 522 s. So the two known failures and KI-112 are of Windows.

Mentions in comments: `KI-` 148 in `app`, 161 in `tests`; «spec N» 416 and 258; «stage N» 168 and 141; «ticket» 9 and 101.

Real posts outside their fixtures (8 words in a row): `tests/test_web_inbox_variants.py`, `tests/test_tracker_candidates.py`.

## Countries

`GetItems` for Hades II by country, all answered: il ru us gb de fr es it nl pl ua kz tr ca au nz br mx ar in jp kr se no fi dk ch at be pt cz ro hu gr bg ie by am ge az uz ae sa za sg (45).

Written by Steam → read by `currency_of`: `C$ 23.39`, `R$53,39`, `Mex$ 200.99`, `₹780.00`, `¥2,040`, `₩ 19,200`, `201,00 kr`, `CHF 20.10`, `47.40 AED`, `36.89 SR`, `R 162.00`, `S$15.60`, `4 560,00₸` — all read. Yen and won come in hundredths like the rest (`204000` for ¥2,040).

`zone.tab` of `tzdata`: `Europe/Moscow` RU, `Asia/Jerusalem` IL, `Europe/Kyiv` UA, `America/New_York` US; no line for `Europe/Kiev`, `Asia/Tel_Aviv`, `US/Eastern`.

## MyAnimeList

Shikimori, the 300 most popular anime and 50 announced ones: `malId` is the same number as `id` in all 350.

## Terms of the sources

| Source | What matters here | Read |
|---|---|---|
| TMDb | the sentence «This […] uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB»; its logo, less prominent than our own name, colours and shape unchanged, in an «About» or «Credits» place; nothing kept over 6 months; no passing on of its content; free for non-commercial use | https://www.themoviedb.org/api-terms-of-use, https://developer.themoviedb.org/docs/faq |
| Steam Web API | the key is not shared; nothing may look endorsed by Valve; 100,000 requests a day | https://steamcommunity.com/dev/apiterms |
| IGDB | free for non-commercial use; whether it asks for a mention was not found — it is mentioned anyway | https://api-docs.igdb.com/ |
| AniList | free for non-commercial use, no mass collection, its name not in the name of a project; known from a search answer, the page itself did not open | https://docs.anilist.co/guide/terms-of-use |
| HTMX | Zero-Clause BSD, no notice required | its `LICENSE` |

Not read: the terms of Shikimori (ticket 05 looks).

## GitHub

- At most 20 topics, each of lowercase letters, digits and hyphens, up to 50 characters.
- The picture for links: PNG, JPG or GIF under 1 MB, best 1280 × 640; the page names only the way through Settings.
- Pages on the free plan: public repositories only (from a search answer). From a branch's root or `/docs`, or by a workflow.
- Actions: free for public repositories; a private one on the free plan has an allowance of $12 a month, about 2000 minutes of Linux.
- Scanning for secrets and push protection: by default in public repositories.
- A copy made from a template has an unrelated history.
- `actions/checkout@v7`, `actions/setup-python@v7`, both advise `permissions: contents: read`.

The account has no repository `release-tracker` yet.
