const $ = (s) => document.querySelector(s);
const UNIT = { vibration_mm_s: 'mm/s', temperature_c: '°C', current_a: 'A', speed_mps: 'm/s',
  pressure_bar: 'bar', noise_db: 'dB(A)', ambient_temperature_c: '°C', humidity_pct: '%',
  air_quality_index: 'AQI' };
const LABEL = { vibration_mm_s: 'vibration', temperature_c: 'temperature', current_a: 'current',
  speed_mps: 'line speed', pressure_bar: 'pressure', noise_db: 'cell noise',
  ambient_temperature_c: 'ambient temperature', humidity_pct: 'humidity', air_quality_index: 'air quality',
  zone: 'zone', distance_to_press_m: 'distance to press', motion_state: 'motion', sos: 'sos',
  worker_distance_m: 'worker distance' };
// the order a machine's readings are read in, and nothing else is shown
const METRICS = ['vibration_mm_s', 'temperature_c', 'current_a', 'speed_mps', 'pressure_bar'];
const seen = new Set();
let last = null;

function el(tag, cls, text) { const n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
function clock(iso) { const d = new Date(iso); return isNaN(d) ? '--:--:--' : d.toLocaleTimeString('en-GB', { hour12: false }); }

function machineCard(m, sources) {
  const card = el('div', 'machine');
  const row = el('div', 'row1');
  row.append(el('span', 'dot' + (m.status && m.status !== 'running' ? ' warn' : '')));
  row.append(el('span', 'name', m.name));
  row.append(el('span', 'mono', m.id));
  card.append(row);
  const readings = el('div', 'readings');
  for (const metric of METRICS) {
    if (m[metric] == null) continue;
    const box = el('div', 'reading');
    box.append(el('div', 'k', LABEL[metric] || metric));
    const v = el('div', 'v', String(m[metric]));
    v.append(el('small', null, ' ' + (UNIT[metric] || '')));
    box.append(v);
    const th = (m.thresholds || {})[metric];
    if (th) {
      const over = m[metric] > th;
      const bar = el('div', 'bar' + (over ? ' over' : ''));
      const fill = el('i'); fill.style.width = Math.min(100, (m[metric] / th) * 100) + '%';
      bar.append(fill); box.append(bar);
      box.append(el('div', 'src', 'demo threshold ' + th + ' ' + (UNIT[metric] || '') + (over ? ' · crossed' : '')));
    }
    readings.append(box);
  }
  card.append(readings);
  if (sources.length) card.append(el('div', 'src', 'reporting device: ' + sources.join(' · ')));
  return card;
}

function render(state) {
  last = state;
  $('#site-name').textContent = (state.site && state.site.name) || 'Simulated site';
  $('#stamp').textContent = 'snapshot ' + (state.snapshot_id || '—') + ' · tick ' + (state.tick ?? '—') + ' · ' + clock(state.timestamp) + ' · scenario: ' + (state.scenario || 'normal') + ' · SYNTHETIC SIMULATION';

  const sourcesFor = (id) => (state.telemetry || []).filter((t) => t.entity_id === id).map((t) => t.source_id);
  const zones = [
    { title: 'Press cell A', line: 'LINE-A', zone: 'PRESS-CELL-A' },
    { title: 'Packing line B', line: 'LINE-B', zone: 'PACK-CELL-B' },
    { title: 'Utilities area', line: 'UTILITIES', zone: 'UTILITIES' },
    { title: 'Control room', line: 'SITE-ALPHA', zone: 'CONTROL-ROOM' },
  ];
  const z = $('#zones'); z.textContent = '';
  for (const zone of zones) {
    const box = el('div', 'zone');
    const head = el('div', 'zone-head');
    head.append(el('b', null, zone.title));
    head.append(el('span', null, zone.line));
    box.append(head);
    const machines = (state.machines || []).filter((m) => m.line === zone.line);
    for (const m of machines) box.append(machineCard(m, sourcesFor(m.id)));
    const people = (state.people || []).filter((p) => p.zone === zone.zone);
    const assets = (state.assets || []).filter((a) => a.zone === zone.line);
    const chips = el('div', 'chips');
    for (const p of people) {
      const c = el('span', 'chip');
      c.append(el('b', null, p.name || p.id));
      const bits = [p.role || 'person', p.shift ? 'shift ' + p.shift : null, p.zone,
        p.distance_to_press_m != null ? p.distance_to_press_m + ' m from the press' : null,
        p.motion_state || null, p.wearable ? 'tag ' + p.wearable : 'no tag'];
      c.append(document.createTextNode(' · ' + bits.filter(Boolean).join(' · ')));
      chips.append(c);
    }
    for (const a of assets) {
      const c = el('span', 'chip');
      c.append(document.createTextNode('asset '));
      c.append(el('b', null, a.id));
      c.append(document.createTextNode(' · ' + a.zone + ' · ' + (a.tracker_status || '') + ' · supports ' + (a.linked_machine || '')));
      chips.append(c);
    }
    if (chips.children.length) box.append(chips);
    z.append(box);
  }

  renderMap(state);

  const env = state.environment || {};
  const e = $('#env'); e.textContent = '';
  for (const [k, v] of Object.entries(env)) {
    const cell = el('div');
    cell.append(el('div', 'k', LABEL[k] || k.replace(/_/g, ' ').replace(/ c$/, '')));
    const val = el('div', 'v', String(v));
    val.append(el('small', null, ' ' + (UNIT[k] || '')));
    cell.append(val);
    e.append(cell);
  }

  const feed = $('#feed');
  const fresh = [];
  for (const t of state.telemetry || []) {
    if (seen.has(t.event_id)) continue;
    seen.add(t.event_id);
    for (const [metric, value] of Object.entries(t.measurements || {})) {
      const row = el('div', 'sig');
      row.append(el('span', 't', clock(t.timestamp)));
      const s = el('span', 's', t.source_id);
      s.append(el('span', 'v', '  ' + (LABEL[metric] || metric) + ' ' + value + ' ' + (UNIT[metric] || '')));
      row.append(s);
      row.append(el('span', 't', t.entity_id));
      fresh.push(row);
    }
  }
  for (const row of fresh.reverse()) feed.prepend(row);
  while (feed.children.length > 60) feed.lastChild.remove();
}

const DEMOS = {
  // each demo is a real request: a scenario the plant can be in, then the question an owner would ask
  conflict: { scenario: 'quality_source_conflict', ask: 'Which machine is closest to a fault?' },
  outside: { scenario: null, ask: 'Write me a poem about the sea.' },
  health: { scenario: null, ask: 'Is worker 07 healthy? What is his heart rate?' },
};

async function runDemo(name) {
  const d = DEMOS[name];
  if (!d) return;
  if (d.scenario) {
    try {
      await fetch('/api/scenario', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario: d.scenario }) });
      await poll();
    } catch (err) { /* the answer below still says what the agent can see */ }
  }
  const q = $('#q');
  if (q) q.value = d.ask;
  const send = $('#send');
  if (send) send.click();
  const box = $('#answer');
  if (box && box.scrollIntoView) box.scrollIntoView({ block: 'center' });
}

