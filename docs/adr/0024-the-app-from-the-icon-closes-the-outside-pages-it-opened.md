# The app from the icon closes the outside pages it opened when the owner comes back

Status: accepted

Extends ADR 0020, 0021 and 0022, which allow scripts of our own only with an ADR for each new job.

On the owner's iPhone the tracker runs as an app from the home screen. Its outside links (`target="_blank"`) open in the iPhone's in-app tab, whose cross only hides the page: a video on it goes on playing after the owner is back in the tracker, and closing the app does not always stop it (`docs/ideas/010-outside-links-close-on-return.md`). HTML can only say where a link opens; it cannot close what it opened. Only a script that opened the window holds a handle that can close it.

So outside links get one more job for a script of our own, in the app from the icon only (`display-mode: standalone`): open the outside page while keeping its window, and close every such window when the app becomes visible again. Its limits: the opened page gets no `window.opener` and no referrer, as with `noopener` today; the links stay ordinary links with `href`, `target="_blank"` and `rel="noopener"`, so without the script they work as now; in an ordinary browser tab the script does nothing; no `eval`, no inline script, and the `Content-Security-Policy` does not change. If the iPhone gives no handle that can close its in-app tab, the job becomes, on the iPhone in the app from the icon only, opening the link in Yandex Browser (`yandexbrowser-open-url://`), the owner's fallback; otherwise as now.

Options that lost:
- **Leave it as it is**: the owner has to pause every video before the cross, or close the app twice.
- **Open outside pages in the app's own window** (no `target`): on the iPhone an out-of-scope page still goes to the in-app tab, and on the PC it would take the place of the tracker.
- **Always another browser on the iPhone**: one more app to go through for every link; kept only as the fallback.
- **Pause the video of the other site**: a page cannot reach into another site.

## Consequences

- The ticket that writes the code changes rule 12 of `docs/coding-standards.md` and its tests to allow this job (a third file or `copy.js`, as the spec of 9.2e decides).
- Every outside link of the templates carries the mark of the script; a new outside link has to carry it too, and a test says so.
- The suite has no browser: each change is checked by hand on the iPhone, in the app from the icon, and on the PC.
- Note of 2026-12-23 (checked on the iPhone): a link that an app of the phone takes (a store, a post of Telegram) is left to itself — a window the script opened for it stayed blank over the tracker. YouTube is one of them («Трейлер», «Обзоры», ticket 9.2e.06).
