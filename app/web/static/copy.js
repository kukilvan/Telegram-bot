// The script that copies, with two jobs: the error details (ADR 0020) and the names of a title (ADR 0021).
// 1. «Скопировать сведения», a `button[data-copy]`, puts the `textContent` of the element it names on the clipboard;
//    the answer goes into the `.copy-answer` of the button's `.copy-box`.
// 2. A press on a name, `[data-copy-name]` (a click, Enter or Space), copies that name and shows the notice `#copied`.
//    A click that ends a selection of text copies nothing. The notice goes after 5 s, at the next click and at a scroll.
// One click and one keydown listener on the document (what HTMX brings later works too). Over https and on localhost —
// `navigator.clipboard`; at home over http, where that API does not exist, a temporary textarea and
// `execCommand("copy")`. Only text of the page is copied; nothing is sent or stored, nothing else is touched, no eval.
"use strict";
(function () {
  var ENGLISH = document.documentElement.lang === "en";  // the page says its language (`<html lang>`)
  function say(ru, en) { return ENGLISH ? en : ru; }
  var DONE = say("✓ Скопировано — вставьте в чат проекта трекера", "✓ Copied — paste it into the tracker project chat");
  var REFUSED = say("Не скопировалось — нажмите «Показать текст ошибки» и скопируйте текст оттуда",
    "Not copied — press “Show the error text” and copy the text from there");
  var NAME_DONE = say("Скопировано: ", "Copied: ");
  var NAME_REFUSED = say("Не скопировалось — выделите название и скопируйте вручную",
    "Not copied — select the name and copy it by hand");
  var NOTICE_TIME = 5000;
  var SCROLL_GRACE = 300;  // the old way can move the page by itself
  var SCROLL_PAUSE = 150;  // scroll events closer than this are one scroll

  // `back` is what takes the focus again: the textarea takes it away
  function oldWay(text, back) {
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
    if (back) back.focus({ preventScroll: true });
    return done;
  }

  function copy(text, back) {
    if (window.isSecureContext && navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(
        function () { return true; },
        function () { return oldWay(text, back); }
      );
    }
    return Promise.resolve(oldWay(text, back));
  }

  function answerOf(button, done) {
    var box = button.closest(".copy-box");
    var answer = box ? box.querySelector(":scope > .copy-answer") : null;
    if (!answer) return;
    answer.textContent = done ? DONE : REFUSED;
    answer.classList.toggle("refused", !done);
    answer.hidden = false;
  }

  var hideTimer = 0;
  var shownAt = 0;
  var scrolledAt = 0;

  function hideNotice() {
    var notice = document.getElementById("copied");
    clearTimeout(hideTimer);
    if (notice) notice.hidden = true;
  }

  function showNotice(name, done) {
    var notice = document.getElementById("copied");
    if (!notice) return;
    clearTimeout(hideTimer);
    notice.classList.toggle("refused", !done);
    notice.hidden = false;
    notice.querySelector("span").textContent = done ? NAME_DONE + name : NAME_REFUSED;
    shownAt = Date.now();
    hideTimer = setTimeout(hideNotice, NOTICE_TIME);
  }

  function copyName(element) {
    var name = element.textContent.trim();
    copy(name, element).then(function (done) { showNotice(name, done); }, function () { showNotice(name, false); });
  }

  document.addEventListener("click", function (event) {
    hideNotice();
    if (!event.target.closest) return;
    var name = event.target.closest("[data-copy-name]");
    if (name) {
      if (!String(window.getSelection())) copyName(name);
      return;
    }
    var button = event.target.closest("button[data-copy]");
    if (!button) return;
    var source = document.getElementById(button.getAttribute("data-copy"));
    if (!source) {
      answerOf(button, false);
      return;
    }
    copy(source.textContent).then(function (done) { answerOf(button, done); }, function () { answerOf(button, false); });
  });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" && event.key !== " ") return;
    var name = event.target.closest ? event.target.closest("[data-copy-name]") : null;
    if (!name) return;
    event.preventDefault();  // Space would scroll the page
    if (!event.repeat) copyName(name);
  });

  window.addEventListener("scroll", function () {
    var now = Date.now();
    var begins = now - scrolledAt > SCROLL_PAUSE;
    scrolledAt = now;
    if (begins && now - shownAt >= SCROLL_GRACE) hideNotice();
  }, { passive: true });
})();
