function copyCode(btn) {
  const code = btn.parentElement.querySelector("code").textContent;

  function done() {
    const original = btn.textContent;
    btn.textContent = window.COPY_LABEL_COPIED || "Copied!";
    setTimeout(() => {
      btn.textContent = original;
    }, 1500);
  }

  function fallback() {
    const ta = document.createElement("textarea");
    ta.value = code;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (e) {}
    document.body.removeChild(ta);
    if (ok) done();
  }

  if (!navigator.clipboard || !navigator.clipboard.writeText) {
    fallback();
    return;
  }
  navigator.clipboard.writeText(code).then(done, fallback);
}

// ---- mobile navbar toggle (replaces bootstrap.bundle.min.js's Collapse) --

(function () {
  var toggler = document.querySelector("[data-nav-toggle]");
  if (!toggler) return;
  var target = document.getElementById(toggler.getAttribute("data-nav-toggle"));
  if (!target) return;

  toggler.addEventListener("click", function () {
    var expanded = target.classList.toggle("show");
    toggler.setAttribute("aria-expanded", expanded ? "true" : "false");
  });
})();

// ---- site search ----------------------------------------------------------

(function () {
  var toggle = document.querySelector(".site-search-toggle");
  var panel = document.getElementById("siteSearchPanel");
  var input = document.getElementById("siteSearchInput");
  var results = document.getElementById("siteSearchResults");
  if (!toggle || !panel || !input || !results || typeof Fuse === "undefined") return;

  var fuse = null;
  var indexPromise = null;

  function ensureIndex() {
    if (indexPromise) return indexPromise;
    indexPromise = fetch(window.SITE_SEARCH_INDEX_URL)
      .then(function (r) {
        if (!r.ok) throw new Error("search index " + r.status);
        return r.json();
      })
      .then(function (data) {
        fuse = new Fuse(data, {
          keys: [
            { name: "title", weight: 2 },
            { name: "text", weight: 1 },
          ],
          threshold: 0.35,
          ignoreLocation: true,
        });
      })
      .catch(function (err) {
        indexPromise = null;
        throw err;
      });
    return indexPromise;
  }

  // The index holds unescaped page text, so it only ever goes in as text nodes.
  function block(tag, cls, text) {
    var el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    return el;
  }

  function showEmpty() {
    results.textContent = "";
    results.appendChild(block("p", "site-search-empty", window.SITE_SEARCH_EMPTY_LABEL || "No results."));
  }

  function render(query) {
    if (!query) {
      results.textContent = "";
      return;
    }
    var hits = fuse.search(query, { limit: 8 });
    if (hits.length === 0) {
      showEmpty();
      return;
    }
    results.textContent = "";
    hits.forEach(function (h) {
      var link = document.createElement("a");
      link.className = "site-search-result";
      link.href = (window.SITE_ROOT || "") + h.item.href;
      link.appendChild(block("div", "site-search-result-title", h.item.title));
      link.appendChild(block("div", "site-search-result-excerpt", h.item.text.slice(0, 140) + "…"));
      results.appendChild(link);
    });
  }

  function open() {
    panel.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    ensureIndex().then(
      function () { input.focus(); },
      function () {
        input.focus();
        showEmpty();
      }
    );
  }

  function close() {
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    input.value = "";
    results.textContent = "";
  }

  toggle.addEventListener("click", open);
  panel.addEventListener("click", function (e) {
    if (e.target === panel) close();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !panel.hidden) close();
    if ((e.key === "/" || (e.key === "k" && (e.metaKey || e.ctrlKey))) && panel.hidden) {
      var tag = document.activeElement && document.activeElement.tagName;
      if (tag !== "INPUT" && tag !== "TEXTAREA") {
        e.preventDefault();
        open();
      }
    }
  });
  input.addEventListener("input", function (e) {
    if (fuse) render(e.target.value.trim());
  });
})();

// ---- "Por provincia" on datos.html: one province at a time ---------------

(function () {
  var pick = document.getElementById("provincia");
  if (!pick) return;
  var panels = document.querySelectorAll(".prov-panel");

  function show(id) {
    panels.forEach(function (panel) {
      panel.hidden = panel.id !== id;
    });
    pick.value = id;
  }

  // A link such as datos.html#provincia-loja opens that province.
  function fromAddress() {
    var id = location.hash.slice(1);
    var panel = id.indexOf("provincia-") === 0 && document.getElementById(id);
    if (!panel) return false;
    show(id);
    panel.scrollIntoView();
    return true;
  }

  pick.addEventListener("change", function () {
    show(pick.value);
    history.replaceState(null, "", "#" + pick.value);
  });
  window.addEventListener("hashchange", fromAddress);
  pick.parentElement.hidden = false;
  if (!fromAddress()) show(pick.options[0].value);
})();
