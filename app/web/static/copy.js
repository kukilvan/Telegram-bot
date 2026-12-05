// The one script of our own (ADR 0020): «Скопировать сведения» puts the error details on the clipboard.
// One listener on the document catches a press on `button[data-copy]` (buttons HTMX brings later too); the text is the
// `textContent` of the element the button names. Over https and on localhost — `navigator.clipboard`; at home over
// http, where that API does not exist, a temporary textarea and `execCommand("copy")`. The answer goes into the
// `.copy-answer` of the button's `.copy-box`. Nothing is sent or stored, nothing else is touched, no eval.
"use strict";
(function () {
  var DONE = "✓ Скопировано — вставьте в чат проекта трекера";
  var REFUSED = "Не скопировалось — нажмите «Показать текст ошибки» и скопируйте текст оттуда";

  function oldWay(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.className = "copy-scratch";
    document.body.appendChild(area);
    area.select();
    area.setSelectionRange(0, text.length);
    var done = false;
    try {
      done = document.execCommand("copy");
    } catch (error) {
      done = false;
    }
    document.body.removeChild(area);
    return done;
  }

  function copy(text) {
    if (window.isSecureContext && navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(
        function () { return true; },
        function () { return oldWay(text); }
      );
    }
    return Promise.resolve(oldWay(text));
  }

  function say(button, done) {
    var box = button.closest(".copy-box");
    var answer = box ? box.querySelector(":scope > .copy-answer") : null;
    if (!answer) return;
    answer.textContent = done ? DONE : REFUSED;
    answer.classList.toggle("refused", !done);
    answer.hidden = false;
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest ? event.target.closest("button[data-copy]") : null;
    if (!button) return;
    var source = document.getElementById(button.getAttribute("data-copy"));
    if (!source) {
      say(button, false);
      return;
    }
    copy(source.textContent).then(function (done) { say(button, done); }, function () { say(button, false); });
  });
})();
