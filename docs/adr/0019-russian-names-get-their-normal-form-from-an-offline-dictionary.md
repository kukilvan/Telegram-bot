# Russian names are put into their normal form by an offline dictionary (pymorphy3)

Status: accepted

Posts write a title in whatever case the sentence needs, and the sources search what they are given: «Ведьмака 4» and «Гарри Поттеру» found nothing (`.scratch/9-2b-inbox-names/posts.md`, 2026-12-04).

The owner decided (spec section 3 and decision 1 of stage 9.2b): **the offline dictionary pymorphy3** (MIT; the packages `pymorphy3`, `pymorphy3-dicts-ru`, `dawg2-python`, and `setuptools`, which pymorphy3 needs on Python 3.12) puts the head of a name into the nominative (`app/tracker/name_forms.py`). No key, no network.

Considered and rejected:
- **Endings tried in the search**: 2–4 more requests for every Russian name (a TMDb search, an IGDB one) and false forms that a source sometimes matches.
- **An AI model**: ADR 0010 (rules, no AI, no new key).

## Measured before it went in (2026-12-04, ticket 9.2b.02)

The limits of the spec: a load over 3 s or more than 60 MB of memory goes back to the owner (the NAS gives the app 512 MiB).

- Load on the owner's PC (Windows, Python 3.12.10), five runs: the import and the dictionary 0.14–0.17 s, the dictionary alone 0.08–0.11 s.
- In a container of the test bot's image: the load 0.08 s; a process that has the app imported grows from 28 to 48 MB (RSS; 49 MB after some hundred words), `docker stats` of the container from 21 to 42 MiB — **about 21 MB**.
- The image: **24.5 MB more** unpacked (10.6 MB compressed): the dictionary 15.7 MB, setuptools 7.3 MB, pymorphy3 0.5 MB.
- The whole app, idle right after its start (containers without a network, a made-up token): 214–222 MB both without and with this change, as the test bot's container shows (213 MiB). With the dictionary loaded about 235–245 MiB of the NAS's 512.

## Consequences

- The dictionary is loaded at the first message the bot takes in, outside any write session, and kept; a failure to load goes to the log once and every name is searched as written.
- A new version of the dictionary comes only with a rebuild of `requirements.lock`; the tests of `tests/test_tracker_name_forms.py` run on the real one and show what it changed.
- The dictionary guesses, and the rule of the head cannot tell every genitive from an apposition: some names come out wrong or stay in their case (KI-98). The candidates keep their written form, so nothing else depends on the guess.
- One refinement of the spec's rule (3.2, 3.3): «мастера» and «маргариты» may each be a plural nominative too, so for nouns joined by «и» the likeliest case they share decides, not «every noun may be nominative»; without it the spec's own example «Мастера и Маргариты» → «Мастер и Маргарита» does not come out.
- Also narrower than the letter of 3.2: an apposition needs the same number besides the same case (else «Игры престолов», read as a genitive, would join «престолов»), and a noun that may be nominative takes only a nominative after it («Игры разума»). A name that starts with another part of speech than an adjective, a participle or a noun («В поисках Немо») has no head.