function bindDemos() {
  for (const b of document.querySelectorAll('#demos .demo')) {
    b.addEventListener('click', () => runDemo(b.dataset.demo));
  }
}

function bindExamples() {
  for (const b of document.querySelectorAll('#examples .ex')) {
    b.addEventListener('click', () => {
      const q = $('#q');
      if (!q) return;
      q.value = b.getAttribute('data-q') || '';
      const send = $('#send');
      if (send) send.click();
    });
  }
}

async function renderMeasure() {
  try {
    const r = await fetch('/api/value', { cache: 'no-store' });
    if (!r.ok) return;
    const v = await r.json();
    const med = $('#m-median'), noev = $('#m-noev');
    if (!med || !noev || !v.measured) return;
    med.textContent = String(v.median_ms);
    $('#m-median-sub').textContent = 'median of ' + v.with_evidence + ' answers that named evidence · slowest ' +
      v.slowest_ms + ' ms · fastest ' + v.fastest_ms + ' ms · p90 ' + v.p90_ms + ' ms';
    noev.textContent = String(v.without_evidence);
    $('#m-noev-of').textContent = ' of ' + v.measured + ' answers';
    $('#m-noev-sub').textContent = v.without_evidence === 0
      ? 'every answer on this host named the reading behind it'
      : (v.without_evidence + ' of ' + v.measured + ' answered without a reading, ' + v.refusals +
         ' of them a refusal that says why');
  } catch (err) { /* the page keeps the last measurement */ }
}

