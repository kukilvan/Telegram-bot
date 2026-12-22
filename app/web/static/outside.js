// The script of the outside links (ADR 0024). In the app from the icon the page of an outside link opens in the phone's
// in-app tab, whose cross only hides it: a video on it plays on. So the script opens such a link itself, keeps the
// window and closes it when the owner is back. In an ordinary browser tab it does nothing, and without it the links work
// as they are: `href`, `target="_blank"`, `rel="noopener"`.
// Every outside link of the templates carries `data-outside`. No eval, no request, nothing stored or shown.
"use strict";
(function () {
  var pages = [];

  // asked at each press: the same page can live in a tab and in the app from the icon
  function fromIcon() {
    return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  }

  function close(page) {
    try {
      page.close();
    } catch (error) {
      // nothing to do: the page is gone, or there never was one
    }
  }

  function closeAll() {
    pages.forEach(close);
    pages = [];
  }

  // True when the script has taken the press over; else the link opens by itself
  function open(link) {
    var page = null;
    try {
      // For the owner's check of ticket 9.2e.05 only: the stores try the other way (spec 2.3)
      if (link.closest(".store-links")) {
        page = window.open(link.href, "_blank");
        if (!page) return false;
        page.opener = null;
      } else {
        page = window.open("", "_blank");
        if (!page) return false;
        page.opener = null;
        page.location.replace(link.href);
      }
    } catch (error) {
      if (page) close(page);
      return false;
    }
    pages.push(page);
    return true;
  }

  document.addEventListener("click", function (event) {
    if (event.defaultPrevented || event.button !== 0) return;
    if (event.ctrlKey || event.shiftKey || event.altKey || event.metaKey) return;
    var link = event.target.closest ? event.target.closest("a[data-outside]") : null;
    if (!link || !fromIcon()) return;
    if (open(link)) event.preventDefault();
  });

  // The signs that the owner is back. The last one: the in-app tab may lie over the app without hiding it, and a finger
  // cannot reach the app under it.
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") closeAll();
  });
  window.addEventListener("pageshow", closeAll);
  document.addEventListener("pointerdown", function () {
    if (window.navigator.standalone === true) closeAll();
  });
})();
