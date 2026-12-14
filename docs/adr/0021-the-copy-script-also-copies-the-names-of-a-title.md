# The copy script also copies the names of a title

Status: accepted

Extends ADR 0020, which allowed one script of our own, `app/web/static/copy.js`, with one job (the error details) and asked for an ADR for a second one.

The owner wants to press a title's name in the card or the «Просмотр» and have it on the clipboard, to search for it on other sites or to send it (`docs/ideas/005-copy-name-and-poster.md`). HTML, CSS and HTMX cannot write to the clipboard. `copy.js` already does, over `https` and at home over `http`.

So `copy.js` gets a second job: a press on a name of a title copies that name and shows the notice «Скопировано: <name>», or that it did not work. Its limits stay: one file, it copies only text that is already on the page, sends nothing to another site, stores nothing, uses no `eval`, and the `Content-Security-Policy` does not change.

Options that lost:
- **A second script for the names**: two files with the same two ways of copying.
- **Select and copy by hand**: what the owner has today; awkward on a phone.
- **A share button of the system**: it needs a script too, works over `https` only, and sending is half of the need.

## Consequences

- The full-screen poster of the same idea gets no script: it is an HTML popover.
- The ticket that writes the code changes rule 12 of `docs/coding-standards.md` and its tests to the two jobs. A third job, or another script, needs its own ADR again.
- As in ADR 0020, the suite does not test the copying itself: each change is checked by hand in a browser, over `https` and over `http`.