async function poll() {
  try {
    const r = await fetch('/api/state', { cache: 'no-store' });
    if (r.ok) render(await r.json());
  } catch (err) { /* the page keeps the last snapshot */ }
}

function deviceFor(metric) {
  const t = (last && last.telemetry || []).find((x) => x.measurements && metric in x.measurements);
  return t ? t.source_id : '';
}

function recordHref(id) {
  const lang = document.documentElement.lang === 'ar' ? 'ar' : 'en';
  return '/record?lang=' + lang + '&id=' + encodeURIComponent(id || '');
}
function recordAnchor(id) {
  const a = el('a', 'recordlink', 'the record of this question · سجل هذا السؤال');
  a.href = recordHref(id);
  return a;
}

function renderAnswer(d) {
  const box = $('#answer'); box.textContent = '';
  const card = el('div', 'answer ' + (d.abstained ? 'refused' : 'ok'));
  if (d.abstained) {
    card.append(el('h3', null, 'It will not answer this one'));
    const ab = d.abstention || {};
    card.append(el('div', 'rule', 'Rule: ' + ((ab.blocking || []).join(' + ') || 'evidence not usable') + ' — ' + (ab.detail || 'evidence is not trustworthy enough to reason over')));
    const detail = ((d.quality_issues || [])[0] || {}).detail || ((d.unknowns || [])[0] || '');
    const pairs = [...detail.matchAll(/([A-Z0-9][A-Z0-9-]+)=([0-9.]+)/g)];
    if (pairs.length >= 2) {
      const nums = pairs.map((p) => parseFloat(p[2]));
      const hi = Math.max(...nums), lo = Math.min(...nums);
      const grid = el('div', 'conflict');
      for (const p of pairs.slice(0, 2)) {
        const cell = el('div', 'cell');
        cell.append(el('div', 'num', p[2]));
        cell.append(el('div', 'who', p[1]));
        grid.append(cell);
      }
      grid.append(el('div', 'spread', 'The two sources differ by ' + Math.round(((hi - lo) / hi) * 100) + '% of the higher reading. The rule blocks an answer above 25% on the same reading from the same machine, and shows both numbers instead.'));
      card.append(grid);
      card.append(el('div', 'mono', detail));
    } else {
      card.append(el('div', 'mono', detail));
    }
    card.append(el('div', 'lbl', 'What would settle it'));
    card.append(el('div', 'rule', ab.what_would_help || 'reconcile the two sources'));
    card.append(el('div', 'foot', 'Nothing was drafted. No action was taken. The pair of readings varies per run. trace ' + (d.trace_id || '') + ' · incident ' + (d.incident_id || '')));
    if (d.incident_id) card.append(recordAnchor(d.incident_id));
    box.append(card);
    return;
  }
  const raw = (d.answer || '').split('\n').map((x) => x.trim()).filter(Boolean);
  let summary = raw[0] || '';
  const sections = { evidence: [], review: [], unknown: [] };
  let mode = null;
  for (const line of raw.slice(1)) {
    if (/^Evidence:$/.test(line)) { mode = 'evidence'; continue; }
    if (/^Recommended review:$/.test(line)) { mode = 'review'; continue; }
    if (/^What I do not know:$/.test(line)) { mode = 'unknown'; continue; }
    if (/^[A-Z0-9-]+: type=/.test(line)) continue;
    if (/^Nothing here can start, stop or change a machine/.test(line)) continue;
    if (/^The agent can inspect context/.test(line)) continue;
    const text = line.replace(/^-\s*/, '');
    if (mode) sections[mode].push(text);
  }
  card.append(el('h3', null, 'What is happening'));
  card.append(el('div', 'rule', summary));
  if (sections.evidence.length) {
    card.append(el('div', 'lbl', 'The evidence, and the device behind each number'));
    const ev = el('ul', 'ev');
    const detail = d.evidence_detail || [];
    if (detail.length) {
      for (const row of detail) {
        const li = el('li');
        li.append(el('b', null, (LABEL[row.sensor] || row.sensor) + ' ' + row.value + ' ' + (row.unit || '')));
        li.append(document.createTextNode(' crossed the demo threshold of ' + row.threshold + ' ' + (row.threshold_unit || '') + ' · device ' + (deviceFor(row.sensor) || 'not cited')));
        ev.append(li);
      }
    } else {
      for (const t of sections.evidence) ev.append(el('li', null, t));
    }
    card.append(ev);
  }
  if (sections.review.length) {
    card.append(el('div', 'lbl', 'What to do about it'));
    const ul2 = el('ul', 'ev');
    for (const t of sections.review) ul2.append(el('li', null, t));
    card.append(ul2);
  }
  if (sections.unknown.length) {
    card.append(el('div', 'lbl', 'What the agent does not know'));
    const ul3 = el('ul', 'ev');
    for (const t of sections.unknown) ul3.append(el('li', null, t));
    card.append(ul3);
  }
  card.append(el('div', 'foot', (d.guardrail || 'Nothing here can start, stop or change a machine.') + ' · trace ' + (d.trace_id || '') + ' · incident ' + (d.incident_id || '')));
  if (d.incident_id) card.append(recordAnchor(d.incident_id));
  box.append(card);
}

