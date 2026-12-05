(function () {
'use strict';
var D = JSON.parse(document.getElementById('data').textContent);
var GLYPH = {king: '♚', queen: '♛', rook: '♜', bishop: '♝', knight: '♞', pawn: '♟'};
var LETTER = {king: 'K', queen: 'Q', rook: 'R', bishop: 'B', knight: 'N', pawn: ''};
var ORDER = ['king', 'queen', 'rook', 'bishop', 'knight', 'pawn'];
var FILES = 'abcdefgh';
var $ = function (id) { return document.getElementById(id); };
var ROLE = {}; D.roles.forEach(function (r) { ROLE[r.id] = r; });
var PIECE = {}; D.pieces.forEach(function (p) { PIECE[p.id] = p; });
var PLAYER = {}; D.players.forEach(function (p) { PLAYER[p.id] = p; });
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
function colour(p) { var r = ROLE[p.role]; return r ? r.colour : '#4c5a65'; }
function roleTitle(p) { var r = ROLE[p.role]; return r ? r.title : (p.role || 'other'); }
function pname(id) { var p = PLAYER[id]; return p ? p.name : id; }
function pct(x) { return Math.round((+x || 0) * 100); }

/* ---------- state ---------- */
var S = {game: -1, ply: 0, timer: null, player: null, sel: null, pos: {}, types: {}, last: null};

function startPos() {
  var pos = {}; D.pieces.forEach(function (p) { if (p.square) pos[p.square] = p.id; }); return pos;
}
/* Replays moves 1..ply from the start (cheap: at most a few hundred plies). Handles captures, en passant,
   castling and promotion from from/to alone, so it does not depend on the generator's notation. */
function compute(ply) {
  var pos = startPos(), types = {}, last = null;
  var g = D.games[S.game]; var mv = g ? g.moves : [];
  for (var i = 0; i < ply && i < mv.length; i++) {
    var m = mv[i], id = pos[m.from] || m.piece; if (!id) continue;
    var p = PIECE[id] || {type: 'pawn'}, t = types[id] || p.type, capSq = null;
    if (pos[m.to]) capSq = m.to;
    else if (t === 'pawn' && m.from[0] !== m.to[0]) { capSq = m.to[0] + m.from[1]; if (!pos[capSq]) capSq = null; }
    if (capSq) delete pos[capSq];
    delete pos[m.from];
    if (t === 'king' && Math.abs(FILES.indexOf(m.from[0]) - FILES.indexOf(m.to[0])) === 2) {
      var r = m.from[1], kside = m.to[0] === 'g' || FILES.indexOf(m.to[0]) > 4;
      var rf = (kside ? 'h' : 'a') + r, rt = (kside ? 'f' : 'd') + r;
      if (pos[rf]) { pos[rt] = pos[rf]; delete pos[rf]; }
    }
    pos[m.to] = id;
    if (t === 'pawn' && (m.to[1] === '8' || m.to[1] === '1')) {
      var pr = String(m.promotion || 'queen').toLowerCase();
      types[id] = {q: 'queen', r: 'rook', b: 'bishop', n: 'knight'}[pr] || (GLYPH[pr] ? pr : 'queen');
    }
    last = {from: m.from, to: m.to, cap: capSq};
  }
  S.pos = pos; S.types = types; S.last = last;
}

/* ---------- board ---------- */
var board = $('board'), squares = {};
(function buildBoard() {
  for (var r = 8; r >= 1; r--) for (var f = 0; f < 8; f++) {
    var sq = FILES[f] + r, b = document.createElement('button');
    b.className = 'sq ' + ((f + r) % 2 ? 'l' : 'd'); b.dataset.sq = sq; b.setAttribute('role', 'gridcell');
    b.innerHTML = (f === 0 ? '<span class="co r">' + r + '</span>' : '') + (r === 1 ? '<span class="co f">' + FILES[f] + '</span>' : '') + '<span class="slot"></span>';
    squares[sq] = b; board.appendChild(b);
  }
})();
function draw() {
  Object.keys(squares).forEach(function (sq) {
    var b = squares[sq], id = S.pos[sq], slot = b.querySelector('.slot');
    b.classList.toggle('mv', !!(S.last && (S.last.from === sq || S.last.to === sq)));
    b.classList.toggle('cap', !!(S.last && S.last.cap === sq && S.last.cap !== S.last.to));
    b.classList.toggle('sel', !!id && id === S.sel);
    if (!id) {
      slot.innerHTML = ''; b.classList.remove('has'); b.removeAttribute('data-id');
      b.setAttribute('aria-label', sq + ' empty'); b.tabIndex = -1; return;
    }
    var p = PIECE[id] || {id: id, side: id[0] === 'w' ? 'white' : 'black', type: 'pawn', label: id}, t = S.types[id] || p.type;
    b.classList.add('has'); b.dataset.id = id; b.tabIndex = 0;
    b.setAttribute('aria-label', sq + ': ' + p.side + ' ' + t + ', ' + (p.label || '') + ' (' + roleTitle(p) + ')');
    slot.innerHTML = '<span class="pc ' + p.side + '" style="--role:' + colour(p) + '">' + GLYPH[t] + '︎<span class="pl">' + esc(p.label || '') + '</span></span>';
  });
  var g = D.games[S.game], n = g ? g.moves.length : 0;
  $('scrub').max = n; $('scrub').value = S.ply;
  $('plyout').textContent = S.ply + ' / ' + n;
  var note = $('note');
  if (!g) { note.innerHTML = 'Pick a game to replay.'; }
  else if (S.ply === 0) {
    note.innerHTML = '<b>Start.</b> ' + esc(pname(g.white)) + ' (white) against ' + esc(pname(g.black)) + ' (black). Press play or step forward.';
  } else {
    var m = g.moves[S.ply - 1], p2 = PIECE[m.piece] || PIECE[S.pos[m.to]] || {}, mvno = Math.ceil(m.ply / 2) + (m.ply % 2 ? '.' : '...');
    var df = FILES.indexOf(m.to[0]) - FILES.indexOf(m.from[0]);
    var pr = m.promotion ? '=' + (LETTER[String(m.promotion).toLowerCase()] || String(m.promotion).charAt(0).toUpperCase()) : '';
    var mvs = m.san || ((p2.type === 'king' && Math.abs(df) === 2) ? (df > 0 ? 'O-O' : 'O-O-O') :
      (LETTER[p2.type] || '') + m.from + (m.capture ? 'x' : '-') + m.to + pr) + (m.check ? '+' : '');
    var san = mvno + ' ' + mvs;
    var end = S.ply === n ? ' <b>Result ' + esc(g.result) + '.</b>' : '';
    note.innerHTML = '<b>' + esc(san) + '</b> ' + esc(m.note || '') + end;
  }
  $('first').disabled = $('prev').disabled = !g || S.ply === 0;
  $('next').disabled = $('last').disabled = !g || S.ply >= n;
  var playing = !!S.timer;
  $('playbtn').innerHTML = playing ? '❚❚' : '▶︎';
  $('playbtn').setAttribute('aria-label', playing ? 'Pause' : 'Play');
  var onBoard = {}; Object.keys(S.pos).forEach(function (k) { onBoard[S.pos[k]] = 1; });
  Array.prototype.forEach.call(document.querySelectorAll('.p-btn'), function (el) { el.classList.toggle('out', !onBoard[el.dataset.id]); });
}
function go(ply) {
  var g = D.games[S.game]; if (!g) return;
  S.ply = Math.max(0, Math.min(g.moves.length, ply)); compute(S.ply); draw();
}
function stop() { if (S.timer) { clearInterval(S.timer); S.timer = null; } }
function play() {
  var g = D.games[S.game]; if (!g) return;
  if (S.timer) { stop(); draw(); return; }
  if (S.ply >= g.moves.length) go(0);
  S.timer = setInterval(function () {
    if (S.ply >= g.moves.length) { stop(); draw(); return; }
    go(S.ply + 1);
  }, 1100);
  draw();
}
$('playbtn').onclick = play;
$('first').onclick = function () { stop(); go(0); };
$('prev').onclick = function () { stop(); go(S.ply - 1); };
$('next').onclick = function () { stop(); go(S.ply + 1); };
$('last').onclick = function () { stop(); go(1e9); };
$('scrub').oninput = function () { stop(); go(+this.value); };
document.addEventListener('keydown', function (e) {
  if (e.target.tagName === 'INPUT' && e.target.type !== 'range') return;
  if (e.key === 'Escape' && !$('card').hidden) { closeCard(); return; }
  if (!$('card').hidden) return;
  if (e.key === 'ArrowRight') { stop(); go(S.ply + 1); e.preventDefault(); }
  else if (e.key === 'ArrowLeft') { stop(); go(S.ply - 1); e.preventDefault(); }
  else if (e.key === ' ' && e.target === document.body) { play(); e.preventDefault(); }
});

/* ---------- games, players, table ---------- */
function loadGame(i) {
  stop(); S.game = i; S.ply = 0; compute(0);
  var g = D.games[i];
  $('gamehead').innerHTML = g ? 'Game ' + (i + 1) + ': <span class="side-dot white"></span>' + esc(pname(g.white)) + ' v <span class="side-dot black"></span>' + esc(pname(g.black)) + ' · ' + esc(g.result) + ' · ' + g.moves.length + ' plies' : '';
  Array.prototype.forEach.call(document.querySelectorAll('.g-btn'), function (b) { b.setAttribute('aria-current', +b.dataset.i === i ? 'true' : 'false'); });
  draw();
}
function renderGames() {
  var box = $('games'), html = '';
  D.games.forEach(function (g, i) {
    if (S.player && g.white !== S.player && g.black !== S.player) return;
    html += '<button class="g-btn" role="listitem" data-i="' + i + '" aria-current="' + (i === S.game) + '"><span>' + (i + 1) + '. ' + esc(pname(g.white)) + ' v ' + esc(pname(g.black)) + '</span><span class="res">' + esc(g.result) + ' · ' + g.moves.length + '</span></button>';
  });
  box.innerHTML = html || '<p class="m">No games for this player.</p>';
}
$('games').onclick = function (e) {
  var b = e.target.closest('.g-btn'); if (!b) return;
  loadGame(+b.dataset.i);
  $('play').scrollIntoView({behavior: 'smooth', block: 'start'});
};
function renderPlayers() {
  var html = '';
  ['white', 'black'].forEach(function (side) {
    html += '<div class="pcol"><h3><span class="side-dot ' + side + '"></span>' + side + '</h3>';
    D.players.filter(function (p) { return p.side === side; }).forEach(function (p) {
      html += '<button class="pl-btn" data-id="' + esc(p.id) + '" aria-pressed="' + (S.player === p.id) + '"><b>' + esc(p.name) + '</b><small>' + esc(p.strategy) + '</small></button>';
    });
    html += '</div>';
  });
  $('players').innerHTML = html;
}
$('players').onclick = function (e) {
  var b = e.target.closest('.pl-btn'); if (!b) return;
  S.player = S.player === b.dataset.id ? null : b.dataset.id;
  renderPlayers(); renderGames();
};
function renderTable() {
  var rows = D.table.map(function (r) { var o = {}; for (var k in r) o[k] = r[k]; o.pts = (r.won || 0) + 0.5 * (r.drawn || 0); return o; });
  rows.sort(function (a, b) { return b.pts - a.pts || (b.won || 0) - (a.won || 0) || String(a.player).localeCompare(b.player); });
  $('table').tBodies[0].innerHTML = rows.map(function (r) {
    var p = PLAYER[r.player] || {side: ''};
    return '<tr><td><span class="side-dot ' + esc(p.side) + '"></span>' + esc(pname(r.player)) + '</td><td>' + (r.played || 0) + '</td><td>' + (r.won || 0) + '</td><td>' + (r.drawn || 0) + '</td><td>' + (r.lost || 0) + '</td><td>' + r.pts + '</td></tr>';
  }).join('');
}
function renderPieces() {
  var ps = D.pieces.slice().sort(function (a, b) { return (a.side < b.side ? 1 : a.side > b.side ? -1 : 0) || ORDER.indexOf(a.type) - ORDER.indexOf(b.type) || String(a.square).localeCompare(b.square); });
  $('pieces').innerHTML = ps.map(function (p) {
    return '<button class="p-btn" data-id="' + esc(p.id) + '" style="--role:' + colour(p) + '" aria-label="' + esc(p.side + ' ' + p.type + ': ' + p.label) + '"><span class="gl ' + p.side + '">' + GLYPH[p.type] + '︎</span><span class="t">' + esc(p.label) + '</span></button>';
  }).join('');
  var used = {}; D.pieces.forEach(function (p) { used[p.role] = 1; });
  $('legend').innerHTML = D.roles.filter(function (r) { return used[r.id]; }).map(function (r) { return '<li><i style="background:' + esc(r.colour) + '"></i>' + esc(r.title) + '</li>'; }).join('');
  var s = D.sides || {}, t = [];
  if (s.white) t.push('White: ' + s.white + '.'); if (s.black) t.push('Black: ' + s.black + '.');
  $('sides').textContent = t.join(' ');
}
$('pieces').onclick = function (e) { var b = e.target.closest('.p-btn'); if (b) openCard(b.dataset.id, b); };
board.onclick = function (e) { var b = e.target.closest('.sq'); if (b && b.dataset.id) openCard(b.dataset.id, b); };

/* ---------- card ---------- */
var opener = null;
function bar(name, v) {
  return '<div class="bar"><span>' + name + '</span><span class="tr" role="img" aria-label="' + name + ' ' + pct(v) + '%"><span class="fi" style="display:block;width:' + pct(v) + '%"></span></span><span>' + pct(v) + '%</span></div>';
}
function fileItems(p, from, to) {
  return p.files.slice(from, to).map(function (fid) {
    var f = D.files[String(fid)];
    if (!f) return '<li><a>file ' + esc(fid) + '</a></li>';
    return '<li><a href="' + esc(f.u || '#') + '">' + esc(f.t) + '<small>' + esc(f.r) + ' / ' + esc(f.p) + '</small></a></li>';
  }).join('');
}
function openCard(id, from) {
  var p = PIECE[id]; if (!p) return;
  stop(); draw();
  S.sel = id; opener = from || null;
  var t = S.types[id] || p.type, onb = Object.keys(S.pos).some(function (k) { return S.pos[k] === id; });
  var h = '<h3 id="cardtitle"><span class="roledot" style="background:' + colour(p) + '"></span>' + esc(p.label) + '</h3>';
  h += '<div class="m">' + GLYPH[t] + '︎ ' + esc(p.side) + ' ' + esc(t) + (t !== p.type ? ' (promoted ' + esc(p.type) + ')' : '') + ' · starts on ' + esc(p.square) + (S.game >= 0 && !onb ? ' · captured in this game' : '') + '</div>';
  h += '<div class="why" style="--role:' + colour(p) + '">' + esc(p.why || '') + '</div>';
  h += '<dl><dt>role</dt><dd>' + esc(roleTitle(p)) + '</dd><dt>size</dt><dd>' + (p.size || 0) + ' files' + (p.lines ? ', ' + Number(p.lines).toLocaleString('en-GB') + ' lines' : '') + '</dd>' +
    '<dt>repos</dt><dd>' + esc((p.repos || []).join(', ') || 'none') + '</dd><dt>community</dt><dd>#' + esc(p.community) + '</dd></dl>';
  h += bar('reach', p.reach) + bar('unique', p.unique) + (p.centrality != null ? bar('centrality', p.centrality) : '');
  h += '<p class="m" style="font-size:12px">Reach: share of its files reachable from an entry point. Unique: share not flagged as a likely duplicate. Signals for review, never for deletion.</p>';
  if (p.topics && p.topics.length) h += '<h4>Explore Code topics</h4><div class="tags">' + p.topics.map(function (tp) { return '<a href="' + esc(tp.u) + '">' + esc(tp.title) + ' (' + tp.n + ')</a>'; }).join('') + '</div>';
  h += '<h4>Files (' + p.files.length + (p.size > p.files.length ? ' of ' + p.size : '') + ', most central first)</h4><ul id="flist">' + fileItems(p, 0, 12) + '</ul>';
  if (p.files.length > 12) h += '<button class="more" id="fmore">show all ' + p.files.length + ' files</button>';
  $('cardbody').innerHTML = h;
  $('card').style.setProperty('--role', colour(p));
  $('card').hidden = false; $('scrim').hidden = false; $('card').scrollTop = 0;
  var more = $('fmore'); if (more) more.onclick = function () { $('flist').insertAdjacentHTML('beforeend', fileItems(p, 12, p.files.length)); more.remove(); };
  draw();
  $('cardx').focus({preventScroll: true});
}
function closeCard() {
  $('card').hidden = true; $('scrim').hidden = true; S.sel = null; draw();
  if (opener && opener.focus) opener.focus({preventScroll: true});
}
$('cardx').onclick = closeCard; $('scrim').onclick = closeCard;

/* ---------- theme ---------- */
function setTheme(rb) {
  document.body.dataset.theme = rb ? 'rb' : 'bw';
  $('theme').setAttribute('aria-checked', rb ? 'true' : 'false');
  $('theme').querySelector('.lbl').textContent = rb ? 'red & black' : 'black & white';
  try { localStorage.setItem('chess-theme', rb ? 'rb' : 'bw'); } catch (e) { /* private mode */ }
}
$('theme').onclick = function () { setTheme(document.body.dataset.theme !== 'rb'); };
try { if (localStorage.getItem('chess-theme') === 'rb') setTheme(true); } catch (e) { /* ignore */ }

/* ---------- start ---------- */
if (window.innerWidth >= 1000) $('how').open = true;
renderPlayers(); renderGames(); renderTable(); renderPieces();
if (D.games.length) loadGame(0); else { compute(0); draw(); }
window.CHESS = {data: D, go: go, loadGame: loadGame, openCard: openCard, state: S};
})();
