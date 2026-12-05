# The web has one small script of its own: it copies the error details

Status: accepted

The web is Python with HTMX and CSS (ADR 0004). Since stage 9.2 every description has read that as «no JavaScript of our own»: a variant that needs it is named as such before the owner chooses, and taking it needs an ADR. In the spec of the frame of 9.2c (`.scratch/9-2c-interface/spec-1-frame.md`, section 7) the owner asked for a way to send an unexpected error to the tracker's project in the Claude app. The page «Не получилось» gets the error details: a code, the request and where in the code it broke, masked like the log. HTML alone can show them but cannot put them on the clipboard. The owner chose the button «Скопировать сведения» over selecting the text by hand, and kept «Показать текст ошибки» (an HTML popover, no script) as the way when the button fails.

So `app/web/static/copy.js` is the one script of our own. It holds one `click` listener on the document for `button[data-copy]`. It copies the text of the element the button names: with `navigator.clipboard` in a secure context (`https` outside, `localhost`), and with a temporary `<textarea>` and `execCommand("copy")` at home over `http`, where that API does not exist. Then it shows a line saying whether that worked. It sends nothing, stores nothing, changes nothing else and uses no `eval`. It is served from `/static` and loaded with `defer`, so the `Content-Security-Policy` stays as it is (`default-src 'self'`, no inline script).

Options that lost:
- **Select and copy by hand** (variant Д1): no script, but on an iPhone it takes a long press and a menu, and the owner wanted a button.
- **The HTMX attribute `hx-on`**: inline JavaScript that the page turns off (`allowEval: false`, the CSP).
- **A downloaded text file**: awkward on an iPhone, and the details would have to be kept on the server.

## Consequences

- Every other piece of behaviour in the browser is still HTMX and CSS. Any other script, or a second job for `copy.js`, needs its own ADR.
- `docs/coding-standards.md` gets a rule with a test: the static folder holds no script but `htmx.min.js` and `copy.js`, and the templates hold no inline script or style.
- The copy is not tested by the suite (it has no browser). Each change to `copy.js` is checked by hand in a browser, over `https` and over `http`.