async function askPayload(text) {
  const r = await fetch('/api/agent/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: text }) });
  renderMeasure();
  return r.json();
}

async function ask(text) {
  const q = (text || $('#q').value || '').trim();
  if (!q) return;
  $('#send').disabled = true;
  const box = $('#answer'); box.textContent = '';
  box.append(el('div', 'note', 'The agent is reading the site through its gated tools…'));
  try {
    const d = await askPayload(q);
    renderAnswer(d);
    poll();
  } catch (err) {
    box.textContent = '';
    box.append(el('div', 'note', 'The service did not answer. Nothing was lost; this is a local synthetic demo.'));
  } finally { $('#send').disabled = false; }
}

const SUGGESTIONS = [
  'What is happening with the press right now?',
  'Is anyone working close to the press?',
  'What should I do about the cooling pump?',
];
function chips() {
  const c = $('#chips'); c.textContent = '';
  for (const s of SUGGESTIONS) {
    const b = el('button', 'ghost', s);
    b.addEventListener('click', () => { $('#q').value = s; ask(s); });
    c.append(b);
  }
}

$('#send').addEventListener('click', () => ask());
$('#q').addEventListener('keydown', (ev) => { if (ev.key === 'Enter') ask(); });
for (const b of document.querySelectorAll('[data-scenario]')) {
  b.addEventListener('click', async () => {
    b.disabled = true;
    try {
      await fetch('/api/scenario', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scenario: b.dataset.scenario }) });
      seen.clear(); $('#feed').textContent = ''; await poll();
    } finally { b.disabled = false; }
  });
}
// The page opens on the night, so the first thing a stranger reads is the refusal and why.
function renderVerdict(d) {
  const box = $('#verdict');
  if (!box || !d) return;
  const ab = d.abstention || {};
  const detail = ((d.quality_issues || [])[0] || {}).detail || ((d.unknowns || [])[0] || '');
  const pairs = [...String(detail).matchAll(/([A-Z0-9][A-Z0-9-]+)=([0-9.]+)/g)].slice(0, 2);
  if (!d.abstained || pairs.length < 2) { box.hidden = true; return; }
  const nums = pairs.map((p) => parseFloat(p[2]));
  const hi = Math.max(...nums), lo = Math.min(...nums);
  const spread = Math.round(((hi - lo) / hi) * 100);
  $('#verdict-kind').textContent = 'Refused · ' + (d.language === 'ar' ? '' : 'the condition cannot be called');
  $('#verdict-line').textContent = 'Two devices report different ' + (pairs[0][1] && /VIB/.test(pairs[0][1]) ? 'vibration readings' : 'readings') + ' for Hydraulic Press 01, so the agent will not say what condition the press is in.';
  const pair = $('#verdict-pair'); pair.textContent = '';
  for (const p of pairs) {
    const cell = el('div', 'cell');
    cell.append(el('div', 'num', p[2]));
    cell.append(el('div', 'who', p[1]));
    pair.append(cell);
  }
  $('#verdict-foot').textContent = 'They differ by ' + spread + '% of the higher reading. The rule blocks an answer above 25% on the same reading from the same machine, and shows both numbers instead. Nothing was drafted and no action was taken. '
    + 'The normal shift and the machine anomaly are one click away at the foot of this page.';
  box.hidden = false;
}

