/* Furnace gallery (run.py, CRUCIBLE-31). Reads window.FURNACE (data.js); no network, no CDN. */
(function () {
  "use strict";
  var D = window.FURNACE;
  var grid = document.getElementById("fz-grid");
  var dlg = document.getElementById("fz-card");
  var body = document.getElementById("fz-card-body");
  var title = document.getElementById("fz-card-title");
  var COL = { cyan: "#00ffff", blue: "#66ccff", grey: "#a6adbb", white: "#ffffff", line: "#2f343d" };
  var SVGNS = "http://www.w3.org/2000/svg";
  if (!D || !D.elements || !grid) {
    if (grid) grid.textContent = "Receipts not loaded (data.js missing). Run furnace/run.py.";
    return;
  }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function stCls(s) { return s === "agree" ? "agree" : s === "annihilate" ? "annihilate" : "nyb"; }
  function mark(s) { return s === "agree" ? "=" : s === "annihilate" ? "≠" : ""; }
  function fmt(v) {
    if (v === undefined) return "—";
    if (typeof v === "number") return String(Math.round(v * 1e9) / 1e9);
    return JSON.stringify(v, null, 1);
  }
  function num(v, d) { return typeof v === "number" && isFinite(v) ? v : d; }

  function picture(prims, cls, label) {
    var s = document.createElementNS(SVGNS, "svg");
    s.setAttribute("viewBox", "0 0 100 100");
    s.setAttribute("class", cls);
    s.setAttribute("role", "img");
    s.setAttribute("aria-label", label);
    (prims || []).forEach(function (p) {
      var c = COL[p.c] || COL.grey, n;
      if (p.t === "circle") {
        n = document.createElementNS(SVGNS, "circle");
        n.setAttribute("cx", num(p.x, 0)); n.setAttribute("cy", num(p.y, 0)); n.setAttribute("r", num(p.r, 1));
        if (p.fill === false) { n.setAttribute("fill", "none"); n.setAttribute("stroke", c); n.setAttribute("stroke-width", num(p.w, 0.5)); }
        else n.setAttribute("fill", c);
      } else if (p.t === "rect") {
        n = document.createElementNS(SVGNS, "rect");
        n.setAttribute("x", num(p.x, 0)); n.setAttribute("y", num(p.y, 0));
        n.setAttribute("width", Math.max(0, num(p.w, 1))); n.setAttribute("height", Math.max(0, num(p.h, 1)));
        if (p.fill === false) { n.setAttribute("fill", "none"); n.setAttribute("stroke", c); n.setAttribute("stroke-width", 0.5); }
        else n.setAttribute("fill", c);
      } else if (p.t === "line") {
        n = document.createElementNS(SVGNS, "line");
        n.setAttribute("x1", num(p.x1, 0)); n.setAttribute("y1", num(p.y1, 0));
        n.setAttribute("x2", num(p.x2, 0)); n.setAttribute("y2", num(p.y2, 0));
        n.setAttribute("stroke", c); n.setAttribute("stroke-width", num(p.w, 0.5));
      } else if (p.t === "poly") {
        n = document.createElementNS(SVGNS, "polyline");
        n.setAttribute("points", (p.pts || []).map(function (q) { return num(q[0], 0) + "," + num(q[1], 0); }).join(" "));
        if (p.fill) n.setAttribute("fill", c); else { n.setAttribute("fill", "none"); n.setAttribute("stroke", c); n.setAttribute("stroke-width", num(p.w, 0.6)); }
      } else if (p.t === "text") {
        n = document.createElementNS(SVGNS, "text");
        n.setAttribute("x", num(p.x, 0)); n.setAttribute("y", num(p.y, 0));
        n.setAttribute("fill", c); n.setAttribute("font-size", Math.max(2, num(p.h, 5)));
        n.textContent = p.s || "";
      }
      if (n) s.appendChild(n);
    });
    return s;
  }

  function kv(dl, k, v, pre) {
    dl.appendChild(el("dt", "", k));
    var dd = el("dd");
    if (pre) dd.appendChild(el("pre", "fz-val", v)); else if (v instanceof Node) dd.appendChild(v); else dd.textContent = v;
    dl.appendChild(dd);
  }

  function open(r) {
    title.textContent = r.Z + " " + r.symbol + " · " + (r.name || "");
    body.textContent = "";
    var props = el("div", "fz-props");
    [["group", r.group === null ? "f row" : r.group], ["period", r.period], ["block", r.block],
     ["weight", r.weight], ["electronegativity", r.en === null ? "none" : r.en], ["valence", r.valence],
     ["category", r.category]].forEach(function (p) { props.appendChild(el("span", "", p[0] + " " + p[1])); });
    body.appendChild(props);
    var st = el("p");
    st.appendChild(el("span", "fz-badge " + stCls(r.status), r.status === "not yet built" ? "not yet built" : r.status));
    body.appendChild(st);
    var dl = el("dl", "fz-kv");
    if (r.status === "not yet built") {
      kv(dl, "files", r.detail || "neither file");
      kv(dl, "expects", "electron/e" + r.Z + ".py and positron/p" + r.Z + ".py");
      body.appendChild(dl);
    } else {
      var e = r.electron || {}, p = r.positron || {};
      kv(dl, "measured", r.measures || "(no MEASURES given)");
      kv(dl, "electron", e.error ? "error: " + e.error : fmt(e.value), true);
      kv(dl, "positron", p.error ? "error: " + p.error : fmt(p.value), true);
      kv(dl, "tolerance", "rtol " + r.tolerance.rtol + ", atol " + r.tolerance.atol);
      kv(dl, "max |e−p|", r.max_abs_diff === null || r.max_abs_diff === undefined ? "—" : String(r.max_abs_diff));
      if (r.reason) kv(dl, "reason", r.reason);
      kv(dl, "timing", "electron " + e.ms + " ms, positron " + p.ms + " ms");
      kv(dl, "digests", "inputs " + String(r.inputs_digest).slice(0, 16) + " · outputs " + String(r.outputs_digest).slice(0, 16));
      body.appendChild(dl);
      var pics = el("div", "fz-pics");
      var f1 = el("figure"); f1.appendChild(picture(e.picture, "fz-pic-e", "electron picture for " + r.symbol));
      f1.appendChild(el("figcaption", "", "electron picture")); pics.appendChild(f1);
      if (p.picture && p.picture.length) {
        var f2 = el("figure"); f2.appendChild(picture(p.picture, "fz-pic-p", "positron picture for " + r.symbol));
        f2.appendChild(el("figcaption", "", "positron")); pics.appendChild(f2);
      }
      body.appendChild(pics);
      body.appendChild(el("h2", "", "Evidence keys"));
      var ul = el("ul", "fz-ev");
      (r.evidence && r.evidence.length ? r.evidence : ["(none given)"]).forEach(function (k) { ul.appendChild(el("li", "", k)); });
      [e.file, p.file].forEach(function (f) { if (f) ul.appendChild(el("li", "", f.split("/periodic/")[1] || f)); });
      body.appendChild(ul);
    }
    if (typeof dlg.showModal === "function") { if (!dlg.open) dlg.showModal(); } else dlg.setAttribute("open", "");
    if (history.replaceState) history.replaceState(null, "", "#Z" + r.Z);
  }

  function close() {
    if (dlg.open) { if (typeof dlg.close === "function") dlg.close(); else dlg.removeAttribute("open"); }
    if (history.replaceState) history.replaceState(null, "", location.pathname + location.search);
  }
  document.getElementById("fz-close").addEventListener("click", close);
  dlg.addEventListener("click", function (ev) { if (ev.target === dlg) close(); });

  var byZ = {};
  var frag = document.createDocumentFragment();
  var gap = el("div", "fz-gap"); gap.style.gridRow = "8"; gap.setAttribute("aria-hidden", "true"); frag.appendChild(gap);
  [["57–70", 9], ["89–102", 10]].forEach(function (l) {
    var d = el("div", "fz-flab", l[0]); d.style.gridRow = String(l[1]); d.style.gridColumn = "1 / 3"; d.setAttribute("aria-hidden", "true"); frag.appendChild(d);
  });
  D.elements.forEach(function (r) {
    byZ[r.Z] = r;
    var b = el("button", "fz-t " + stCls(r.status));
    b.type = "button";
    b.style.gridRow = String(r.row);
    b.style.gridColumn = String(r.col);
    b.setAttribute("aria-label", r.Z + " " + (r.name || r.symbol) + ": " + r.status);
    b.dataset.z = r.Z;
    b.appendChild(el("span", "z", r.Z));
    b.appendChild(el("span", "m", mark(r.status)));
    b.appendChild(el("b", "", r.symbol));
    b.appendChild(el("span", "nm", r.name || ""));
    b.addEventListener("click", function () { open(r); });
    frag.appendChild(b);
  });
  grid.appendChild(frag);
  var m = /^#Z(\d+)$/.exec(location.hash);
  if (m && byZ[m[1]]) open(byZ[m[1]]);
})();
