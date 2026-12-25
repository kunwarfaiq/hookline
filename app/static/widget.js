/* Hookline widget: draws one form on a customer's page and sends it to the API.
   It runs on websites we do not control, so it must never throw into the page, never trust
   text as HTML, and never let the page's CSS or its own leak into the other. */
(function () {
  "use strict";
  if (window.Hookline) return; // two widgets on one page load this file twice

  var CSS =
    ":host{all:initial}" +
    "*{box-sizing:border-box;font-family:system-ui,-apple-system,'Segoe UI',sans-serif}" +
    ".card{background:#fff;color:#1c2330;border:1px solid #d9dee7;border-radius:12px;padding:20px;width:100%;max-width:380px;font-size:15px;line-height:1.45}" +
    "h2{font-size:18px;line-height:1.3;margin:0 0 4px}" +
    "p{margin:0 0 14px;color:#525c6e;white-space:pre-line}" +
    "label{display:block;font-weight:600;font-size:14px;margin:0 0 12px}" +
    "input,textarea{display:block;width:100%;margin-top:4px;padding:9px 11px;font-size:15px;color:#1c2330;background:#fff;border:1px solid #8a94a6;border-radius:8px}" +
    "textarea{min-height:96px;resize:vertical}" +
    "input:focus-visible,textarea:focus-visible,button:focus-visible{outline:3px solid var(--color);outline-offset:2px}" +
    "[aria-invalid=true]{border-color:#b3261e}" +
    ".problem{display:block;color:#b3261e;font-weight:400;font-size:13px;margin-top:4px}" +
    ".problem:empty,.status:empty{display:none}" +
    ".status{color:#b3261e;margin:12px 0 0}" +
    "button{font-size:15px;font-weight:600;border:0;border-radius:8px;cursor:pointer;padding:11px 18px;background:var(--color);color:var(--on-color)}" +
    "button[disabled]{opacity:.6;cursor:default}" +
    ".send{width:100%}" +
    ".trap{position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden}" +
    ".popover{position:fixed;bottom:20px;z-index:2147483000;display:flex;flex-direction:column;gap:12px;width:min(360px,calc(100vw - 40px))}" +
    ".popover .card{box-shadow:0 12px 40px rgba(16,24,40,.22);max-height:calc(100vh - 110px);overflow:auto}" +
    ".popover[data-side=bottom-right]{right:20px;align-items:flex-end}" +
    ".popover[data-side=bottom-left]{left:20px;align-items:flex-start}" +
    "[hidden]{display:none!important}";

  function make(tag, properties, children) {
    var node = document.createElement(tag);
    Object.keys(properties || {}).forEach(function (name) {
      if (name in node) node[name] = properties[name]; // textContent, never innerHTML
      else node.setAttribute(name, properties[name]);
    });
    (children || []).forEach(function (child) {
      node.appendChild(child);
    });
    return node;
  }

  function newKey() {
    // Not crypto.randomUUID(): browsers hide that on plain http:// sites.
    return Array.from(crypto.getRandomValues(new Uint8Array(16)), function (byte) {
      return byte.toString(16).padStart(2, "0");
    }).join("");
  }

  function readableOn(hex) {
    var n = parseInt(hex.slice(1), 16);
    var brightness = (299 * (n >> 16) + 587 * ((n >> 8) & 255) + 114 * (n & 255)) / 1000;
    return brightness > 150 ? "#111" : "#fff";
  }

  function buildCard(config, api) {
    var inputs = {};
    var problems = {};
    var status = make("p", { className: "status", role: "alert" });
    var button = make("button", { className: "send", type: "submit", textContent: config.button_text });

    var rows = config.fields.map(function (field) {
      var input = make(field.type === "textarea" ? "textarea" : "input", {
        name: field.name,
        required: field.required,
        maxLength: field.max_length,
      });
      if (field.type !== "textarea") input.type = field.type;
      inputs[field.name] = input;
      problems[field.name] = make("span", { className: "problem" });
      var label = make("label", { textContent: field.label + (field.required ? "" : " (optional)") });
      label.append(input, problems[field.name]);
      return label;
    });

    // The honeypot. People cannot see or tab to it, bots fill it in.
    var trap = make("input", { name: config.honeypot, type: "text", tabIndex: -1, autocomplete: "off" });
    inputs[config.honeypot] = trap;
    var hidden = make("div", { className: "trap", "aria-hidden": "true" }, [trap]);

    var form = make("form", {}, rows.concat(hidden, button, status));
    var card = make("div", { className: "card" }, [make("h2", { textContent: config.title })]);
    if (config.description) card.appendChild(make("p", { textContent: config.description }));
    card.appendChild(form);

    // A retry of the same answers keeps its key, so the server stores it once. Edited answers get a new one.
    var key = newKey();
    form.addEventListener("input", function () {
      key = newKey();
    });

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      if (button.disabled) return;
      button.disabled = true;
      show("", {});
      send(api, config.id, answers(), key)
        .then(function () {
          card.replaceChildren(make("p", { textContent: config.display.success_message, role: "status", tabIndex: -1 }));
          card.firstChild.style.margin = "0";
          card.firstChild.focus();
        })
        .catch(function (error) {
          show(error.message, error.fields || {});
          button.disabled = false;
        });
    });

    function answers() {
      var filled = {};
      Object.keys(inputs).forEach(function (name) {
        if (inputs[name].value) filled[name] = inputs[name].value;
      });
      return filled;
    }

    function show(message, fieldMessages) {
      status.textContent = message;
      Object.keys(problems).forEach(function (name) {
        problems[name].textContent = fieldMessages[name] || "";
        inputs[name].setAttribute("aria-invalid", String(Boolean(fieldMessages[name])));
      });
    }

    return card;
  }

  function send(api, widgetId, fields, key) {
    var stop = new AbortController();
    var timer = setTimeout(function () {
      stop.abort();
    }, 15000);
    return fetch(api + "/submissions", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Idempotency-Key": key },
      body: JSON.stringify({ widget_id: widgetId, fields: fields }),
      signal: stop.signal,
    })
      .catch(function () {
        throw new Error("We could not send this. Check your connection and try again.");
      })
      .then(function (response) {
        if (response.ok) return;
        if (response.status === 429) {
          throw new Error("Too many attempts. Try again in " + (response.headers.get("Retry-After") || "a few") + " seconds.");
        }
        return response.json().then(
          function (body) {
            throw Object.assign(new Error(body.error.message), { fields: body.error.fields });
          },
          function () {
            throw new Error("Something went wrong. Please try again.");
          }
        );
      })
      .finally(function () {
        clearTimeout(timer);
      });
  }

  function popover(card, config) {
    card.id = "card";
    card.hidden = true;
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-label", config.title);
    var launcher = make("button", { type: "button", textContent: config.display.launcher_text });
    var wrapper = make("div", { className: "popover", "data-side": config.display.position }, [card, launcher]);

    function toggle(open) {
      card.hidden = !open;
      launcher.textContent = open ? "Close" : config.display.launcher_text;
      launcher.setAttribute("aria-expanded", String(open));
      var first = open && card.querySelector("input,textarea");
      if (first) first.focus();
    }
    toggle(false);
    launcher.addEventListener("click", function () {
      toggle(card.hidden);
    });
    wrapper.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !card.hidden) {
        toggle(false);
        launcher.focus();
      }
    });
    return wrapper;
  }

  function draw(host, config, api) {
    var root = host.attachShadow({ mode: "open" });
    // A constructed stylesheet still works on sites whose security policy forbids inline styles.
    var sheet = new CSSStyleSheet();
    sheet.replaceSync(CSS);
    root.adoptedStyleSheets = [sheet];
    host.style.setProperty("--color", config.display.color);
    host.style.setProperty("--on-color", readableOn(config.display.color));
    var card = buildCard(config, api);
    root.appendChild(config.type === "popover" ? popover(card, config) : card);
  }

  window.Hookline = {
    mount: function (host, id, api, configRequest) {
      configRequest
        .then(function (response) {
          if (!response.ok) throw new Error("the server answered " + response.status);
          return response.json();
        })
        .then(function (config) {
          draw(host, config, api);
        })
        .catch(function (error) {
          console.warn("[Hookline] widget " + id + " is not shown: " + error.message);
        });
    },
  };
})();
