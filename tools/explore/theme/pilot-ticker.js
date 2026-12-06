/* Pilot module: Pipeline News ticker (MARQUEE-53, optional). Contract: /tmp/vk/pilot200/CONTRACT.md v1.
   A thin headline strip, streamed at run time from the same published feeds Pipeline News reads.
   Nothing is copied into cosmic (photon rule).
   Edge strip (owner rule, UI2 FULLSCREEN, EDGEWISE-12): one thin screen-wide strip on the bottom edge, straight above the
   attribution line (#credit), in the --p-edge band that pilot-sheet.css reserves under the category row. Headlines
   only, each a link to its article: no status chip, no pause or close button, no NEAR/category tags, no dates or ages. Feed status, dates, "shown first because" reasons, the details card and the
   show/hide switch live in the Pipeline News panel. The strip holds still on hover, while a finger is on it, while a
   card is open and while a headline has keyboard focus, and it never moves under reduced motion. It is not shown while
   the feed is offline or failed (the panel says headlines are unknown, not zero). body.p-news-on (not a *ticker*
   class: QA's [class*=ticker] selector must find only the strip) sets --p-edge to the strip's height, which lifts the category row and everything docked
   above it; with the strip off the band closes to 0.

   Sources (pinned to Pipeline News V9.78, edition 202611280922, Ventusltd/globalgrid2050):
   - Live headlines: globalgrid2050 branch pipeline-news-data, dist/pipeline_headlines.json. Written by the workflow
     .github/workflows/pipeline-headlines.yml at 04:41, 10:41 and 16:41 UTC. Schema globalgrid2050.news.pipeline-headlines.v1.
     Fetched by uk_renewables_pipeline/202611280922/scripts/plugins/live-news.js (LIVE).
   - Saved snapshot, used only when the live file fails: that edition's news/pipeline_headlines.snapshot.json at
     globalgrid2050@27fe29a7b4e07352ec7fff2a648ffa1a7ae9600b (71 items, collected 2026-11-16T18:08:01Z).
   - Market item: the Elexon system sell price, daily historical, from data-gb-electricity
     derived/price-daily-browser @ cf48c8d6fdd9ab686c4af7261149d81a0129f7fc. This is the source the edition's
     automation/price_daily_ui/78d5360.../model.mjs pins. It is not a live quote.
   Licence: Apache-2.0 for this file. The ported rules are originally CERN-OHL-S-2.0 (Ventusltd/globalgrid2050@27fe29a7b4e07352ec7fff2a648ffa1a7ae9600b
   uk_renewables_pipeline/202611280922/scripts/...). Ventus Ltd additionally licenses this material under Apache-2.0 to the
   extent it holds the rights, effective 2026-12-05. Third-party material is excluded. See theme/LICENSE-MANIFEST.md.
   Rules ported from that edition:
   - Strict publication dates: scripts/layers/model.mjs publicationStamp().
   - Publisher date first, then "First collected" (first_seen), and per-item filtering: latestHeadlines().
   - Public HTTPS links only: scripts/layers/url-policy.mjs publicHttpsUrl().
   - Feed freshness labels and the 36 h overdue rule: scripts/plugins/live-news.js label() and STALE_MS.
   One deliberate difference, from satnav issue #7: a headline whose dates are malformed is not dropped, and it
   never interrupts rendering. It is kept at the end of the list and labelled "Date unavailable".
   Local relevance: a headline moves to the front only when its own feed entry names the place. That means the
   collector's possible_match REPD ref, or the distinctive part of a nearby REPD site name in the title, or the
   feed's own technology label matching nearby REPD sites. Nearby sites come from 'repd:query' (W06). The query
   never forces the register to load. Nothing is inferred from location alone. */
