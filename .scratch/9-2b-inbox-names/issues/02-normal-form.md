# 02: The normal form of a Russian name (pymorphy3, ADR 0019), «Найти» by it

Status: in review
Complexity: medium (one pure module and a dependency, measured before it goes in)
Blocked by: 01

Spec: `../spec.md`, section 3 (all of it), section 7.4, the `name_forms` row of section 1, the «The dictionary fails to load» and «A name message in lower case» rows of section 8, the «Нормальная форма», «Кандидат», rule 7, ADR, code map, tests map and `docs/nas-changes.md` lines of section 9, the «normal forms» line of section 10, decision 1 of section 12; of 2.10 only the table (posts 27 and 32). Terms — `CONTEXT.md`. ADRs to read: 0007 (one process), 0010 (rules, no AI, no key). Standards — rules 4, 5, 7, 9, 11, and the header of `requirements.lock` (how it is rebuilt).

## What to do

Work in this order; each step leaves the suite green.

1. **Measure first** (3.1), before any change of the app: the packages in a scratch place; the load time of the dictionary on the PC; the memory of the process before and after the load in the test bot's container (`docker stats`); the added size of the image; the forms of 3.3 as the dictionary really gives them. A load over 3 s or more than 60 MB of memory: stop and ask the owner before going on (the NAS gives the app 512 MiB).
2. **The dependency**: `pymorphy3`, `pymorphy3-dicts-ru`, `dawg2-python`, `setuptools` in `requirements.txt` as 3.1 needs them; `requirements.lock` rebuilt by its header and installed into `.venv`.
3. **`app/tracker/name_forms.py` (new)** (3.2): `normal(name) -> str`; the dictionary loaded once at the first call and kept; a failure to load is logged once and every name stays as written.
4. **«Найти»** (3.4, 7.4): the query of a new and of a joined item is the first candidate in its normal form (`inbox._new_item`, `_join`); the dictionary is never loaded inside a write session; the candidates themselves keep the written form; items stored before keep their query.
5. **Docs.** ADR `docs/adr/0019-…` with the measured numbers (3.4); `CONTEXT.md`: the new term «Нормальная форма» and its mention in «Кандидат»; rule 7: the row of `name_forms`; `tools\code_map.py`; `docs/tests-map.md`; no entry in `docs/nas-changes.md`. A form the dictionary gets wrong and that costs a variant — `KNOWN_ISSUES.md`.

## Done when

- [ ] The measured numbers are within the limits (or the owner agreed) and stand in ADR 0019.
- [ ] The examples of 3.3 pass on the real dictionary; a form that comes out different is written into the test as it comes out, with a comment.
- [ ] A failing load (the loader replaced) leaves names as written, with one log line.
- [ ] The queries of the posts 27 and 32 are «Гарри Поттер» and «Ведьмак 4», a joined item's query too.
- [ ] The test bot's image builds from `requirements.lock`; pyflakes clean; code map rebuilt; the full suite green.

## Tests to add

The «normal forms» line of section 10; the query of a new and of a joined item; items stored before keep theirs.

## Owner check

The session starts the test bot and writes the launch result and the measured numbers. In Telegram, in the **test bot's** chat: forward the posts about «Гарри Поттеру» and «Ведьмака 4» once more, one at a time, without answering «Что это?»; then send `стоп` and press «🗑 Не сохранять» under the question about it. In the browser, `http://localhost:8080`, «Входящие», «Найти» of each: the search field holds «Гарри Поттер» and «Ведьмак 4». With the kind «Сериал» «Гарри Поттер» finds the series of 2026. For «Ведьмак 4» an empty or unrelated result is expected: the way to «The Witcher IV» is the next ticket. «Не так»: «Гарри Поттеру» or «Ведьмака 4» in the field.
