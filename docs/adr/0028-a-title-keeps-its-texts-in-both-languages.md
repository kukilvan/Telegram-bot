# A title keeps its texts in both languages; its own columns hold the language of now

Status: accepted

Stage 8.2 gives the titles English names, descriptions, genres and posters when the app speaks English. The name of a title is read in hundreds of places through `titles.name`, always in the one language of the instance (ADR 0027). The sources give one language per request (TMDb, Steam), and some texts cannot be asked for again as they were: a name the owner's title got in October may have changed at its source since.

**The columns of `titles` stay what everybody reads, and hold the texts in the language of now.** A new column `titles.language` says which language they are in. Beside them the table `title_texts` keeps one row per title and language with the name, description, genres and poster as the source gave them. The names of seasons and of franchise films are kept the same way in a JSON column `names` of their own rows, because a season can be renumbered and its record is what moves with it.

A change of the language, in the write session of the save, puts the stored texts of the new language into the columns. A title without them keeps the old ones, `titles.language` still names the old language, and that is the whole list of what is left to translate: no queue, no cursor, nothing to lose in a restart.

Options that lost:
- **Overwrite the names and ask again on every change:** nothing to store, but every change costs a round over all the sources, a source that is down leaves a mix, and going back to Russian does not bring back exactly what was there.
- **`name_ru`, `name_en` columns read by the language of now:** every reader, query and test of `titles.name` changes, for the same result.
- **Ask the sources for both languages always:** twice the requests of every poll and add for a language most instances never use.

## Consequences

- Whoever writes a text of a title writes both places through one function of `storage`; nothing else touches the two.
- Going back to a language that was on before is instant and exact, with no request.
- A snapshot of a source says which language it was asked in: a poll that began before the change must not write Russian names into an English list.
- The texts of the language that is off grow old: a poll renews the poster and the names of seasons only in the language of now.
- A third language is more rows, not a new structure.
