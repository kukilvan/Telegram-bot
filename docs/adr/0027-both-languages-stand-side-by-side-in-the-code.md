# Both languages of a text stand side by side in the code; the language is one value of the process

Status: accepted

Stage 8.1 makes the app speak Russian or English, one language per instance (ADR 0001). About 1260 Russian strings stand in 103 modules, 264 of them with values inside, and about 130 lines in the templates. The present tests hold about 7600 Russian strings and must stay as they are: they prove that nothing changes for the owner.

**A text is written as a pair where it is used:** `say("Сохранено", "Saved")` gives the text of the language of now. A text that is a constant of a module or of a table is `Phrase("Сохранено", "Saved")`: a `str` that holds the Russian and gives the text of now when it is shown (`str()`, an f-string, a template). No keys, no catalogs, no new package.

**The language of now is one value of the process** (`app/language.py`): read once at the start, before anything speaks, and set again by the save of Settings after its commit. This departs from rule 2 of the coding standards (the time zone is read from the database where it is used). The words are made in pure modules that have no database, in hundreds of places; the bot and the web are one process (ADR 0007), so there is one writer and nothing to drift from.

**The text of an event is stored in both languages.** Messages are stored as text when an event is found, so a change of the language would leave the queue and «Недавно» in the old one. The check that finds events is pure: it is run once in each language, and the words that differ go into the payload under `en`.

Tried on copies of the repo on 2026-12-25, with 292 constants turned into phrases:

| `Phrase` is | The present tests |
|---|---|
| a `str` that holds the Russian | all pass, but the two known on Windows and two that see the new module |
| an object that is no `str` | over 300 failures in the part that ran, one test module not even loaded |

Options that lost:
- **gettext** (Babel, `.po` files): the source language has three plural forms and gettext expects two; every text with a value inside is rewritten; a missing translation is silent; a package and a build step. Its strength is many languages and outside translators: a third language is out of scope.
- **A dictionary «Russian → English» of our own**: the same rewriting, and the pair is torn apart, so an edit of one side forgets the other.
- **A file of keys per language**: 1260 invented names, and the code no longer shows what it says.
- **Reading the language in every request, press and job**: one forgotten door speaks Russian for ever.

## Consequences

- A text in one language only cannot be written with `say` and `Phrase`; a test finds a Russian string outside them (spec 8.1, section 8).
- **The weak place:** a `Phrase` given as it is to `", ".join`, to JSON or to a button of aiogram stays Russian in silence. It leaves a module through `str()`; a test holds this for the names of modules, and the sweep in English looks for Russian letters in what the app shows.
- Modules grow by the English half; those near 400 lines are split.
- A third language would mean a third argument at every place, or a new decision.
- An event found before this change has no English and stays Russian in «Недавно» for its 7 days.
