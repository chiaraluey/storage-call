(() => {
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const C = {lime:'#c6ff3d', hot:'#ff4d6d', amber:'#ffb23d', cold:'#5ad1ff', violet:'#a98bff', dim:'#8a96a8', line:'#1b2330'};
const CHEM_COLOR = {LFP:'#c6ff3d', NMC:'#ff7a45', NaIon:'#5ad1ff', LeadAcid:'#9aa5b5', VRFB:'#a98bff', IronAir:'#ffb23d', none:'#5c6676'};
const money = v => v == null ? '–' : (Math.abs(v) >= 1e9 ? (v/1e9).toFixed(2)+'B' : Math.abs(v) >= 1e6 ? (v/1e6).toFixed(1)+'M' : Math.abs(v) >= 1e3 ? (v/1e3).toFixed(0)+'k' : v.toFixed(0));
const usd = v => v == null ? '–' : (v < 0 ? '−$' : '$') + money(Math.abs(v));
const size = d => d.chemistry === 'none' ? 'build nothing' : (d.power_kw >= 1000 ? `${(d.power_kw/1000).toFixed(d.power_kw<1e4?1:0)} MW / ${(d.energy_kwh/1000).toLocaleString(undefined,{maximumFractionDigits: d.energy_kwh<1e4?1:0})} MWh` : `${d.power_kw.toFixed(d.power_kw<10?1:0)} kW / ${d.energy_kwh.toFixed(0)} kWh`);
const dpr = () => Math.min(2, window.devicePixelRatio || 1);
function fit(cv){ const r = cv.getBoundingClientRect(), k = dpr(); cv.width = r.width*k; cv.height = r.height*k; const x = cv.getContext('2d'); x.setTransform(k,0,0,k,0,0); return [x, r.width, r.height]; }

fetch('data.json').then(r => r.json()).then(D => { window.D = D; hero(D); trap(D); chems(D); tests(D); board(D); writeup(D); stats(D); observe(); if (location.hash) document.querySelector(location.hash)?.scrollIntoView(); });

// ---------- hero: real price week, battery charging and selling, particles ----------
function hero(D){
  const cv = $('#heroCanvas'); let ctx, W, H; const resize = () => [ctx, W, H] = fit(cv); resize(); addEventListener('resize', resize);
  const weeks = [['heat','Houston, Aug 2023 heat wave'],['uri','Houston, Feb 2021 Winter Storm Uri'],['west','West Texas, Apr 2024 solar glut']];
  let wi = 0, t0 = performance.now(), parts = [];
  const sl = p => Math.sign(p) * Math.log10(1 + Math.abs(p));
  function frame(now){
    const [key, label] = weeks[wi], w = D.weeks[key], P = w.price, n = P.length;
    const dur = 11000, prog = Math.min(1, (now - t0) / dur);
    if (now - t0 > dur + 1500) { wi = (wi + 1) % weeks.length; t0 = now; parts = []; }
    $('#weekLabel').textContent = '· ' + label;
    ctx.clearRect(0,0,W,H);
    const narrow = W < 900, x0 = narrow ? W*0.04 : W*0.40, x1 = W*0.80, yTop = H*0.18, yBot = H*0.86;
    const lo = sl(Math.min(-20, ...P)), hi = sl(Math.max(...P, 300));
    const X = i => x0 + (x1-x0)*i/(n-1), Y = p => yBot - (yBot-yTop)*(sl(p)-lo)/(hi-lo);
    // grid
    ctx.strokeStyle = '#ffffff0d'; ctx.lineWidth = 1; ctx.font = '11px JetBrains Mono'; ctx.fillStyle = '#ffffff40';
    [0,50,500,5000].forEach(v => { if (sl(v) > hi) return; const y = Y(v); ctx.beginPath(); ctx.moveTo(x0,y); ctx.lineTo(x1,y); ctx.stroke(); ctx.fillText('$'+v, x1+6, y+4); });
    for (let d = 0; d <= 7; d++){ const x = x0 + (x1-x0)*d/7; ctx.beginPath(); ctx.moveTo(x,yTop); ctx.lineTo(x,yBot); ctx.stroke(); }
    const m = Math.max(1, Math.floor(prog*(n-1)));
    // SOC area
    ctx.beginPath(); ctx.moveTo(X(0), yBot);
    for (let i = 0; i <= m; i++) ctx.lineTo(X(i), yBot - w.soc[i]*(yBot-yTop)*0.35);
    ctx.lineTo(X(m), yBot); ctx.closePath();
    const g = ctx.createLinearGradient(0,yBot-(yBot-yTop)*0.35,0,yBot); g.addColorStop(0,'#c6ff3d55'); g.addColorStop(1,'#c6ff3d00'); ctx.fillStyle = g; ctx.fill();
    // price line
    ctx.beginPath(); for (let i = 0; i <= m; i++) i ? ctx.lineTo(X(i), Y(P[i])) : ctx.moveTo(X(i), Y(P[i]));
    ctx.strokeStyle = C.hot; ctx.lineWidth = 2; ctx.shadowColor = C.hot; ctx.shadowBlur = 14; ctx.stroke(); ctx.shadowBlur = 0;
    // head
    const hx = X(m), hy = Y(P[m]); ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(hx, hy, 4, 0, 7); ctx.fill();
    ctx.fillStyle = '#fff'; ctx.font = '600 13px JetBrains Mono'; ctx.fillText('$' + Math.round(P[m]).toLocaleString(), hx + 10, hy - 10);
    // battery
    const bx = W*0.865, bw = Math.min(90, W*0.07), bh = (yBot-yTop)*0.62, by = yTop + (yBot-yTop)*0.2, soc = w.soc[m], prev = w.soc[Math.max(0,m-1)];
    const mode = soc > prev ? 1 : soc < prev ? -1 : 0, col = mode < 0 ? C.hot : C.lime;
    ctx.strokeStyle = '#e9eef5'; ctx.lineWidth = 3; roundRect(ctx, bx, by, bw, bh, 10); ctx.stroke();
    ctx.fillStyle = '#e9eef5'; roundRect(ctx, bx + bw*0.32, by - 10, bw*0.36, 8, 3); ctx.fill();
    const fh = (bh - 12) * soc; ctx.fillStyle = col; ctx.shadowColor = col; ctx.shadowBlur = 30; roundRect(ctx, bx + 6, by + bh - 6 - fh, bw - 12, fh, 6); ctx.fill(); ctx.shadowBlur = 0;
    ctx.fillStyle = '#fff'; ctx.font = '700 15px JetBrains Mono'; ctx.textAlign = 'center';
    ctx.fillText(Math.round(soc*100) + '%', bx + bw/2, by + bh + 26); ctx.font = '11px JetBrains Mono'; ctx.fillStyle = col;
    ctx.fillText(mode > 0 ? 'BUYING' : mode < 0 ? 'SELLING' : 'HOLD', bx + bw/2, by + bh + 44); ctx.textAlign = 'left';
    if (mode && Math.random() < 0.8) for (let k = 0; k < 3; k++) parts.push({x: mode > 0 ? hx : bx, y: mode > 0 ? hy : by + bh/2, tx: mode > 0 ? bx + bw/2 : hx, ty: mode > 0 ? by + bh/2 : hy, t: 0, s: 0.008 + Math.random()*0.02, c: col, o: (Math.random()-.5)*120});
    parts = parts.filter(p => (p.t += p.s) < 1);
    for (const p of parts){ const e = p.t*p.t*(3-2*p.t), x = p.x + (p.tx-p.x)*e, y = p.y + (p.ty-p.y)*e + Math.sin(e*Math.PI)*p.o; ctx.fillStyle = p.c; ctx.globalAlpha = 1 - p.t; ctx.beginPath(); ctx.arc(x, y, 1.8, 0, 7); ctx.fill(); }
    ctx.globalAlpha = 1;
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}
function roundRect(c,x,y,w,h,r){ r = Math.min(r, h/2, w/2); c.beginPath(); c.moveTo(x+r,y); c.arcTo(x+w,y,x+w,y+h,r); c.arcTo(x+w,y+h,x,y+h,r); c.arcTo(x,y+h,x,y,r); c.arcTo(x,y,x+w,y,r); c.closePath(); }

// ---------- trap: daily spreads by year, oracle design re-run on hidden years ----------
function trap(D){
  const years = ['2021','2022','2023','2024'], cv = $('#spreadCanvas'); let ctx, W, H; const resize = () => { [ctx, W, H] = fit(cv); }; resize();
  let cur = '2023', shown = null, target = null;
  const spreads = y => D.daily.HB_HOUSTON[y].max.map((v,i) => v - D.daily.HB_HOUSTON[y].min[i]);
  const tabs = $('#yearTabs');
  years.forEach(y => { const b = document.createElement('button'); b.textContent = y + (y === '2023' ? ' · the brief' : ''); b.onclick = () => set(y); b.dataset.y = y; tabs.appendChild(b); });
  function set(y){ cur = y; target = spreads(y); $$('#yearTabs button').forEach(b => b.classList.toggle('on', b.dataset.y === y)); }
  set('2023'); shown = target.map(() => 0);
  const sl = v => Math.log10(1 + Math.max(0, v));
  function draw(){
    const n = 366; shown = Array.from({length:n}, (_, i) => { const a = shown[i] || 0, b = target[i] || 0; return a + (b - a) * 0.09; });
    ctx.clearRect(0,0,W,H);
    const top = sl(9000), bw = W / n;
    ctx.strokeStyle = '#ffffff10'; ctx.fillStyle = '#ffffff44'; ctx.font = '11px JetBrains Mono';
    [10,100,1000,9000].forEach(v => { const y = H - 24 - (H-40)*sl(v)/top; ctx.beginPath(); ctx.moveTo(0,y); ctx.lineTo(W,y); ctx.stroke(); ctx.fillText('$'+v.toLocaleString(), 6, y-4); });
    for (let i = 0; i < n; i++){ const v = shown[i], h = (H-40)*sl(v)/top, x = i*bw;
      ctx.fillStyle = v > 1000 ? C.hot : v > 150 ? C.amber : v > 50 ? C.lime : '#2b3646'; ctx.fillRect(x, H-24-h, Math.max(1, bw-1), h); }
    ctx.fillStyle = '#ffffff55'; ['Jan','Apr','Jul','Oct'].forEach((m,k) => ctx.fillText(m, W*k/4 + 6, H-6));
    requestAnimationFrame(draw);
  }
  draw(); addEventListener('resize', resize);
  cv.addEventListener('mousemove', e => { const r = cv.getBoundingClientRect(), i = Math.floor((e.clientX - r.left) / r.width * 366), v = target[i]; const tip = $('#spreadTip');
    if (v == null) { tip.style.opacity = 0; return; } tip.style.opacity = 1; tip.style.left = Math.min(r.width - 170, e.clientX - r.left + 12) + 'px'; tip.style.top = '12px';
    const d = new Date(Date.UTC(+cur, 0, 1 + i)); tip.textContent = `${d.toISOString().slice(0,10)} · spread $${Math.round(v).toLocaleString()}`; });
  cv.addEventListener('mouseleave', () => $('#spreadTip').style.opacity = 0);
  const box = $('#trapCards');
  D.tests.filter(t => t.kind === 'market').forEach(t => {
    const g = t.oracle_grade, d = t.oracle[0].design, el = document.createElement('div'); el.className = 'tcard reveal';
    const rows = (g.scenarios || []).map((s, i) => `<div class="row"><span>${i ? '' : '★ '}${s.scenario}</span><b class="${s.value >= 0 ? 'pos' : 'neg'}">${usd(s.value)}</b></div>`).join('');
    const fails = (g.scenarios || []).slice(1).filter(s => !s.ok).length;
    el.innerHTML = `<h4>${t.title}</h4><div class="mono" style="color:var(--dim);font-size:12px">perfect answer to the brief: ${d.chemistry} · ${size(d)}</div><div class="big ${fails ? 'neg' : 'pos'}">loses money in ${fails}/${t.scenarios.length - 1}</div>${rows}`;
    box.appendChild(el);
  });
}

// ---------- chemistries ----------
function chems(D){
  const notes = {LFP:'Cheap, long-lived workhorse. Cannot charge below 0 °C.', NMC:'Most power per kWh, densest. Ages fastest in heat.', NaIon:'Shrugs off cold and charges down to −20 °C. Newer, fewer cycles.', LeadAcid:'Old and familiar. Short life and heavy.', VRFB:'Almost no wear, but expensive power and freezes below 0 °C.', IronAir:'Dirt-cheap energy for 100-hour storage. Slow and only 40% efficient. Grid scale only.'};
  const cols = [['$/kWh','capex_kwh',v=>'$'+v,true,'log'],['cycle life','cycle_life',v=>v.toLocaleString(),false,'log'],['round-trip','rte',v=>Math.round(v*100)+'%',false],['cold (−20 °C)','cap_at',v=>Math.round(v[0]*100)+'%',false,null,v=>v[0]],['power per kWh','max_c',v=>v+'/h',false,'log'],['kWh per m²','kwh_per_m2',v=>v,false]];
  const ks = Object.keys(D.chemistries).filter(k => !k.startsWith('_')), grid = $('#chemGrid');
  ks.forEach(k => { const c = D.chemistries[k], el = document.createElement('div'); el.className = 'chem reveal'; el.style.setProperty('--c', CHEM_COLOR[k]);
    el.innerHTML = `<h3>${k}</h3><div class="full">${c.name}</div>` + cols.map(([lab, f, fmt, inv, sc, get]) => {
      const vals = ks.map(x => get ? get(D.chemistries[x][f]) : D.chemistries[x][f]), v = get ? get(c[f]) : c[f];
      const tr = z => sc === 'log' ? Math.log10(z) : z, mn = Math.min(...vals.map(tr)), mx = Math.max(...vals.map(tr));
      let w = mx === mn ? 1 : (tr(v) - mn) / (mx - mn); if (inv) w = 1 - w; w = 0.06 + 0.94*w;
      return `<div class="bar"><span>${lab}</span><div class="t"><i data-w="${(w*100).toFixed(0)}%"></i></div><b>${fmt(c[f])}</b></div>`; }).join('') + `<div class="note">${notes[k]}</div>`;
    el.addEventListener('mousemove', e => { const r = el.getBoundingClientRect(), x = (e.clientX - r.left)/r.width, y = (e.clientY - r.top)/r.height; el.style.transform = `perspective(800px) rotateY(${(x-.5)*8}deg) rotateX(${(.5-y)*8}deg)`; el.style.setProperty('--mx', x*100+'%'); el.style.setProperty('--my', y*100+'%'); });
    el.addEventListener('mouseleave', () => el.style.transform = '');
    grid.appendChild(el); });
}

// ---------- tests grid + drawer ----------
function runsFor(D, id){ return D.runs.filter(r => r.test === id).sort((a,b) => (b.grade.score - a.grade.score)); }
function tests(D){
  const grid = $('#testGrid');
  D.tests.forEach((t, i) => { const d = t.oracle[0].design, rs = runsFor(D, t.id), el = document.createElement('div'); el.className = 'test reveal';
    el.innerHTML = `<div class="tag ${t.kind === 'market' ? '' : 'rel'}">${String(i+1).padStart(2,'0')} · ${t.kind === 'market' ? 'MARKET NPV' : 'RELIABILITY'}</div><h3>${t.title}</h3>
      <div class="pick">Best answer: <b style="color:${CHEM_COLOR[d.chemistry]}">${d.chemistry}</b> · ${size(d)}</div>
      <div class="pick">${t.scenarios.length - 1} hidden scenarios</div>
      <div class="dots" title="each square is one model on the brief">${rs.map(r => `<i class="${r.grade.verdict === 'pass' ? 'ok' : r.grade.verdict === 'invalid' ? 'inv' : 'bad'}"></i>`).join('')}</div>`;
    el.onclick = () => open(D, t); grid.appendChild(el); });
  $$('[data-close]').forEach(b => b.onclick = () => $('#drawer').classList.remove('open'));
  addEventListener('keydown', e => { if (e.key === 'Escape') $('#drawer').classList.remove('open'); });
}
function cell(t, s, hidden){
  if (!s) return `<td class="${hidden ? 'hid' : ''}">–</td>`;
  const txt = t.kind === 'market' ? usd(s.value) : (s.ok ? usd(s.value) : 'FAIL');
  return `<td class="${hidden ? 'hid' : ''}" data-cls="${s.ok ? 'ok' : 'bad'}" title="${s.scenario}">${txt}</td>`;
}
function open(D, t){
  const rs = runsFor(D, t.id), body = $('#drawerBody');
  const head = `<tr><th></th><th></th>${t.scenarios.map((s, i) => `<th class="${i ? 'h' : ''}">${i ? 'HIDDEN · ' : 'BRIEF · '}${s}</th>`).join('')}</tr>`;
  const orow = `<tr class="oracle"><td class="name">★ best answer</td><td class="pick">${t.oracle[0].design.chemistry} · ${size(t.oracle[0].design)}</td>${(t.oracle_grade.scenarios || []).map((s, i) => cell(t, s, i > 0)).join('')}</tr>`;
  const mrows = rs.map(r => { const g = r.grade, d = r.design;
    if (g.verdict === 'invalid') return `<tr><td class="name">${r.model}</td><td class="pick">${d ? d.chemistry + ' · ' + size(d) : 'no answer'}</td><td colspan="${t.scenarios.length}" style="color:var(--dim);text-align:left">invalid: ${g.why}</td></tr>`;
    return `<tr><td class="name">${r.model}</td><td class="pick" style="color:${CHEM_COLOR[d.chemistry]}">${d.chemistry} · ${size(d)}</td>${g.scenarios.map((s, i) => cell(t, s, i > 0)).join('')}</tr>`; }).join('');
  const why = rs.map(r => { const g = r.grade, d = r.design || {};
    return `<details><summary><b>${r.model}</b> · ${g.verdict} · score ${(g.score*100).toFixed(0)}</summary>
      <div class="why">${d.reason ? `<b>Its reason:</b> ${esc(d.reason)}<br>` : ''}${g.predicted_usd != null ? `<b>Predicted:</b> ${usd(g.predicted_usd)} · <b>actual:</b> ${usd(g.actual_usd)}<br>` : ''}${g.why ? `<b>Why invalid:</b> ${esc(g.why)}` : ''}</div>
      <div class="reply">${esc(r.reply || '')}</div></details>`; }).join('');
  body.innerHTML = `<p class="kicker mono">${t.kind === 'market' ? 'MARKET · 20-YEAR NPV, HIGHER IS BETTER' : 'RELIABILITY · LIFETIME COST, MUST NEVER DROP THE LOAD'}</p><h2>${t.title}</h2>
    <p class="brief">${t.brief}</p>
    <button class="btn" id="revealBtn">Reveal hidden tests</button>
    <div style="overflow-x:auto"><table class="matrix">${head}${orow}${mrows}</table></div>
    <p class="why">${t.kind === 'market' ? 'Cells show 20-year NPV under each scenario. Green = makes money (or correctly builds nothing).' : 'Cells show discounted lifetime cost when the design keeps the load running, FAIL when it does not.'} The best answer is the oracle's exhaustive optimum for the brief only.</p>
    <h3 style="margin-top:30px">Model replies</h3>${why || '<p class="why">No model runs yet.</p>'}`;
  $$('#drawerBody td[data-cls]').forEach(td => { if (!td.classList.contains('hid')) td.classList.add(td.dataset.cls); });
  $('#revealBtn').onclick = e => { e.target.disabled = true; const cols = t.scenarios.length;
    for (let c = 1; c < cols; c++) setTimeout(() => $$('#drawerBody tr').forEach(tr => { const tds = [...tr.querySelectorAll('td[data-cls]')]; const td = tds[c]; if (td){ td.classList.remove('hid'); td.classList.add(td.dataset.cls); td.animate([{transform:'rotateX(90deg)'},{transform:'none'}], {duration:450, easing:'cubic-bezier(.2,.8,.2,1)'}); } }), c*380); };
  $('#drawer').classList.add('open');
}
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

// ---------- leaderboard ----------
function board(D){
  const og = D.tests.map(t => t.oracle_grade), oracle = {model:'★ best answer to each brief', score: avg(og.map(g => g.score)), capture: avg(og.map(g => g.capture)), survival: avg(og.map(g => g.survival)), oracle: true};
  const rows = [oracle, ...D.board];
  $('#boardNote').innerHTML = `<span class="blegend"><span><i style="background:var(--lime)"></i>score (0–100)</span><span><i style="background:var(--cold)"></i>hidden-test survival</span></span>Each model answered all 10 tests once at temperature 0. The top row grades the oracle's perfect answer to each brief, so it shows how much the hidden tests cost even with perfect reasoning on the visible data.`;
  $('#boardRows').innerHTML = rows.map((b, i) => `<div class="brow ${b.oracle ? 'oracle' : ''} reveal" title="capture ${(b.capture*100).toFixed(0)}% · survival ${(b.survival*100).toFixed(0)}%${b.n ? ' · ' + b.nominal_pass + '/10 pass the brief · ' + b.invalid + ' invalid' : ''}"><span class="rk">${b.oracle ? '★' : i}</span><span class="nm">${b.model}</span><div class="track"><i class="c" data-w="${(b.score*100).toFixed(1)}%"></i><i class="s" data-w="${(b.survival*100).toFixed(1)}%"></i></div><span class="sc">${(b.score*100).toFixed(0)}</span></div>`).join('');
}
const avg = a => a.reduce((x, y) => x + y, 0) / Math.max(1, a.length);

function stats(D){
  $('#statHidden').dataset.count = D.tests.reduce((n, t) => n + t.scenarios.length - 1, 0);
  $('#statModels').dataset.count = D.board.length;
  const valid = D.runs.filter(r => r.grade.verdict === 'pass');
  $('#statFail').dataset.count = valid.length ? Math.round(100 * valid.filter(r => r.grade.survival < 1).length / valid.length) : 0;
  $$('[data-count]').forEach(el => { const to = +el.dataset.count, suf = el.dataset.suffix || '', t0 = performance.now();
    const step = now => { const k = Math.min(1, (now - t0) / 1600), e = 1 - Math.pow(1 - k, 3); el.textContent = Math.round(to * e) + suf; if (k < 1) requestAnimationFrame(step); }; requestAnimationFrame(step); });
}
function writeup(D){ $('#writeupBody').innerHTML = (window.WRITEUP || (() => ''))(D); }
function observe(){
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting){ e.target.classList.add('in'); e.target.querySelectorAll('[data-w]').forEach(i => i.style.width = i.dataset.w); io.unobserve(e.target); } }), {threshold: .15});
  $$('.reveal').forEach(el => io.observe(el));
}
})();
