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
  box.append(card);
}

async function askPayload(text) {
  const r = await fetch('/api/agent/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message: text }) });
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
