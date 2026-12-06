  // ================================================================ Drone View glue (BEARING-29; Apache-2.0)
  // Everything below that is NOT between '// >>> ... begin' and '// <<< ... end' markers is Drone View glue.
  // The marked blocks inside the two scopes are GridAtlas SatNav code, copied verbatim (no edits at all); the glue
  // only supplies the names they close over (map, controls, toggle, reading, render, notify, point, collection).
  var SAT = M.flat;
  var REDUCED = !!(P && P.reduced);
  var N8 = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
  function norm(d) { return ((d % 360) + 360) % 360; }
  function fmtD(m) { return !isFinite(m) ? 'unknown' : m < 1000 ? Math.round(m) + ' m' : (m < 100000 ? (m / 1000).toFixed(1) : Math.round(m / 1000)) + ' km'; }
  function deg3(d) { return String(Math.round(norm(d)) % 360).padStart(3, '0') + '°'; }

  // ---- tape geometry (pure; tested in node): marks for a heading-up tape of +-span degrees across widthPx
  function tapeMarks(hdg, widthPx, spanDeg, bearing) {
    spanDeg = spanDeg || 60; var ppd = widthPx / (2 * spanDeg), cx = widthPx / 2, out = { ticks: [], labels: [], bug: null };
    var start = Math.ceil((hdg - spanDeg) / 5) * 5;
    for (var d = start; d <= hdg + spanDeg; d += 5) {
      var x = cx + (d - hdg) * ppd, n = norm(d);
      out.ticks.push({ x: x, major: n % 10 === 0 });
      if (n % 30 === 0) out.labels.push({ x: x, text: n % 90 === 0 ? N8[n / 45] : String(n).padStart(3, '0'), cardinal: n % 90 === 0, north: n === 0 });
    }
    if (bearing != null && isFinite(bearing)) {
      var rel = ((bearing - hdg + 540) % 360) - 180, off = Math.abs(rel) > spanDeg;
      out.bug = { rel: rel, off: off, x: off ? (rel < 0 ? 12 : widthPx - 12) : Math.max(12, Math.min(widthPx - 12, cx + rel * ppd)), side: off ? (rel < 0 ? 'left' : 'right') : null };   // 12 px clear of the edge fade
    }
    return out;
  }

  // ---- bearing to the target with SatNav's own geometry + relative guidance (camera position is exact: 1 m)
  function camFix(c, now) { return { longitude: c.lon, latitude: c.lat, accuracyM: 1, timestampMs: now }; }
  function targetGuide(c, t, prior, now) {
    now = now || Date.now();
    var metrics = SAT.geometry(camFix(c, now), [t.lon, t.lat], now);
    var g = SAT.relativeGuidance(metrics, { reference: 'true', degrees: norm(c.hdg), accuracyDeg: 0, timestampMs: now }, now);
    var label = SAT.stableLabel(g, prior || null);
    return { bearingDeg: metrics.bearingDeg, distanceM: metrics.distanceM, relativeDeg: g.relativeDeg, label: label, reason: g.reason || metrics.reason || null };
  }

  if (typeof module === 'object' && module.exports) module.exports = { satnav: M, flat: SAT, tapeMarks: tapeMarks, targetGuide: targetGuide };
  if (!P) return;
  if (typeof document === "undefined") return;
  if (P.module) P.module('compass', { version: '1', owner: 'BEARING-29' });
  var D = document;
  function $(id) { return D.getElementById(id); }
  function mk(tag, attrs, text) { var e = D.createElement(tag); for (var k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; }

  // ---- shared UI state
  var ui = { gps: 'Location unknown', dev: null, devStatus: 'Compass off', trueHeading: null };
  var target = null, priorLabel = null, guide = null;
  var you = { fix: null, positionData: null };

  // ---- controls: GO sheet section "You are here" (falls back to the HUD details when the sheet is absent)
  var sec = mk('section', { class: 'p-sheet-grp p-cmp-grp', 'data-p-sheet-cat': 'go', 'aria-labelledby': 'p-cmp-h' });
  sec.appendChild(mk('h3', { class: 'p-sheet-h', id: 'p-cmp-h' }, 'You are here'));
  var row = mk('div', { class: 'p-cmp-row' });
  var bLoc = mk('button', { type: 'button', class: 'p-sheet-btn p-cmp-btn', id: 'p-cmp-loc', title: 'Ask for your location (only now, on this tap) and fly there' }, 'My location');
  var bStop = mk('button', { type: 'button', class: 'p-sheet-btn p-cmp-btn', id: 'p-cmp-stop' }, 'Stop');
  var bCmp = mk('button', { type: 'button', class: 'p-sheet-btn p-cmp-btn', id: 'p-cmp-dev', 'aria-pressed': 'false', title: 'Device compass (iPhone/iPad; needs a GPS fix for true north)' }, 'Compass');
  bStop.hidden = true;
  row.appendChild(bLoc); row.appendChild(bStop); row.appendChild(bCmp); sec.appendChild(row);
  var stat = mk('p', { class: 'p-cmp-status', id: 'p-cmp-status', role: 'status' }, 'Location unknown');
  sec.appendChild(stat);
  function mountControls() {
    var home = D.querySelector('.p-sheet-home');
    if (home) { if (sec.parentNode !== home) home.appendChild(sec); return; }
    var hx = $('hud-x'); if (hx && sec.parentNode !== hx) hx.appendChild(sec);
  }

  // ---- HUD: heading-up tape (canvas) over the core tape, rows in the details
  var tape = D.querySelector('#hud .tape'), cv = null, cg = null, lastKey = '';
  if (tape) { cv = mk('canvas', { id: 'p-cmp-tape', 'aria-hidden': 'true' }); tape.insertBefore(cv, tape.firstChild); tape.classList.add('p-cmp-on'); cg = cv.getContext && cv.getContext('2d'); }
  var dl = D.querySelector('#hud-x .read');
  function addRow(id, dt) { if (!dl || $(id)) return; var d = mk('div'); d.appendChild(mk('dt', {}, dt)); d.appendChild(mk('dd', { id: id }, '—')); dl.appendChild(d); }
  addRow('p-cmp-tgt', 'TARGET'); addRow('p-cmp-you', 'YOU');
  var ACC = '#ffd34d';
  try { ACC = getComputedStyle(D.documentElement).getPropertyValue('--acc').trim() || ACC; } catch (e) {}
  function drawTape(hdg) {
    if (!cg) return;
    var w = Math.round(tape.clientWidth), h = Math.round(tape.clientHeight) || 16, dpr = Math.min(3, W.devicePixelRatio || 1);
    var bear = guide && isFinite(guide.bearingDeg) ? guide.bearingDeg : null;
    var key = [w, h, dpr, Math.round(hdg * 4), bear == null ? '' : Math.round(bear * 4)].join();
    if (key === lastKey) return; lastKey = key;
    if (cv.width !== w * dpr || cv.height !== h * dpr) { cv.width = w * dpr; cv.height = h * dpr; cv.style.width = w + 'px'; cv.style.height = h + 'px'; }
    var g = cg; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    var m = tapeMarks(hdg, w, w < 260 ? 45 : 60, bear);
    g.lineCap = 'round';
    m.ticks.forEach(function (t) {   // haloed ticks: black under-stroke, light top stroke (legible on white and on black)
      var y0 = h - (t.major ? 5 : 3);
      g.strokeStyle = '#000'; g.lineWidth = 3; g.beginPath(); g.moveTo(t.x, y0); g.lineTo(t.x, h); g.stroke();
      g.strokeStyle = '#cff'; g.lineWidth = 1; g.beginPath(); g.moveTo(t.x, y0); g.lineTo(t.x, h); g.stroke();
    });
    g.font = '700 10px ui-monospace, Menlo, Consolas, monospace'; g.textAlign = 'center'; g.textBaseline = 'alphabetic'; g.lineJoin = 'round';
    m.labels.forEach(function (l) {
      g.lineWidth = 3; g.strokeStyle = '#000'; g.strokeText(l.text, l.x, h - 5.5);
      g.fillStyle = l.north ? '#ff6b5e' : l.cardinal ? '#fff' : '#bff'; g.fillText(l.text, l.x, h - 5.5);
    });
    if (m.bug) {   // bearing to target: magenta (the avionics colour for the active course; the caret is cyan); an edge chevron when it is behind the tape
      var x = m.bug.x, y = h / 2; g.lineWidth = 3; g.strokeStyle = '#000'; g.fillStyle = '#ff4fd8'; g.beginPath();
      if (!m.bug.off) { g.moveTo(x, y - 6); g.lineTo(x + 5, y); g.lineTo(x, y + 6); g.lineTo(x - 5, y); }
      else if (m.bug.side === 'left') { g.moveTo(x - 5, y); g.lineTo(x + 3, y - 6); g.lineTo(x + 3, y + 6); }
      else { g.moveTo(x + 5, y); g.lineTo(x - 3, y - 6); g.lineTo(x - 3, y + 6); }
      g.closePath(); g.stroke(); g.fill();
    }
  }

  // ---- target: the last navigate / jump / flyTo destination (not your own GPS position)
  function setTarget(lat, lon, label) { target = { lat: +lat, lon: +lon, label: label ? String(label) : '' }; priorLabel = null; lastKey = ''; }
  P.on('depart', function (info) {
    if (!info || info.source === 'gps') return;
    if (target && P.dist(target.lat, target.lon, info.lat, info.lon) < 1) return;   // navigate:start already named it
    setTarget(info.lat, info.lon, info.label || '');
  });
  W.addEventListener('gridatlas:navigate:start', function (e) {
    var r = e && e.detail && e.detail.record; if (r && isFinite(r.lat) && isFinite(r.lon)) setTarget(r.lat, r.lon, r.name || '');
  });

  function renderRows(c) {
    var t = $('p-cmp-tgt');
    if (t) {
      if (!target) t.textContent = 'none (GO or a jump sets one)';
      else if (!guide || guide.bearingDeg == null) t.textContent = (target.label || 'target') + ' · ' + (guide && guide.distanceM != null && guide.distanceM <= 1 ? 'here' : 'bearing unknown');
      else t.textContent = (target.label || 'target') + ' · ' + deg3(guide.bearingDeg) + ' true · ' + fmtD(guide.distanceM) + ' · ' + guide.label;
    }
    var y = $('p-cmp-you');
    if (y) y.textContent = ui.gps + (ui.trueHeading ? ' · device heading ' + deg3(ui.trueHeading.degrees) + ' true' : '');
    stat.textContent = ui.gps + ' · ' + ui.devStatus;
  }
  var rowT = 0;
  P.onFrame(function (dt, now) {
    var c = P.camLL(); if (!c) return;
    guide = target ? targetGuide(c, target, priorLabel) : null;
    if (guide) priorLabel = guide.label;
    drawTape(c.hdg);
    if (!(now - rowT < 250)) { rowT = now; renderRows(c); }
  });

  // ---- "you are here" layer: the fix and its accuracy circle (SatNav setFix features), yellow like SatNav's accuracy fill
  P.addLayer({ id: 'compass-you', title: 'You are here (device GPS)', order: 85, visible: true, draw: function (g, v, now) {
    var fc = you.positionData; if (!fc || !fc.features || !fc.features.length) return;
    g.save();
    fc.features.forEach(function (f) {
      if (f.properties.role === 'gps-accuracy') {
        var ring = f.geometry.coordinates[0], pts = [];
        for (var i = 0; i < ring.length; i++) { var q = v.project(ring[i][1], ring[i][0], null); if (!q) { pts = null; break; } pts.push(q); }
        if (!pts || pts.length < 3) return;
        g.beginPath(); pts.forEach(function (q, k) { if (k) g.lineTo(q.x, q.y); else g.moveTo(q.x, q.y); }); g.closePath();
        g.fillStyle = 'rgba(255,223,97,.22)'; g.fill(); g.strokeStyle = '#ffdf61'; g.lineWidth = 1.5; g.stroke();
      }
    });
    fc.features.forEach(function (f) {
      if (f.properties.role !== 'measured-gps') return;
      var at = f.geometry.coordinates, p = v.project(at[1], at[0], null); if (!p) return;
      var hd = ui.trueHeading ? ui.trueHeading.degrees : you.fix && you.fix.heading != null ? you.fix.heading : null;
      if (hd != null) {
        var tip = M.geodesy.destinationPoint(at[0], at[1], 0.03, hd), q = v.project(tip[1], tip[0], null);
        if (q) { g.strokeStyle = '#000'; g.lineWidth = 5; g.beginPath(); g.moveTo(p.x, p.y); g.lineTo(q.x, q.y); g.stroke(); g.strokeStyle = '#ffdf61'; g.lineWidth = 3; g.stroke(); }
      }
      var r = REDUCED ? 7 : 6 + 1.5 * Math.sin(now / 250);
      g.fillStyle = '#ffdf61'; g.strokeStyle = '#000'; g.lineWidth = 2; g.beginPath(); g.arc(p.x, p.y, r, 0, Math.PI * 2); g.fill(); g.stroke();
      if (P.label) P.label('You are here', p.x, p.y - 10, { pri: 90, color: '#ffdf61', r: 4, weight: 700, max: 30, group: 'compass', key: 'compass-you' });
    });
    g.restore();
  } });

  // ================================================================ GPS scope: SatNav dock code, verbatim
  var gps = (function () {
    const compass = SAT, assessFieldState = SAT.assessFieldState, maths = M.geodesy;
    const point = (role, at) => ({ type: 'Feature', properties: { role }, geometry: { type: 'Point', coordinates: at } });
    const collection = features => ({ type: 'FeatureCollection', features });
    const notify = (name, detail) => { if (name === 'fix') { you.fix = detail; you.positionData = positionData; } P.emit('gps:' + name, detail === undefined ? null : detail); };
    const roles = Object.freeze({ from: null, to: null });   // Drone View has no FROM/TO plan
    const setPin = () => {};
    const controls = { location: bLoc, stop: bStop };
    let fix = null, watch = null, generation = 0, lastFixMs = -Infinity, pendingLocation = false, followCamera = false;
    let permissionDenied = false, picking = null, notice = '', resumedAt = null, positionData = collection([]), positionDirty = false;
    // map adapter: SatNav's map.jumpTo({center}) becomes a Drone View flight, then a steer that follows each fix
    let goal = null, flying = false, steering = false;
    function followHeading() { return ui.trueHeading ? ui.trueHeading.degrees : fix && fix.heading != null ? fix.heading : null; }
    function steerFollow() {
      if (!followCamera || !goal) { steering = false; return null; }
      const c = P.camLL(), h = followHeading();
      const back = h != null ? h + 180 : P.bearing(goal[1], goal[0], c.lat, c.lon);
      const aim = maths.destinationPoint(goal[0], goal[1], 0.2, back);
      const d = P.dist(c.lat, c.lon, aim[1], aim[0]);
      if (d > 12) return { hdg: P.bearing(c.lat, c.lon, aim[1], aim[0]), speed: Math.min(250, d * 0.8), agl: 160, pitch: -0.62 };
      return { hdg: h != null ? h : P.bearing(c.lat, c.lon, goal[1], goal[0]), speed: 0, agl: 160, pitch: -0.62 };
    }
    const map = { jumpTo(o) {
      goal = o.center; const c = P.camLL();
      if (steering && P.dist(c.lat, c.lon, goal[1], goal[0]) < 3000) return;
      if (flying) return;
      flying = true;
      P.flyTo(goal[1], goal[0], { label: 'You are here', source: 'gps', dist: 200, alt: 160, beacon: false }).then(() => {
        flying = false; if (followCamera) { steering = true; P.steer(steerFollow); }
      }, () => { flying = false; if (followCamera) { followCamera = false; render(); } });   // another flight or the user took over
    } };
    P.on('steer:cancel', d => { if (!steering) return; steering = false; if (!(d && d.reason === 'ended') && followCamera) { followCamera = false; render(); } });
    P.on('depart', info => { if (info && info.source !== 'gps' && followCamera) { followCamera = false; if (steering) { steering = false; P.steer(null); } render(); } });
    function render() {
      you.positionData = positionData; you.fix = fix;
      const q = compass.fixQuality(fix);
      bLoc.textContent = watch !== null ? (followCamera ? 'Following GPS' : 'Resume follow') : roles.from ? 'Start GPS' : 'My location';   // SatNav dock button wording
      bLoc.setAttribute('aria-pressed', followCamera && watch !== null ? 'true' : 'false');
      bStop.hidden = watch === null;
      if (fix && (q === 'usable' || q === 'poor')) ui.gps = 'GPS ' + fix.latitude.toFixed(5) + ', ' + fix.longitude.toFixed(5) + ' ±' + Math.round(fix.accuracyM) + ' m' + (notice ? ' · ' + notice : '');
      else ui.gps = 'Location unknown' + (notice ? ' · ' + notice : '');
    }
//@@VENDOR dock 259 274
//@@VENDOR dock 419 491
    render();
    return {
      getFix: () => ['usable', 'poor'].includes(compass.fixQuality(fix)) ? fix : null,
      isTracking: () => watch !== null, isFollowing: () => followCamera,
      stop: () => { if (watch !== null) stopTracking('Location stopped'); }, render
    };
  })();

  // ================================================================ device compass scope: SatNav ORIENT-17A code, verbatim
  var dev = (function () {
    const { eligibleObservation, createReference, createHeadingFilter, createEventClock } = SAT;
    const toggle = bCmp, reading = { set textContent(s) { ui.devStatus = s; } };
    function render() {   // SatNav's own trueHeading rule (orient17a-compass render), without its walk card
      const fix = gps.getFix(), now = Date.now(), age = raw ? eventClock.now() - raw.timestampMs : Infinity, fresh = age >= 0 && age <= 3000;
      let trueHeading = null;
      if (state === 'active' && raw && raw.frame === screenAngle() && fresh && !document.hidden) trueHeading = reference.resolve({ ...raw, timestampMs: now - age }, fix, now);
      ui.trueHeading = trueHeading;
      if (state === 'active') reading.textContent = raw && fresh ? 'Compass reading · ' + (trueHeading ? 'true reference' : fix ? 'reference unverified' : 'needs a GPS fix for true north') : 'Waiting for fresh compass';
    }
//@@VENDOR compass 22 25
//@@VENDOR compass 50 80
//@@VENDOR compass 82 82
    P.on('gps:fix', render); P.on('gps:stop', () => stop());
    let t = 0; P.onFrame((dt, now) => { if (state === 'active' && !(now - t < 250)) { t = now; render(); } });
    return { state: () => state, stop };
  })();

  mountControls();
  P.on('panel', function () { mountControls(); });
  P.compass = {
    version: '1', satnav: SAT, tapeMarks: tapeMarks,
    target: function () { return target ? { lat: target.lat, lon: target.lon, label: target.label } : null; },
    setTarget: setTarget, clearTarget: function () { target = null; guide = null; lastKey = ''; },
    guide: function () { return guide ? Object.assign({}, guide) : null; },
    locate: function () { bLoc.click(); }, stopLocation: gps.stop, fix: gps.getFix, following: gps.isFollowing,
    deviceHeading: function () { return ui.trueHeading; }, deviceState: dev.state, status: function () { return ui.gps + ' · ' + ui.devStatus; }
  };
