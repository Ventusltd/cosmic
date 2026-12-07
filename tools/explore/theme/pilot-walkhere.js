/* Drone View: WALK HERE (lane GE1; owner addendum 59, order VR-1; coordinator, 7 December 2026, 01:00Z and 01:25Z).
   One row in the command sheet, "Walk here". It opens Grid Explorer's first-person walk on the ground under the camera,
   facing the camera's heading, in the same tab. Grid Explorer's "Back to Drone View" returns to this pose: the link
   carries this page's address with #at=lat,lon,height,heading (the pose format pilot.js writes, B04), so you come back
   where you left. The phone's own Back works too.

   Grid Explorer is a separate MapLibre GL application on real terrain tiles (globalgrid2050.com, folder
   energy-transition-simulator/<build>/overlay.html). Walk mode lives there: Drone View's canvas has no depth or terrain
   mesh, so the walk is not ported here (coordinator, 01:00Z: that waits for a renderer decision). This module only builds
   the link: it never moves the camera, fetches nothing, draws nothing, animates nothing, and adds no control at rest
   (V2-RULES 2 and 3: a sheet row; the sheet files an unknown panel under MORE).

   The address:
     https://globalgrid2050.com/energy-transition-simulator/<BUILD>/overlay.html?lon=..&lat=..&bearing=..&walk=1&back=..
   Builds from 202612070054 read walk, bearing and back (first person at once, facing the heading, a checked back link to
   estate hosts only). 202612062324, the one served on the homepage tonight, reads lon and lat only: it opens at the place
   in map view, and the row says so in one line, with walk mode's known faults there. Switch BUILD (one line) when the
   walk-fix build is merged and served; the HUNKS file of this package does that.
   Loaded when needed (pilot-need.js "after 3000"), so it adds nothing to the first load.
   API: PILOT.walkHere = { url(), back(), build, note }. Plain script, no libraries. Owner: GE1. Licence: as the theme (Apache-2.0). */
(function () {
  'use strict';
  var W = window, D = document, P = W.PILOT;
  if (!P) return;
  var BUILD = '202612070054';
  var FIXED = '202612070054';   // the first build that reads walk, bearing and back
  var BASE = 'https://globalgrid2050.com/energy-transition-simulator/';
  var NOTE = BUILD === FIXED || BUILD > FIXED ? '' :
    'This Grid Explorer build (' + BUILD + ') opens at this place in map view: choose View, then First person, to walk, and use your browser\'s Back to return. ' +
    'Known faults there: a cancelled touch can leave the stick pushed, Walk and Drone do not leave first person, and the ground can read 0 m before the terrain loads. A fixed build is in review.';
  if (P.module) P.module('walkhere', { version: '1', owner: 'GE1' });

  function fin(v) { return typeof v === 'number' && isFinite(v); }
  // this page's address with the camera's pose in #at (lat,lon,height above ground,heading), other hash keys kept;
  // a flight target (#place) and the network view (#view) are dropped, so the way back is to this pose
  function back() {
    var c = P.camLL && P.camLL(); if (!c || !fin(c.lat) || !fin(c.lon)) return '';
    var agl = fin(c.agl) ? Math.round(Math.min(1000000, Math.max(40, c.agl))) : 233, hdg = fin(c.hdg) ? Math.round(c.hdg) % 360 : 0;
    var at = c.lat.toFixed(5) + ',' + c.lon.toFixed(5) + ',' + agl + ',' + hdg;
    var ps = String(location.hash || '').replace(/^#/, '').split('&').filter(function (kv) { var k = kv.split('=')[0]; return kv && k !== 'at' && k !== 'place' && k !== 'view'; });
    ps.push('at=' + at);
    return location.origin + location.pathname + location.search + '#' + ps.join('&');
  }
  function url() {
    var c = P.camLL && P.camLL(); if (!c || !fin(c.lat) || !fin(c.lon)) return '';
    var hdg = fin(c.hdg) ? Math.round(c.hdg) % 360 : 0, b = back();
    return BASE + BUILD + '/overlay.html?lon=' + c.lon.toFixed(5) + '&lat=' + c.lat.toFixed(5) + '&bearing=' + hdg + '&walk=1' +
      (b ? '&back=' + encodeURIComponent(b) : '');
  }

  var link = null;
  function refresh() { if (!link) return; var u = url(); if (u) { link.setAttribute('href', u); link.removeAttribute('aria-disabled'); } else { link.removeAttribute('href'); link.setAttribute('aria-disabled', 'true'); } }
  function build() {
    if (!P.panel || !D.createElement) return;
    var box = D.createElement('div'); box.className = 'p-walkhere';
    var lead = D.createElement('p'); lead.className = 'p-walkhere-lead';
    lead.textContent = 'Walk on the ground here, at eye height (1.7 m), in Grid Explorer: the same place, facing the way you face now.';
    link = D.createElement('a'); link.className = 'pbtn p-walkhere-go'; link.textContent = 'Walk here in Grid Explorer ›';
    link.setAttribute('data-p-walkhere', 'go'); link.setAttribute('rel', 'noopener');
    link.style.cssText = 'display:flex;align-items:center;min-height:44px;box-sizing:border-box;text-decoration:none';
    ['pointerdown', 'focus', 'mouseenter'].forEach(function (n) { link.addEventListener(n, refresh); });
    var dim = D.createElement('p'); dim.className = 'p-walkhere-dim';
    dim.textContent = 'Opens globalgrid2050.com in this tab. The ground there comes from open terrain tiles: an estimate, not a survey. Its "Back to Drone View" brings you back to this view.';
    box.appendChild(lead); box.appendChild(link); box.appendChild(dim);
    if (NOTE) { var n = D.createElement('p'); n.className = 'p-walkhere-note'; n.setAttribute('data-p-walkhere', 'note'); n.textContent = NOTE; box.appendChild(n); }
    P.panel('walkhere', box, { title: 'Walk here', tab: false });
    refresh();
  }
  if (P.on) P.on('panel', function (d) { if (d && d.name === 'walkhere' && d.open) refresh(); });
  if (P.ready) P.ready(build); else build();

  P.walkHere = { url: url, back: back, build: BUILD, note: NOTE };
})();