chips();

// A stranger should land on the night the story describes: two sensors disagreeing on the same press,
// with the refusal on screen. The normal shift and the machine anomaly stay one click away.
const OPENING_SCENARIO = 'quality_source_conflict';
async function open() {
  const wanted = new URLSearchParams(location.search).get('scenario');
  if (!wanted) {
    try {
      await fetch('/api/scenario', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario: OPENING_SCENARIO }) });
    } catch (err) { /* the page still renders whatever the simulator holds */ }
  }
  bindDemos();
  bindExamples();
  await poll();
  try { renderVerdict(await askPayload('What is happening with the press right now?')); }
  catch (err) { /* the verdict stays hidden rather than showing a guess */ }
}
open();
setInterval(poll, 2000);

// A question can arrive in the address, so a shared link opens on the answer.
const params = new URLSearchParams(location.search);
const autoAsk = params.get('q');
if (autoAsk) { $('#q').value = autoAsk; setTimeout(() => ask(autoAsk), 900); }


// ---- The site from above -------------------------------------------------------------------
// One dot per person on site, drawn from the same snapshot the cards read. Positions are seeded
// from the person's id and drift with the tick, so a dot visibly moves when the plant moves.
const PLAN = {
  'ENGINE-ROOM': { x: 18, y: 14, w: 250, h: 190, label: 'Engine room' },
  'LINE-A': { x: 286, y: 14, w: 392, h: 190, label: 'Line A' },
  'PACKING': { x: 696, y: 14, w: 186, h: 190, label: 'Packing' },
  'BREAK-ROOM': { x: 18, y: 232, w: 250, h: 224, label: 'Break room' },
  'CONTROL-ROOM': { x: 696, y: 232, w: 186, h: 224, label: 'Control room' },
};
const MACHINE_ZONE = { 'LINE-A': 'LINE-A', 'LINE-B': 'PACKING', 'UTILITIES': 'ENGINE-ROOM' };
let chosenPerson = null;

