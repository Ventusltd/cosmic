/* GB OS Open Names. Use the shared projection, collision placer and travel LOD. No new renderer. */
(function () {
  'use strict';
  var P = window.PILOT;
  if (!P || !P.addLayer) return;
  var ROOT = 'https://raw.githubusercontent.com/Ventusltd/maps-data/main/data/';
  var manifest = null, next = 0, pending = false, cells = new Map(), wanted = new Set(), active = 0;
  var settlements = null, loadingSettlements = false, retrySettlements = 0, lastPlan = -Infinity, CAP = 16;
  var CREDIT = 'Contains OS data © Crown copyright and database right 2026';
  function read(path) { return fetch(ROOT + path, {credentials:'omit'}).then(function(r){if(!r.ok)throw Error(r.status);return r.json();}); }
  function index(now) {
    if (P.offline || manifest || pending || now < next) return;
    pending = true; next = now + 60000;
    read('manifest.json').then(function(m){
      if(m.schema!==1 || !m.cells || !Array.isArray(m.cells) || !m.settlements) throw Error('schema');
      manifest=m;
    }).catch(function(){}).finally(function(){pending=false;});
  }
  function getSettlements(now) {
    if (settlements || loadingSettlements || now < retrySettlements) return;
    loadingSettlements=true; retrySettlements=now+60000;
    read(manifest.settlements.path).then(function(r){if(!Array.isArray(r))throw Error('rows');settlements=r;})
      .catch(function(){}).finally(function(){loadingSettlements=false;});
  }
  function level(v) {
    if ((P.fast && P.fast()) || (P.boost && P.boost()) || v.cam.speed*3.6>=2000) return 0;
    if (P.hovering && P.hovering() && (!P.travelDetailReady || P.travelDetailReady()) && v.cam.agl<3000) return 2;
    return 1;
  }
  function plan(v,now) {
    if(now-lastPlan<1000) return; lastPlan=now;
    wanted=new Set();
    if(!manifest || level(v)!==2) return;
    var b=v.bbox, lat=v.cam.lat, lon=v.cam.lon;
    var near=manifest.cells.filter(function(c){var q=c.bbox;return q[0]<=b.e&&q[2]>=b.w&&q[1]<=b.n&&q[3]>=b.s;});
    near.sort(function(a,b){function d(c){var q=c.bbox;return Math.hypot((q[0]+q[2])/2-lon,(q[1]+q[3])/2-lat);}return d(a)-d(b);});
    near.slice(0,9).forEach(function(c){wanted.add(c.json.path);});
    cells.forEach(function(c,k){if(!wanted.has(k)&&c.controller)c.controller.abort();});
    wanted.forEach(function(k){
      var old=cells.get(k);if(old){old.used=now;if(!old.rows&&!old.controller&&now>=old.retry)cells.delete(k);else return;}
      if(active>=3)return;
      while(cells.size>=CAP){var drop=Array.from(cells.entries()).filter(function(x){return !wanted.has(x[0])&&!x[1].controller;}).sort(function(a,b){return a[1].used-b[1].used;})[0];if(!drop)return;cells.delete(drop[0]);}
      var c={used:now,controller:new AbortController(),retry:now+60000};cells.set(k,c);active++;
      fetch(ROOT+k,{signal:c.controller.signal,credentials:'omit'}).then(function(r){if(!r.ok)throw Error(r.status);return r.json();})
      .then(function(r){if(!Array.isArray(r))throw Error('rows');if(wanted.has(k))c.rows=r;}).catch(function(){})
      .finally(function(){active--;c.controller=null;});
    });
  }
  function draw(g,v,now){
    if(v.mode!=='map'&&v.mode!=='light')return;
    index(now);if(!manifest)return;
    getSettlements(now);plan(v,now);
    var tier=level(v), rows=settlements||[], b=v.bbox, count=0;
    function add(r){
      if(r[3]>tier||r[1]<b.s||r[1]>b.n||r[2]<b.w||r[2]>b.e)return;
      var p=v.project(r[1],r[2],null);if(!p||p.x<0||p.y<0||p.x>v.w||p.y>v.h)return;
      P.label(r[0],p.x,p.y,{pri:25-r[3]*8,d:p.d,color:'#d6e0e7',key:'os:'+r[4],group:'os-names'});count++;
    }
    // Settlements global index; local street candidates only from intersecting cells.
    rows.forEach(add);
    if(tier===2){wanted.forEach(function(k){var c=cells.get(k);if(c&&c.rows)c.rows.forEach(function(r){if(r[3]===2&&count<300)add(r);});});}
    if(count&&!credited){credited=true;P.credit('os-open-names',manifest.attribution||CREDIT);}
  }
  var credited=false;
  P.on('mode',function(d){if(d.name!=='map'&&d.name!=='light'&&credited){credited=false;P.credit('os-open-names',null);}});
  P.addLayer({id:'os-open-names',title:'GB geographical names',order:62,draw:draw});
  P.mapNames={status:function(){return {manifest:!!manifest,settlements:!!settlements,cache:cells.size,inflight:active};},level:level};
})();
