/* Drone View headless harness, part 4 of 4: the glue that knows Drone View (A2, ACCELERATE-10).

   Evaluated inside the page context after standin.js, canvas2d.js and window.js, before pilot.js. It adds nothing a
   Drone View script can see except through __headless:
     - at the start of every frame each layer's draw() is wrapped (once) so the recorder can name the layer that made a
       drawing call: the same thing the browser suites do with their in-page counters. Calls the core makes itself are
       'core.ground' (sky and ground, before the first layer) or 'core.top' (labels and speed streaks, after the last);
     - shot() returns the frame's record with the camera, the view and the core's own label report;
     - call() runs a function for the host and hands back JSON, or parks a promise for the host to wait on.
   Apache-2.0. */
(function (G) {
  'use strict';
  var HL = G.__headless, clock = HL.clock;
  HL.view = null; HL.clearEachFrame = true; HL.coreName = 'core.ground'; HL.waiting = { done: true, json: 'null' };
  HL.wrapLayers = function () {
    var P = G.PILOT; if (!P || typeof P.layers !== 'function') return 0;
    var ls = P.layers(), n = 0;
    for (var i = 0; i < ls.length; i++) {
      var l = ls[i]; if (!l || typeof l.draw !== 'function' || l.draw.__hlOf === l) continue;
      (function (l, d) {
        var w = function () {
          var prev = HL.layer; HL.layer = String(l.id); if (arguments[1] && arguments[1].project) HL.view = arguments[1];
          try { return d.apply(this, arguments); } finally { HL.layer = prev; if (!prev) HL.coreName = 'core.top'; }
        };
        w.__hlOf = l; w.__hlOrig = d; l.draw = w; n++;
      })(l, l.draw);
    }
    return n;
  };
  HL.onFrame = function () { if (HL.clearEachFrame) HL.calls.length = 0; HL.coreName = 'core.ground'; HL.wrapLayers(); };
  HL.shot = function () {
    var P = G.PILOT, v = HL.view, cv = HL.mainCanvas, out = { t: clock.t, frame: clock.frame, calls: HL.calls };
    if (cv) out.canvas = { w: cv._cssW(), h: cv._cssH(), scale: cv._cssScale(), width: cv.width, height: cv.height };
    if (P) {
      try { out.cam = P.camLL(); } catch (e) { out.cam = null; }
      try { out.debug = P.debug(); } catch (e) { out.debug = null; }
      try { out.labels = P.labels ? P.labels() : null; } catch (e) { out.labels = null; }
      try { out.layers = P.layers().map(function (l) { return { id: l.id, order: l.order, visible: l.visible !== false, wide: !!l.wide }; }); } catch (e) { out.layers = null; }
      try { out.mode = P.mode(); } catch (e) { out.mode = null; }
    }
    if (v) out.view = { w: v.w, h: v.h, f: v.f, lod: v.lod, mode: v.mode, alt: v.alt, radius: v.radius, bbox: v.bbox, wide: v.wide, reduced: v.reduced };
    return JSON.stringify(out);
  };
  HL.call = function (fn, argsJSON, allowPromise) {
    var args = JSON.parse(argsJSON), v = fn.apply(G, args);
    if (typeof v === 'function') v = v.apply(G, args);   // source text that names a function: it is called with the arguments
    if (v && typeof v.then === 'function') {
      if (allowPromise) {
        var w = HL.waiting = { done: false };
        v.then(function (x) { w.done = true; try { w.json = JSON.stringify(x === undefined ? null : x); } catch (e) { w.json = 'null'; } if (w.json === undefined) w.json = 'null'; },
               function (e) { w.done = true; w.error = String(e && e.message || e); w.stack = String(e && e.stack || ''); });
      }
      return '__promise__';
    }
    var s = JSON.stringify(v); return s === undefined ? 'null' : s;
  };
})(globalThis);