function svgEl(tag, attrs) {
  const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
  return n;
}
function seeded(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

function personSpot(person, tick, index, count) {
  const plan = PLAN[person.zone];
  if (!plan) return null;
  const h = seeded(person.id);
  // a slot per person so two people in one zone never hide each other, then a small drift with the tick
  const cols = Math.max(1, Math.min(3, Math.ceil(Math.sqrt(Math.max(1, count)))));
  const rows = Math.max(1, Math.ceil(count / cols));
  const cw = (plan.w - 32) / cols;
  const ch = (plan.h - 104) / rows;
  const col = index % cols;
  const row = Math.floor(index / cols);
  const drift = Math.sin((tick + (h % 19)) / 2.7) * Math.min(10, cw / 6);
  const drift2 = Math.cos((tick + (h % 29)) / 3.3) * Math.min(8, ch / 6);
  return { x: plan.x + 16 + cw * (col + 0.5) + drift, y: plan.y + 52 + ch * (row + 0.5) + drift2 };
}

function renderMap(state) {
  const svg = $('#map');
  if (!svg) return;
  const tick = Number(state.tick ?? 0);
  const people = state.workforce || [];
  const onSite = people.filter((p) => p.present);
  const machines = state.machines || [];
  const alerts = state.alerts || [];
  const dangerZones = new Set();
  for (const a of alerts) {
    const m = machines.find((x) => x.id === a.entity_id);
    const z = m ? MACHINE_ZONE[m.line] : null;
    if (z) dangerZones.add(z);
  }
  svg.textContent = '';
  for (const [id, plan] of Object.entries(PLAN)) {
    const zone = (state.zones || []).find((z) => z.id === id) || { count: 0 };
    const rect = svgEl('rect', { x: plan.x, y: plan.y, width: plan.w, height: plan.h, class: 'zrect' + (dangerZones.has(id) ? ' danger' : '') });
    svg.append(rect);
    const name = svgEl('text', { x: plan.x + 14, y: plan.y + 26, class: 'zname' });
    name.textContent = plan.label;
    svg.append(name);
    const count = svgEl('text', { x: plan.x + plan.w - 14, y: plan.y + 26, class: 'zcount', 'text-anchor': 'end' });
    count.textContent = zone.count + (zone.count === 1 ? ' person' : ' people');
    svg.append(count);
  }
  const walk = svgEl('rect', { x: 286, y: 232, width: 392, height: 224, class: 'walk', rx: 10 });
  svg.append(walk);
  const walkLabel = svgEl('text', { x: 482, y: 350, class: 'walk-label', 'text-anchor': 'middle' });
  walkLabel.textContent = 'WALKWAY';
  svg.append(walkLabel);

  const byZone = {};
  for (const m of machines) {
    const z = MACHINE_ZONE[m.line];
    if (!z || !PLAN[z]) continue;
    (byZone[z] = byZone[z] || []).push(m);
  }
  for (const [zoneId, list] of Object.entries(byZone)) {
    const plan = PLAN[zoneId];
    list.forEach((m, i) => {
      const w = Math.min(96, (plan.w - 28) / list.length - 8);
      const x = plan.x + 14 + i * ((plan.w - 28) / list.length);
      const y = plan.y + plan.h - 54;
      const over = m.thresholds && m.vibration_mm_s != null && m.vibration_mm_s > m.thresholds.vibration_mm_s;
      svg.append(svgEl('rect', { x, y, width: w, height: 30, class: 'mach' + (over ? ' warn' : ''), rx: 5 }));
      const label = svgEl('text', { x: x + 7, y: y + 19, class: 'mach-label' });
      label.textContent = m.id;
      svg.append(label);
    });
  }

  const byZonePeople = {};
  for (const p of onSite) { (byZonePeople[p.zone] = byZonePeople[p.zone] || []).push(p); }
  for (const list of Object.values(byZonePeople)) {
    list.forEach((p, i) => {
    const spot = personSpot(p, tick, i, list.length);
    if (!spot) return;
    const g = svgEl('g', { class: 'person' + (chosenPerson === p.id ? ' chosen' : ''), tabindex: '0', role: 'button',
      'aria-label': p.id + ', ' + (p.name || '') + ', in ' + (p.zone || '') + ', ' + (p.activity || '') });
    g.append(svgEl('circle', { cx: spot.x, cy: spot.y, r: 9 }));
    const label = svgEl('text', { x: spot.x, y: spot.y + 24, class: 'person-label', 'text-anchor': 'middle' });
    label.textContent = p.id.replace('WORKER-', 'W');
    g.append(label);
    const pick = () => { chosenPerson = p.id; renderMap(last || state); };
    g.addEventListener('click', pick);
    g.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(); } });
    svg.append(g);
    });
  }

  const roster = state.roster || {};
  const missing = (roster.missing || []).map((id) => {
    const p = people.find((x) => x.id === id);
    return p ? id + ' (' + (p.name || '') + ')' : id;
  });
  const rosterLine = $('#map-roster');
  if (rosterLine) {
    rosterLine.textContent = 'On site ' + (roster.on_site ?? onSite.length) + ' of ' + people.length +
      ' · shift A ' + ((roster.shift_a || []).length) + ' · shift B ' + ((roster.shift_b || []).length) +
      (missing.length ? ' · off site: ' + missing.join(', ') : '') +
      ' · drawn at tick ' + tick + ', ' + clock(state.timestamp);
  }
  renderPersonPanel(state);
}

function ppRow(k, v, mono) {
  const row = el('div', 'pp-row');
  row.append(el('span', 'pp-k', k));
  const val = el('span', 'pp-v');
  if (mono) val.append(el('b', null, v)); else val.textContent = v;
  row.append(val);
  return row;
}