(function () {
  'use strict';
  var W = window, P = W.PILOT;
  if (!P) return;
  var D = W.document;
  P.module('ticker', { version: '1', owner: 'MARQUEE-53' });

  // ---- sources
  var PN_EDITION = '202611280922', PN_VERSION = 'V9.78';
  var PN_URL = 'https://globalgrid2050.com/uk_renewables_pipeline/' + PN_EDITION + '/';
  var PN_NEWS = PN_URL + '#headlinesHeading';
  var LIVE = 'https://raw.githubusercontent.com/Ventusltd/globalgrid2050/pipeline-news-data/dist/pipeline_headlines.json';
  var SNAPSHOT = 'https://raw.githubusercontent.com/Ventusltd/globalgrid2050/27fe29a7b4e07352ec7fff2a648ffa1a7ae9600b/uk_renewables_pipeline/' + PN_EDITION + '/news/pipeline_headlines.snapshot.json';
  var PRICE = 'https://raw.githubusercontent.com/Ventusltd/data-gb-electricity/cf48c8d6fdd9ab686c4af7261149d81a0129f7fc/derived/price-daily-browser/';
  var SCHEMA = 'globalgrid2050.news.pipeline-headlines.v1', PRICE_SCHEMA = 'data-gb-electricity.system-sell-daily.v1';
  var STALE_MS = 36 * 3600 * 1000, FUTURE_MS = 300000, REFRESH_MS = 30 * 60 * 1000, LIMIT = 60;
  var CREDIT_NEWS = 'Headlines: Pipeline News ' + PN_VERSION + ' collector (globalgrid2050), public RSS/Atom titles and links only, © the original publishers';
  var CREDIT_PRICE = 'GB system sell price: Elexon via data-gb-electricity (daily, historical)';
  var CATEGORY = { planning_decision: 'PLANNING DECISION', consent: 'CONSENTED', refusal: 'REFUSED', dco: 'DCO', finance: 'FINANCE',
    construction: 'CONSTRUCTION', energisation: 'ENERGISED', grid: 'GRID', policy: 'POLICY', datacentre: 'DATA CENTRES', other: '' };
  var TECHNOLOGY = { solar: 'SOLAR', wind: 'WIND', offshore_wind: 'OFFSHORE WIND', battery: 'BATTERY', hydro: 'HYDRO', tidal: 'TIDAL' };
  // REPD registry technology code (W06 TECH keys) -> the headline feed's technology label
  var REPD_TO_FEED = { solar: 'solar', solar_roof: 'solar', wind_onshore: 'wind', wind_offshore: 'offshore_wind', bess: 'battery', hydro: 'hydro', tidal: 'tidal' };
  var esc = P.esc || function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };

  // ---- pure rules (ported; see header)
  function publicationStamp(value) {
    if (typeof value !== 'string') return NaN;
    var m = /^(\d{4})-(\d{2})-(\d{2})(?:T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,9})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d))?$/.exec(value);
    if (!m) return NaN;
    var y = +m[1], mo = +m[2], d = +m[3], leap = y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0);
    var days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if (y < 1900 || mo < 1 || mo > 12 || d < 1 || d > days[mo - 1]) return NaN;
    return Date.parse(value);
  }
  function publicHttpsUrl(value) {
    if (typeof value !== 'string') return null;
    try {
      var u = new URL(value), h = u.hostname.toLowerCase();
      if (u.protocol !== 'https:' || u.username || u.password || h.indexOf('.') < 0 || h.indexOf(':') >= 0 || /\.$/.test(h) ||
          /^[\d.]+$/.test(h) || /(^|\.)(localhost|local|internal)$/.test(h) || (u.port && u.port !== '443')) return null;
      return u.href;
    } catch (e) { return null; }
  }
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function fmtDay(ms) { var d = new Date(ms); return d.getUTCDate() + ' ' + MON[d.getUTCMonth()] + ' ' + d.getUTCFullYear(); }
  function fmtStamp(ms, withTime) {
    var d = new Date(ms);
    return fmtDay(ms) + (withTime ? ' ' + ('0' + d.getUTCHours()).slice(-2) + ':' + ('0' + d.getUTCMinutes()).slice(-2) + ' UTC' : '');
  }
  function age(ms, now) {
    var a = now - ms;
    if (a < 0) return 'just now';
    if (a < 3600000) return Math.max(1, Math.round(a / 60000)) + ' min ago';
    if (a < 48 * 3600000) return Math.round(a / 3600000) + ' h ago';
    return Math.floor(a / 86400000) + ' days ago';
  }
  function shortAge(ms, now) { var a = Math.max(0, now - ms); return a < 3600000 ? Math.round(a / 60000) + 'm' : a < 48 * 3600000 ? Math.round(a / 3600000) + 'h' : Math.round(a / 86400000) + 'd'; }
  /* Date of one headline: Publisher date, else First collected, else unknown. Never throws on any input type. */
  function dateOf(item, now) {
    var hasTime = function (s) { return typeof s === 'string' && s.indexOf('T') > 0; };
    var p = publicationStamp(item.date);
    if (isFinite(p) && p - now <= FUTURE_MS) return { ms: p, kind: 'Publisher date', time: hasTime(item.date) };
    var f = publicationStamp(item.first_seen);
    if (isFinite(f) && f - now <= FUTURE_MS) return { ms: f, kind: 'First collected', time: hasTime(item.first_seen) };
    var ahead = (isFinite(p) && p - now > FUTURE_MS) || (isFinite(f) && f - now > FUTURE_MS);
    return { ms: NaN, kind: null, time: false, note: ahead ? 'Date unavailable (ahead of this clock)' : 'Date unavailable' };
  }
  function dateText(dt, now) { return dt.kind ? fmtStamp(dt.ms, false) + ' · ' + age(dt.ms, now) : dt.note; }
  /* Feed status, after live-news.js label(): a pure function of the file's date, its status, the clock and the source. */
  function feedLabel(doc, source, now) {
    if (source === 'offline') return { state: 'offline', chip: 'OFFLINE', text: 'Offline mode: the ticker does not fetch. Headlines unknown, not zero.' };
    if (source === 'loading') return { state: 'loading', chip: '…', text: 'Loading the Pipeline News headline feed…' };
    var when = doc ? publicationStamp(doc.generated_at) : NaN;
    if (source === 'none' || !isFinite(when)) return { state: 'unavailable', chip: 'NO FEED', text: 'Headline feed failed to load (live and saved snapshot). Headlines unknown, not zero.' };
    var at = fmtStamp(when, true);
    if (source === 'snapshot') return { state: 'snapshot', chip: 'SAVED ' + shortAge(when, now), text: 'Live source unavailable. Showing a saved snapshot collected ' + at + '; its articles may be older.' };
    if (doc.status === 'failed') return { state: 'failed', chip: 'FAILED', text: 'Source collection failed at ' + at + '. Any displayed headlines were retained from earlier collections.' };
    if (when - now > FUTURE_MS) return { state: 'future', chip: 'CLOCK?', text: 'Feed timestamp is ahead of this clock. Collection time needs review: ' + at + '.' };
    var overdue = now - when > STALE_MS;
    if (doc.status === 'partial') {
      var c = doc.counts || {}, ok = Number.isInteger(c.feeds_ok) ? c.feeds_ok : null, bad = Number.isInteger(c.feeds_failed) ? c.feeds_failed : null;
      var cov = ok !== null && bad !== null ? ' (' + ok + ' sources succeeded, ' + bad + ' failed)' : '';
      return { state: overdue ? 'overdue-partial' : 'partial', chip: (overdue ? 'STALE ' : 'PARTIAL ') + shortAge(when, now),
        text: 'Partial source collection' + cov + '. Feed checked ' + at + (overdue ? '; refresh is overdue.' : '. Displaying available headlines.') };
    }
    if (doc.status !== 'ok') return { state: 'unknown', chip: '? ' + shortAge(when, now), text: 'Feed checked ' + at + '; collection status unknown.' };
    if (overdue) return { state: 'overdue', chip: 'STALE ' + shortAge(when, now), text: 'Feed last checked ' + at + '; refresh is overdue. Article dates may be older.' };
    return { state: 'live', chip: 'LIVE ' + shortAge(when, now), text: 'Feed checked ' + at + '. Article dates are shown separately.' };
  }
  /* Whole-document checks fail closed; single bad items are skipped and never stop the rest. */
  function rowsOf(doc, now) {
    if (!doc || doc.schema !== SCHEMA || !Array.isArray(doc.items) || doc.items.length > 10000 || !isFinite(publicationStamp(doc.generated_at))) return null;
    var seen = {}, rows = [];
    for (var i = 0; i < doc.items.length; i++) {
      var it = doc.items[i];
      if (!it || typeof it !== 'object' || typeof it.title !== 'string' || !it.title.trim() || it.title.length > 1000) continue;
      var link = publicHttpsUrl(it.link); if (!link) continue;
      var dt = dateOf(it, now);
      var pm = it.possible_match && typeof it.possible_match === 'object' && /^\d+$/.test(String(it.possible_match.repd_ref || '')) && typeof it.possible_match.site_name === 'string'
        ? { ref: String(it.possible_match.repd_ref), name: it.possible_match.site_name } : null;
      var row = { title: it.title.trim(), link: link, source: typeof it.source === 'string' && it.source.trim() ? it.source.trim() : 'Publisher not supplied',
        dt: dt, category: CATEGORY[it.category] || '', tech: typeof it.technology === 'string' && TECHNOLOGY[it.technology] ? it.technology : null, match: pm };
      var old = seen[link];
      if (old) {   // same link twice: keep the newer dated copy
        if (isFinite(dt.ms) && !(old.dt.ms >= dt.ms)) { rows[rows.indexOf(old)] = row; seen[link] = row; }
        continue;
      }
      seen[link] = row; rows.push(row);
    }
    rows.sort(function (a, b) {
      var ad = isFinite(a.dt.ms), bd = isFinite(b.dt.ms);
      if (ad !== bd) return ad ? -1 : 1;
      return (ad ? b.dt.ms - a.dt.ms : 0) || (a.link < b.link ? -1 : a.link > b.link ? 1 : 0);
    });
    return rows.slice(0, LIMIT);
  }

  // ---- local relevance (only what the feed entry itself names)
  var GENERIC = {}; ('solar farm park wind windfarm battery batteries storage energy project bess the and of limited ltd extension phase site power station ' +
    'offshore onshore hybrid scheme plant pv array generating centre center facility grid hub east west north south land at near').split(' ').forEach(function (w) { GENERIC[w] = 1; });
  function norm(v) { return ' ' + String(v || '').normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/&/g, ' and ').replace(/[^a-z0-9]+/g, ' ').trim() + ' '; }
  function distinctive(name) {
    var first = String(name || '').split(/\s+-\s+|,/)[0];
    var all = norm(first).trim().split(' ').filter(Boolean);
    var keep = all.filter(function (t) { return !GENERIC[t]; });
    if (!keep.length) return null;
    // keep the name as written, e.g. "botley west", minus trailing generic words only
    var end = all.length; while (end > 0 && GENERIC[all[end - 1]]) end--;
    var s = all.slice(0, end).join(' ');
    return s.replace(/\s/g, '').length >= 5 ? ' ' + s + ' ' : null;
  }
  var ctx = { state: 'none', at: null, sites: [], techs: {}, selected: null, asked: 0 };
  function relevance(row) {
    var why = [], score = 0, t = norm(row.title), i, s;
    if (ctx.selected && row.match && row.match.ref === ctx.selected.ref) { score += 100; why.push('its feed entry names REPD ' + row.match.ref + ' (' + row.match.name + '), the site you selected'); }
    for (i = 0; i < ctx.sites.length; i++) {
      s = ctx.sites[i];
      if (row.match && row.match.ref === s.ref && !(ctx.selected && ctx.selected.ref === s.ref)) { score += 60; why.push('its feed entry names REPD ' + s.ref + ' (' + row.match.name + '), ' + km(s.d) + ' from you'); break; }
    }
    for (i = 0; i < ctx.sites.length; i++) {
      s = ctx.sites[i];
      if (s.key && t.indexOf(s.key) >= 0) { score += 40; why.push('the headline names "' + s.key.trim() + '", REPD ' + s.ref + ' ' + km(s.d) + ' from you'); break; }
    }
    if (row.tech && ctx.techs[row.tech]) { score += 10; why.push('the feed labels it ' + TECHNOLOGY[row.tech] + ', and ' + ctx.techs[row.tech] + ' nearby REPD site' + (ctx.techs[row.tech] === 1 ? ' is' : 's are') + ' ' + TECHNOLOGY[row.tech]); }
    return { score: score, why: why };
  }
  function km(m) { return m < 1000 ? Math.round(m) + ' m' : (m / 1000).toFixed(m < 10000 ? 1 : 0) + ' km'; }
  var CTX_RADIUS = 25000, CTX_MOVE = 1500, CTX_EVERY = 60000;
  function askContext(force) {
    var c = P.camLL ? P.camLL() : null; if (!c || !isFinite(c.lat) || !isFinite(c.lon)) return;
    var now = Date.now();
    if (!force && ctx.at && P.dist(ctx.at[0], ctx.at[1], c.lat, c.lon) < CTX_MOVE && now - ctx.asked < CTX_EVERY) return;
    ctx.asked = now; ctx.at = [c.lat, c.lon];
    var answered = false;
    try {
      P.emit('repd:query', { lat: c.lat, lon: c.lon, n: 25, radiusM: CTX_RADIUS, all: true, reply: function (list, meta) {
        answered = true;
        var before = ctxKey();
        if (!meta || !meta.loaded || !Array.isArray(list)) { ctx.state = meta && meta.state === 'error' ? 'error' : 'notloaded'; ctx.sites = []; ctx.techs = {}; }
        else {
          ctx.state = 'ok';
          ctx.sites = list.filter(function (r) { return r && r.ref != null && isFinite(r.d); }).map(function (r) { return { ref: String(r.ref), name: String(r.name || ''), tech: r.tech, d: +r.d, key: distinctive(r.name) }; });
          ctx.techs = {};
          ctx.sites.forEach(function (s) { var f = REPD_TO_FEED[s.tech]; if (f && s.d <= 10000) ctx.techs[f] = (ctx.techs[f] || 0) + 1; });
        }
        if (ctxKey() !== before) render();
      } });
    } catch (e) { /* another module's handler failed; keep the plain order */ }
    if (!answered && ctx.state === 'none') ctx.state = 'nomodule';
  }
  function ctxKey() { return ctx.state + '|' + (ctx.selected ? ctx.selected.ref : '') + '|' + ctx.sites.map(function (s) { return s.ref; }).join(','); }

  // ---- state
  var S = { doc: null, source: P.offline ? 'offline' : 'loading', rows: [], price: null, priceErr: '', shown: [], key: '', hidden: false, fetchedAt: 0 };
  try { S.hidden = W.localStorage.getItem('p-ticker-hidden') === '1'; } catch (e) { /* none */ }
  var reducedMQ = W.matchMedia ? W.matchMedia('(prefers-reduced-motion: reduce)') : null;
  function reduced() { return !!(P.reduced || (reducedMQ && reducedMQ.matches)); }

  // ---- loading
  function loadFeed() {
    if (P.offline) { S.source = 'offline'; render(); return Promise.resolve(); }
    var now = Date.now();
    return P.data.fetchJSON(LIVE, { cache: false, timeout: 12000 }).then(function (doc) {
      var rows = rowsOf(doc, Date.now()); if (!rows) throw new Error('invalid headline feed');
      S.doc = doc; S.rows = rows; S.source = 'live';
    }).catch(function () {
      if (S.source === 'live' && S.doc) return;     // keep the last good live copy; its label still ages honestly
      return P.data.fetchJSON(SNAPSHOT, { cache: true, timeout: 12000 }).then(function (doc) {
        var rows = rowsOf(doc, Date.now()); if (!rows) throw new Error('invalid snapshot');
        S.doc = doc; S.rows = rows; S.source = 'snapshot';
      }).catch(function () { S.doc = null; S.rows = []; S.source = 'none'; });
    }).then(function () { S.fetchedAt = now; render(); P.emit('ticker:status', status()); });
  }
  function loadPrice() {
    if (P.offline) return;
    P.data.fetchJSON(PRICE + 'index.json', { timeout: 15000 }).then(function (idx) {
      if (!idx || idx.schema !== PRICE_SCHEMA + '.index' || idx.unit !== 'GBP/MWh' || !/^\d{4}-\d{2}-\d{2}$/.test(idx.last_date || '') || !Array.isArray(idx.parts)) throw new Error('price index contract');
      var y = +idx.last_date.slice(0, 4), part = idx.parts.filter(function (p) { return p && p.year === y && p.path === y + '.json'; })[0];
      if (!part) throw new Error('price year part missing');
      return P.data.fetchJSON(PRICE + part.path, { timeout: 15000 }).then(function (data) {
        if (!data || data.schema !== PRICE_SCHEMA || data.unit !== 'GBP/MWh' || !Array.isArray(data.rows)) throw new Error('price year contract');
        for (var i = data.rows.length - 1; i >= 0; i--) {
          var r = data.rows[i];
          if (r && r.priced_periods > 0 && isFinite(r.mean_available_gbp_per_mwh) && isFinite(publicationStamp(r.date))) {
            S.price = { date: r.date, ms: publicationStamp(r.date), mean: +r.mean_available_gbp_per_mwh, min: r.minimum_observed_gbp_per_mwh, max: r.maximum_observed_gbp_per_mwh,
              coverage: r.coverage_status, priced: r.priced_periods, expected: r.expected_periods, last: idx.last_date };
            break;
          }
        }
        if (!S.price) throw new Error('no priced day');
        render();
      });
    }).catch(function (e) { S.priceErr = (e && e.message) || 'price unavailable'; S.price = null; render(); });
  }

  // ---- view
  var host = null, panelBody = null;
  function status() {
    var lab = feedLabel(S.doc, S.source, Date.now());
    return { state: lab.state, chip: lab.chip, text: lab.text, source: S.source, items: S.rows.length, generated_at: S.doc ? S.doc.generated_at : null,
      context: ctx.state, near: S.shown.filter(function (x) { return x.rel && x.rel.score > 0; }).length, hidden: S.hidden, shown: !!host, reduced: reduced(),
      price: S.price ? { date: S.price.date, mean: S.price.mean } : null, order: S.shown.map(function (x) { return x.kind === 'price' ? 'price' : x.row.link; }) };
  }
  function entries() {
    var now = Date.now(), list = S.rows.map(function (row, i) { return { kind: 'news', row: row, rel: relevance(row), i: i }; });
    list.sort(function (a, b) { return b.rel.score - a.rel.score || a.i - b.i; });
    if (S.price) {
      var at = 0; while (at < list.length && list[at].rel.score > 0) at++;
      list.splice(at, 0, { kind: 'price', p: S.price, rel: { score: 0, why: [] } });
    }
    return list;
  }
  /* Strip item: headline and publisher only, linked to the article. The market item names its settlement day inside the
     headline, so a historical price never reads as a live quote; it links to Pipeline News, which shows it. */
  function itemHTML(e) {
    if (e.kind === 'price') return '<span class="p-ticker-t">GB system sell price £' + e.p.mean.toFixed(2) + '/MWh, ' + esc(fmtDay(e.p.ms)) + ' daily mean — Elexon</span>';
    return '<span class="p-ticker-t">' + esc(e.row.title + ' — ' + e.row.source) + '</span>';
  }
  function itemHref(e) { return e.kind === 'price' ? PN_URL : e.row.link; }
  // the strip is not drawn for these states: an empty or "failed" strip would read as "no news" (unknown, never zero)
  var NO_STRIP = { offline: 1, unavailable: 1 };
  function unmount() {
    if (host && host.parentNode) host.parentNode.removeChild(host);
    host = null; D.body.classList.remove('p-news-on');
  }
  function mount() {
    if (!host || !host.parentNode) {
      host = D.createElement('div'); host.id = 'p-ticker-edge'; host.className = 'p-ticker'; host.setAttribute('role', 'region');
      host.setAttribute('data-p-label-avoid', '');   // core label placer: no map names under the strip (.p-ticker-host is gone)
      D.body.appendChild(host); wire(host);
    }
    D.body.classList.add('p-news-on');
    return host;
  }
  function render() {
    var now = Date.now(), lab = feedLabel(S.doc, S.source, now), list = entries();
    S.shown = list;
    if (S.hidden || NO_STRIP[lab.state] || (lab.state !== 'loading' && !list.length)) {
      S.key = ''; unmount(); P.credit('ticker', null); P.credit('ticker-price', null); renderPanel(); emitLayout(); return;
    }
    var key = JSON.stringify([lab.state, lab.text, list.map(function (e) { return e.kind === 'price' ? 'p' + e.p.date : e.row.link; })]);
    if (host && host.parentNode && key === S.key) { sync(); renderPanel(); return; }
    S.key = key;
    var el = mount();
    el.setAttribute('data-state', lab.state);
    el.setAttribute('aria-label', 'Pipeline News headlines, each opens its article in a new tab. Feed status: ' + lab.text);
    if (lab.state === 'loading') { el.setAttribute('aria-busy', 'true'); el.innerHTML = ''; }   // a quiet empty band; nothing claimed yet
    else {
      el.removeAttribute('aria-busy');
      var items = list.map(function (e) {
        return '<li><a class="p-ticker-item" href="' + esc(itemHref(e)) + '" target="_blank" rel="noopener noreferrer">' + itemHTML(e) + '</a></li>';
      }).join('');
      var copy = list.map(function (e) { return '<span class="p-ticker-item">' + itemHTML(e) + '</span>'; }).join('');
      el.innerHTML = '<div class="p-ticker-vp"><div class="p-ticker-track"><ul class="p-ticker-list" aria-label="Headlines with publisher">' + items + '</ul>' +
        (list.length > 1 ? '<div class="p-ticker-list p-ticker-copy" aria-hidden="true" inert>' + copy + '</div>' : '') + '</div></div>';
    }
    P.credit('ticker', S.source === 'live' || S.source === 'snapshot' ? CREDIT_NEWS : null);
    P.credit('ticker-price', S.price ? CREDIT_PRICE : null);
    sync(); measure(); renderPanel(); emitLayout();
  }
  // floating controls move with --p-edge; core slots that are placed in JS (layoutSlots) follow on the next resize event
  var lastOn = null;
  function emitLayout() {
    var on = !!host;
    if (on === lastOn) return; lastOn = on;
    try { W.dispatchEvent(new Event('resize')); } catch (e) { /* old engines */ }
  }
  /* data-motion: flowing (the loop runs) | held (paused where it is: finger on the strip, a card open) |
     static (no loop, from the start, swipe to scroll: reduced motion, keyboard focus, a single item). */
  var focused = false, cardOpen = false, touching = false, touchT = 0;
  function sync() {
    if (!host) return;
    var box = host;
    var stat = reduced() || focused || S.shown.length < 2, held = touching || cardOpen;
    box.setAttribute('data-motion', stat ? 'static' : held ? 'held' : 'flowing');
    box.setAttribute('data-reduced', reduced() ? 'true' : 'false');
  }
  function measure() {
    if (!host) return;
    var box = host, list = host.querySelector('ul.p-ticker-list'); if (!list) return;
    var w = list.getBoundingClientRect().width;
    box.style.setProperty('--p-ticker-w', w + 'px');
    box.style.setProperty('--p-ticker-dur', Math.max(20, w / 45) + 's');
  }
  function wire(el) {
    // keyboard focus on a headline stops the loop and lets the browser scroll that headline into view (as in Pipeline News)
    el.addEventListener('focusin', function () { focused = true; sync(); });
    el.addEventListener('focusout', function (e) { if (!el.contains(e.relatedTarget)) { focused = false; sync(); } });
    // a finger on the strip holds it where it is, so the headline under it can be read and tapped
    el.addEventListener('pointerdown', function () { touching = true; clearTimeout(touchT); sync(); });
    var lift = function () { clearTimeout(touchT); touchT = setTimeout(function () { touching = false; sync(); }, 1500); };
    el.addEventListener('pointerup', lift); el.addEventListener('pointercancel', lift); el.addEventListener('pointerleave', lift);
  }
  function setHidden(on) {
    S.hidden = !!on; try { W.localStorage.setItem('p-ticker-hidden', on ? '1' : '0'); } catch (e) { /* none */ }
    focused = false; S.key = ''; render();
    if (on && P.note) P.note('Ticker hidden. Show it again from Pipeline News.', 3500);
  }
  function linkBtn(href, text, rel) { return '<a class="pbtn p-ticker-link" href="' + esc(href) + '" target="_blank" rel="' + (rel || 'noopener') + '">' + esc(text) + '</a>'; }
  function openItem(k) {
    var e = S.shown[k]; if (!e) return;
    var now = Date.now(), lab = feedLabel(S.doc, S.source, now), h = '';
    if (e.kind === 'price') {
      var p = e.p;
      h = '<p>£' + esc(p.mean.toFixed(2)) + '/MWh daily mean of available half-hours (observed range £' + esc(String(p.min)) + ' to £' + esc(String(p.max)) + ').</p>' +
        '<p class="p-ticker-cmeta">Settlement date ' + esc(fmtDay(p.ms)) + ' · ' + esc(age(p.ms, now)) + ' · ' + esc(String(p.priced)) + ' of ' + esc(String(p.expected)) + ' periods priced · ' + esc(String(p.coverage || 'coverage unknown')) + '</p>' +
        '<p class="p-ticker-cnote">Historical Elexon system sell price from the pinned data-gb-electricity edition that Pipeline News reads (last date ' + esc(p.last) + '). It is not a live quote or forecast.</p>' +
        '<p class="p-ticker-acts">' + linkBtn(PN_URL, 'Open Pipeline News') + linkBtn(PRICE + 'index.json', 'Source index') + '</p>';
      P.card({ title: 'GB system sell price', cap: 'MARKET · PIPELINE NEWS SOURCE', html: h });
    } else {
      var r = e.row;
      h = '<p class="p-ticker-cmeta">' + esc(r.source) + ' · ' + (r.dt.kind ? esc(r.dt.kind + ' ' + fmtStamp(r.dt.ms, r.dt.time) + ' · ' + age(r.dt.ms, now)) : '<span class="p-ticker-unk">' + esc(r.dt.note) + '</span>') + '</p>' +
        ((r.category || r.tech) ? '<p class="p-ticker-cmeta">' + esc([r.category, r.tech ? TECHNOLOGY[r.tech] : ''].filter(Boolean).join(' · ')) + ' (labels read from the headline)</p>' : '') +
        (r.match ? '<p>Possible match: ' + esc(r.match.name) + ' (REPD ' + esc(r.match.ref) + '). The collector found a name coincidence for review. It is not a confirmed link.</p>' : '') +
        (e.rel.score > 0 ? '<p class="p-ticker-cnear">Shown first because ' + esc(e.rel.why.join('; ')) + '.</p>' : '') +
        '<p class="p-ticker-cnote">Feed: ' + esc(lab.text) + '</p>' +
        '<p class="p-ticker-acts">' + linkBtn(PN_NEWS, 'Open in Pipeline News') + linkBtn(r.link, 'Original · ' + r.source, 'noopener noreferrer') +
        (r.match ? '<button type="button" class="pbtn" data-p-ticker-repd="' + esc(r.match.ref) + '">REPD ' + esc(r.match.ref) + '</button>' : '') + '</p>';
      P.card({ title: r.title, cap: 'PIPELINE NEWS HEADLINE', html: h });
    }
    cardOpen = true; sync();
  }
  function ctxText() {
    return ctx.state === 'ok' ? ctx.sites.length + ' REPD sites within 25 km; headlines go first only when their own feed entry names one of them.' :
      ctx.state === 'notloaded' ? 'off until the REPD layer has loaded.' : ctx.state === 'error' ? 'off (REPD register failed to load).' : 'off (no REPD module).';
  }
  D.addEventListener('click', function (e) {
    var b = e.target && e.target.closest && e.target.closest('[data-p-ticker-repd]'); if (!b) return;
    e.preventDefault(); P.emit('repd:show', { ref: b.getAttribute('data-p-ticker-repd') });
  });
  function renderPanel() {
    if (!P.panel) return;
    var now = Date.now(), lab = feedLabel(S.doc, S.source, now);
    var more = function (k, what) { return ' <button type="button" class="pbtn p-ticker-more" data-p-ticker-i="' + k + '" aria-label="Details: ' + esc(what) + '">Details</button>'; };
    var rows = (S.shown.length ? S.shown : entries()).map(function (e, k) {
      if (e.kind === 'price') return '<li><b>MARKET</b> GB system sell price £' + e.p.mean.toFixed(2) + '/MWh · ' + esc(fmtDay(e.p.ms)) + ' (historical)' + more(k, 'GB system sell price') + '</li>';
      var r = e.row;
      return '<li>' + (e.rel.score > 0 ? '<b class="p-ticker-near">NEAR</b> ' : '') + '<a href="' + esc(r.link) + '" target="_blank" rel="noopener noreferrer">' + esc(r.title) + '</a> — ' + esc(r.source) +
        ' · <span class="' + (r.dt.kind ? '' : 'p-ticker-unk') + '">' + esc(r.dt.kind ? r.dt.kind + ' ' + dateText(r.dt, now) : r.dt.note) + '</span>' + more(k, r.title) + '</li>';
    }).join('');
    var html = '<div class="p-ticker-panel"><p class="p-ticker-pstat" data-state="' + esc(lab.state) + '">' + esc(lab.text) + '</p>' +
      '<p><button type="button" class="pbtn" data-p-ticker-toggle="1" aria-pressed="' + (S.hidden ? 'false' : 'true') + '">' + (S.hidden ? 'Show ticker strip' : 'Hide ticker strip') + '</button> ' +
      linkBtn(PN_NEWS, 'Open Pipeline News') + '</p>' +
      (rows ? '<ol class="p-ticker-plist">' + rows + '</ol>' : '<p>No headlines to show. Headlines unknown, not zero.</p>') +
      '<p class="p-ticker-cnote">' + esc(S.rows.length + ' headlines, newest first. Refresh is overdue after 36 h. The collector runs at 04:41, 10:41 and 16:41 UTC. ' +
      (S.price ? 'Market item: settlement date ' + S.price.date + ' (historical, not a live quote). ' : S.priceErr ? 'Market item unavailable (' + S.priceErr + '). ' : '')) + '</p>' +
      '<p class="p-ticker-cnote">Pipeline News ' + PN_VERSION + ' (edition ' + PN_EDITION + ') feeds, streamed at run time. Headlines and links only, from public RSS/Atom feeds. Local ranking: ' + esc(ctxText()) + '</p></div>';
    if (!panelBody) {
      panelBody = P.panel('ticker', html, { title: 'Pipeline News', icon: 'NEWS', open: false });
      if (panelBody) panelBody.addEventListener('click', function (e) {
        var t = e.target && e.target.closest ? e.target : null; if (!t) return;
        if (t.closest('[data-p-ticker-toggle]')) { setHidden(!S.hidden); return; }
        var it = t.closest('[data-p-ticker-i]'); if (it) openItem(+it.getAttribute('data-p-ticker-i'));
      });
    } else panelBody.innerHTML = html;
  }

  // ---- wiring
  P.on('repd:select', function (d) { if (d && d.ref != null) { ctx.selected = { ref: String(d.ref), at: Date.now() }; render(); } });
  P.on('repd:ready', function () { askContext(true); });
  P.on('arrive', function () { askContext(true); });
  P.on('resize', measure);
  P.on('ticker:query', function (q) { if (q && typeof q.reply === 'function') q.reply(status()); });
  P.on('ticker:show', function (q) { setHidden(q && q.hidden === true); });
  if (reducedMQ && reducedMQ.addEventListener) reducedMQ.addEventListener('change', function () { sync(); });
  // The shared card has no close event; a tap on the canvas or another card ends "reading".
  D.addEventListener('pointerdown', function (e) { if (cardOpen && !(e.target.closest && (e.target.closest('#card') || e.target.closest('.p-ticker') || e.target.closest('.p-ticker-panel')))) { cardOpen = false; sync(); } }, true);
  // before the first frame: the strip's empty band (and --p-edge) is in place, so controls do not jump when headlines arrive
  if (!S.hidden && !P.offline) { mount().setAttribute('data-state', 'loading'); host.setAttribute('aria-busy', 'true'); host.setAttribute('aria-label', 'Pipeline News headlines, loading'); lastOn = true; }
  P.ready(function () {
    render();
    loadFeed().then(loadPrice);
    askContext(true);
    setInterval(function () { askContext(false); }, 15000);
    setInterval(function () { if (!P.offline) loadFeed(); else render(); }, REFRESH_MS);
    setInterval(function () { if (!S.hidden) render(); }, 60000);   // ages and the overdue label move with the clock
  });
})();
