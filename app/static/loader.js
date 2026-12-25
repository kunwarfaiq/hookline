/* Hookline loader: what the one-line snippet runs. Kept tiny because browsers re-check it often. */
(function () {
  "use strict";
  var script = document.currentScript;
  var url = new URL(script.src);
  var id = url.searchParams.get("id") || "";
  var host = document.createElement("div");

  function place() {
    // In the page body the widget appears where the tag is. From <head> it goes to the end of the page.
    if (document.body.contains(script)) script.after(host);
    else document.body.appendChild(host);
  }
  if (document.body) place();
  else document.addEventListener("DOMContentLoaded", place);

  // Fetch the settings and the real code at the same time.
  var config = fetch(url.origin + "/widgets/" + encodeURIComponent(id) + "/config");
  config.catch(function () {}); // reported by mount() below
  var bundle = document.createElement("script");
  bundle.src = url.origin + "__BUNDLE_PATH__";
  bundle.onload = function () {
    window.Hookline.mount(host, id, url.origin, config);
  };
  document.head.appendChild(bundle);
})();