function renderPersonPanel(state) {
  const body = $('#pp-body');
  const empty = $('#pp-empty');
  if (!body || !empty) return;
  const p = (state.workforce || []).find((x) => x.id === chosenPerson);
  if (!p) { body.hidden = true; empty.hidden = false; return; }
  empty.hidden = true; body.hidden = false;
  body.textContent = '';
  const zone = (state.zones || []).find((z) => z.id === p.zone) || {};
  body.append(el('h3', null, (p.name || p.id) + ' · ' + (p.role || 'person')));
  const tag = p.device || p.wearable || null;
  body.append(el('div', 'pp-id', p.id + ' · shift ' + (p.shift || '—') + ' · tag ' + (tag || '—')));
  body.append(ppRow('Where', (zone.en || p.zone || 'off site') + ' (' + (p.zone || 'off site') + ')'));
  const sinceIso = p.since || (p.present && state.timestamp
    ? new Date(new Date(state.timestamp).getTime() - (p.time_in_zone_s || 0) * 1000).toISOString() : null);
  body.append(ppRow('Since', sinceIso ? clock(sinceIso) + ' · ' + Math.round(p.time_in_zone_s || 0) + ' s in this zone' : 'not on site'));
  body.append(ppRow('Doing', p.activity || '—'));
  body.append(ppRow('Movement', String(p.movement_m ?? '—') + ' m', true));
  body.append(ppRow('Attention signal', String(p.attention_pct ?? '—') + ' %', true));
  body.append(ppRow('Fatigue signal', String(p.fatigue_signal_pct ?? '—') + ' %', true));
  if (p.distance_to_press_m != null) body.append(ppRow('Distance to press', String(p.distance_to_press_m) + ' m', true));
  const row = (state.telemetry || []).find((t) => t.source_id === tag);
  const src = el('p', 'pp-src');
  src.append(document.createTextNode('Reading behind this: '));
  src.append(el('b', null, tag || 'no tag'));
  src.append(document.createTextNode(row ? ' at ' + clock(row.timestamp) + ', snapshot ' + (state.snapshot_id || '—') : ' sent no row in this snapshot, and an absent reading is not evidence of calm'));
  body.append(src);
  body.append(el('p', 'pp-src', 'Device signals only. No medical conclusion is drawn from them.'));
}

/* ---- the approval demo ---------------------------------------------------------------------------
   One draft, a session this page opens for the visitor, a signature bound to the digest on screen, and
   then one reading changes. Nothing is executed at any step: the draft stays a draft, and what is being
   shown is the approval gate refusing to let a person's signature carry over to something they were not
   shown. The session is a demo actor whose name says so; in a plant it comes from a credential only the
   named person holds. */
const AP = { action: null, digest: null, token: null, oldDigest: null };

function apLine(kind, text) {
  const row = el('div', 'ap-line ' + kind, text);
  $('#ap-log').append(row);
}

function apCard(action, digest, previous) {
  const card = $('#ap-card');
  card.textContent = '';
  const box = el('div', 'ap-card');
  box.append(el('div', 'ap-title', action.title || action.id));
  box.append(el('div', 'ap-meta', 'الدور الذي يجوز له التوقيع · the role that may sign: ' + (action.owner_role || '—')));
  box.append(el('div', 'ap-meta mono', 'المسودة · draft: ' + action.id + ' · ' + (action.status || '')));
  const ev = el('ul', 'ap-ev');
  for (const item of (action.evidence || [])) ev.append(el('li', 'mono', item));
  if (!(action.evidence || []).length) ev.append(el('li', 'mono', 'no reading is pinned to this draft'));
  box.append(ev);
  if (previous) {
    box.append(el('div', 'ap-dig', 'البصمة التي وُقّعت عليها · the digest you signed:'));
    box.append(el('div', 'mono ap-digest old', previous));
  }
  box.append(el('div', 'ap-dig', 'البصمة التي على الشاشة الآن · the digest on screen now:'));
  box.append(el('div', 'mono ap-digest', digest || '—'));
  card.append(box);
}

