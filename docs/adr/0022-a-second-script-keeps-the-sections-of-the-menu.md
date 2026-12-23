# A second script of our own keeps the sections of the menu and shows them at once

Status: superseded by 0025 (never built: the measurement found another cause)

Extends ADR 0020 and 0021, which allowed one script of our own, `app/web/static/copy.js`, and asked for an ADR for another one.

The owner waits 0.5–1 s at each press on a section of the menu (`docs/ideas/007-fast-tabs.md`). Each press loads a whole page from the NAS, and the way through the domain and Cloudflare alone takes 100–200 ms for every request, however quick the app is. The owner wants 200–300 ms at most and chose to see the section as they left it at once, renewed a moment later. HTML, CSS and HTMX can replace a page in place, but they cannot keep several pages with their filters and scroll, load them ahead, and show one before the server answers.

So the web gets a second script, for the sections of the menu and «‹» to them only. Its limits: the pages it keeps live in the memory of the open app, never on the device, and go with «Выйти»; it asks only our own app; it uses no `eval`, and the `Content-Security-Policy` does not change; the menu stays made of ordinary links, so without the script everything opens as before.

Options that lost:
- **Only a quicker server and smaller answers**: the way to the NAS stays, so 300 ms would not always be kept.
- **HTMX alone** (`hx-boost`): no new page is started, but the section still waits for the server.
- **The browser's loading ahead** (speculation rules): Safari on the owner's iPhone cannot be relied on for it.
- **A service worker or the browser's cache**: private pages would be kept on the device, which `no-store` forbids on purpose, and at home over `http` a service worker does not work at all.
- **A React front end** (ADR 0004 leaves the way open): a rewrite of the whole web for one delay.

## Consequences

- The ticket that writes the code changes rule 12 of `docs/coding-standards.md` and its tests to the two scripts. A third one, or a new job for either, needs its own ADR again.
- The pages keep `Cache-Control: no-store`.
- What the owner sees for a moment can be old; the app has to say so when it cannot renew it («Нет связи»).
- The suite has no browser: each change to the script is checked by hand on the PC and on the iPhone.