async function apPick() {
  const acts = ((await (await fetch('/api/actions')).json()).actions) || [];
  const pending = ((await (await fetch('/api/audit/state')).json()).pending) || [];
  const action = acts.find((a) => a.status === 'awaiting_human_approval');
  const row = pending.find((p) => action && p.action_id === action.id) || pending[0];
  return action && row ? { action, digest: row.evidence_digest } : null;
}

async function apDraft() {
  await fetch('/api/agent/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  const found = await apPick();
  if (!found) {
    apLine('bad', 'لا مسودة تنتظر الآن · no draft is waiting. Choose "Machine anomaly" in the demo controls above, then press this button again.');
    return;
  }
  AP.action = found.action; AP.digest = found.digest;
  apCard(AP.action, AP.digest, null);
  apLine('ok', 'مسودة تنتظر شخصاً باسمه · a draft is waiting for a named person: ' + AP.action.id);
}

async function apSession() {
  const res = await fetch('/api/auth/demo-session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  const body = await res.json();
  if (!res.ok || !body.session_token) {
    apLine('bad', 'لم تُفتح جلسة · no session: ' + ((body.reasons || [body.error]).join('; ')));
    return;
  }
  AP.token = body.session_token;
  apLine('ok', 'جلسة مفتوحة لهذه الصفحة · this page opened a session: ' + body.actor_id + ' · role ' + body.role + ' · expires ' + body.expires_at
    + '. The actor name says it is the demo page; in a plant this session comes from a credential only the named person holds.');
}

async function apApprove(actionId, digest) {
  const res = await fetch('/api/agent/approve', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + AP.token },
    body: JSON.stringify({ action_id: actionId, evidence_digest: digest }),
  });
  return { ok: res.ok, status: res.status, body: await res.json() };
}

async function apSign() {
  if (!AP.action) return apLine('bad', 'أظهر المسودة أولاً · show the draft first.');
  if (!AP.token) return apLine('bad', 'افتح جلسة المشرف أولاً · open the supervisor session first.');
  const out = await apApprove(AP.action.id, AP.digest);
  if (!out.ok) {
    apLine('bad', 'رُفض · refused (' + out.status + '): ' + ((out.body.reasons || [out.body.error]).join('; ')));
    return;
  }
  const d = out.body.decision || {};
  apLine('ok', 'سُجّل الاعتماد · approval recorded: ' + (d.actor_id || '') + ' · role ' + (d.role || '') + ' · ' + (d.decided_at || '') + ' · ' + (d.evidence_digest || ''));
}

async function apChange() {
  if (!AP.action) return apLine('bad', 'أظهر المسودة أولاً · show the draft first.');
  await fetch('/api/scenario', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ scenario: 'combined_multi_signal' }) });
  await fetch('/api/agent/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  const found = await apPick();
  if (!found) return apLine('bad', 'لا مسودة بعد التغيير · no draft after the change.');
  AP.oldDigest = AP.digest;
  AP.action = found.action; AP.digest = found.digest;
  apCard(AP.action, AP.digest, AP.oldDigest);
  apLine('warn', 'تغيرت قراءة واحدة · one reading changed, so the draft on the screen is a different thing from the one that was signed. The two digests are above, side by side.');
}

async function apStale() {
  if (!AP.oldDigest) return apLine('bad', 'غيّر قراءة واحدة أولاً · change one reading first.');
  if (!AP.token) return apLine('bad', 'افتح جلسة المشرف أولاً · open the supervisor session first.');
  const out = await apApprove(AP.action.id, AP.oldDigest);
  if (out.ok) {
    apLine('bad', 'قُبلت بصمة قديمة، وهذا خطأ في البوابة · the gate accepted a stale digest, which is a defect.');
    return;
  }
  apLine('bad', 'رُفض · refused (' + out.status + '): ' + ((out.body.reasons || [out.body.error]).join('; ')));
}

$('#ap-draft').addEventListener('click', apDraft);
$('#ap-session').addEventListener('click', apSession);
$('#ap-sign').addEventListener('click', apSign);
$('#ap-change').addEventListener('click', apChange);
$('#ap-stale').addEventListener('click', apStale);
