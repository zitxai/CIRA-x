const $ = (id) => document.getElementById(id);
let latestState = null;
let latestReport = null;
let currentView = 'overview';

function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function when(ts){try{return new Date(ts).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'});}catch{return 'now';}}
async function api(path,payload){
  const r=await fetch(path,{method:payload?'POST':'GET',headers:payload?{'Content-Type':'application/json'}:{},body:payload?JSON.stringify(payload):undefined});
  const data=await r.json(); if(!r.ok) throw new Error(data.error||'Request failed'); return data;
}
function setView(name){
  currentView=name;
  document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active',v.id===`view-${name}`));
  document.querySelectorAll('.nav').forEach(v=>v.classList.toggle('active',v.dataset.view===name));
  const labels={overview:'Operations overview',twin:'Digital environment',agent:'AI agent desk',data:'Data streams',traces:'Evidence & traces'};
  $('page-title').textContent=labels[name]||'ciraXai workspace';
  if(name==='twin')renderTwin(); if(name==='data')renderData(); if(name==='traces')renderTraces();
}
document.querySelectorAll('.nav').forEach(b=>b.addEventListener('click',()=>setView(b.dataset.view)));
async function refresh(){
  try{
    latestState=await api('/api/state'); renderOverview(); renderActions();
    if(currentView==='data')renderData(); if(currentView==='twin')renderTwin(); if(currentView==='traces')renderTraces();
  }catch(e){console.error(e);}
}
function renderOverview(){
  const s=latestState;if(!s)return;
  $('kpi-sources').textContent=s.summary?.connected_sources??0;
  $('kpi-assets').textContent=s.summary?.monitored_entities??0;
  $('kpi-alerts').textContent=s.alerts?.length??0;
  $('kpi-alert-note').textContent=s.alerts?.length?`${s.alerts.length} active event(s) require review`:'No active demonstration-threshold events';
  const p=(s.machines||[]).find(x=>x.id==='PRESS-01'); const w=(s.people||[])[0];
  if(p){$('press-node-state').textContent=(p.status||'unknown').toUpperCase();$('press-node').classList.toggle('alert',p.vibration_mm_s>7||p.temperature_c>75);}
  if(w){$('worker-node-state').textContent=w.distance_to_press_m<1.2?'PROXIMITY EVENT':'IN ZONE';$('worker-node').classList.toggle('alert',w.distance_to_press_m<1.2);}
  $('gateway-node-state')?.replaceChildren(document.createTextNode((s.gateway?.status||'unknown').toUpperCase()));
  renderFeed(s.events||[]); drawTrend(s.history||[]);
  if(latestReport)renderInsight(latestReport);
}
function renderInsight(r){
  if(!$('agent-insight'))return;
  const pri=r.priority==='high'?'high':'';
  $('agent-insight').innerHTML=`<span class="insight-priority ${pri}">${esc((r.priority||'low').toUpperCase())} PRIORITY · ${esc(r.mode||'LOCAL AGENT')}</span><h4>${esc(r.summary||'Analysis complete')}</h4><p><b>Evidence</b></p>${r.evidence?.length?`<ul class="evidence-list">${r.evidence.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'<p>No current demonstration-threshold event is visible.</p>'}<p><b>Recommended next steps</b></p>${r.recommendations?.length?`<ul class="recommend-list">${r.recommendations.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`:'<p>Continue monitoring the current simulated state.</p>'}<p class="guardrail-note">${esc(r.guardrail||'Human review is required.')}</p><p class="guardrail-note">Trace: ${esc(r.trace_id||'not recorded')} · Snapshot: ${esc(r.snapshot_id||'n/a')}</p>`;
}
function renderFeed(events){
  $('event-feed').innerHTML=events.length?events.slice(0,7).map(e=>`<div class="event-item"><i class="event-dot ${e.severity==='high'?'high':''}"></i><div><b>${esc(e.title||e.event_key||'System event')}</b><small>${esc((e.event_key||'workflow event').replaceAll('_',' '))} · ${esc(e.entity_id||'')}</small></div><time>${when(e.timestamp)}</time></div>`).join(''):'<div class="feed-empty">No events recorded yet.</div>';
}
function drawTrend(history){
  const c=$('trend-chart');if(!c)return;const ctx=c.getContext('2d');const dpr=window.devicePixelRatio||1;const w=c.clientWidth||500,h=190;c.width=w*dpr;c.height=h*dpr;ctx.scale(dpr,dpr);ctx.clearRect(0,0,w,h);
  const pad={l:36,r:10,t:12,b:22},iw=w-pad.l-pad.r,ih=h-pad.t-pad.b;
  ctx.strokeStyle='#34393e';ctx.lineWidth=1;for(let i=0;i<4;i++){let y=pad.t+i*ih/3;ctx.beginPath();ctx.moveTo(pad.l,y);ctx.lineTo(w-pad.r,y);ctx.stroke();}
  ctx.fillStyle='#a3a29c';ctx.font='9px DM Sans';ctx.fillText('10',8,pad.t+4);ctx.fillText('7',12,pad.t+ih/3+4);ctx.fillText('4',12,pad.t+2*ih/3+4);ctx.fillText('1',12,pad.t+ih+4);
  const series=[{k:'press_vibration_mm_s',color:'#b7a27a',max:10,fn:v=>v},{k:'press_temperature_c',color:'#8da8a0',max:100,fn:v=>(v-40)/6}];
  series.forEach(s=>{ctx.strokeStyle=s.color;ctx.lineWidth=2;ctx.beginPath();history.forEach((v,i)=>{const x=pad.l+(history.length<=1?0:i/(history.length-1)*iw);const y=pad.t+ih-Math.min(1,Math.max(0,s.fn(v[s.k])/s.max))*ih;if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);});ctx.stroke();});
}
$('scenario').addEventListener('change',async e=>{try{await api('/api/scenario',{scenario:e.target.value});latestReport=null;await refresh();$('agent-insight').innerHTML='<div class="insight-empty">Scenario updated. Select “Analyze environment” to generate an evidence-grounded agent report.</div>';}catch(err){alert(err.message);}});
$('analyze-btn').addEventListener('click',async()=>{const b=$('analyze-btn');b.disabled=true;b.textContent='Analyzing…';try{latestReport=await api('/api/agent/analyze',{});renderInsight(latestReport);await refresh();}catch(e){$('agent-insight').textContent=e.message;}finally{b.disabled=false;b.innerHTML='Analyze environment <span>→</span>';}});
async function askAgent(question){
  const box=$('chat-messages');box.insertAdjacentHTML('beforeend',`<div class="chat-bubble user-bubble"><p>${esc(question)}</p></div><div class="chat-bubble agent-bubble typing"><b>ciraXai Agent</b><p>Inspecting context and calling available tools…</p></div>`);box.scrollTop=box.scrollHeight;
  try{const res=await api('/api/agent/chat',{message:question});box.querySelector('.typing')?.remove();box.insertAdjacentHTML('beforeend',`<div class="chat-bubble agent-bubble"><b>ciraXai Agent · ${esc(res.mode)}</b><p>${esc(res.answer)}</p>${res.evidence?.length?`<p><b>Evidence:</b> ${esc(res.evidence.join(' · '))}</p>`:''}<p class="guardrail-note">${esc(res.guardrail||'')}</p><small>Trace: ${esc(res.trace_id||'')}</small></div>`);}
  catch(e){box.querySelector('.typing')?.remove();box.insertAdjacentHTML('beforeend',`<div class="chat-bubble agent-bubble"><p>${esc(e.message)}</p></div>`);}box.scrollTop=box.scrollHeight;
}
$('chat-form').addEventListener('submit',e=>{e.preventDefault();const input=$('chat-input');const q=input.value.trim();if(!q)return;input.value='';askAgent(q);});
async function renderTwin(){
  const m=await api('/api/site-model');const icons={facility:'⌂',production_line:'⟷',machine:'⚙',machine_sensor:'⌁',person:'◉',wearable:'▣',asset:'◇',asset_tracker:'◈',environment_sensor:'☼',edge_gateway:'▤'};
  $('twin-graph').innerHTML=m.entities.map(x=>`<div class="entity-card"><span class="entity-symbol">${icons[x.type]||'◈'}</span><div class="entity-type">${esc((x.type||'entity').replaceAll('_',' ').toUpperCase())}</div><strong>${esc(x.label||x.name||x.id)}</strong><small>${esc(x.id)}</small></div>`).join('');
  $('relationships').innerHTML=m.relationships.map(r=>`<div class="relationship">${esc(r[0])}<span>— ${esc(r[1])} →</span>${esc(r[2])}</div>`).join('');
}
function renderData(){
  if(!latestState)return;const s=latestState,p=s.machines?.[0]||{},q=s.machines?.[1]||{},w=s.people?.[0]||{},a=s.assets?.[0]||{},env=s.environment||{};
  const cards=[
    {ey:'MACHINE CONDITION SENSOR · SENSOR-VIB-01',title:'Hydraulic Press 01',rows:[['Vibration',`${p.vibration_mm_s} mm/s`],['Temperature',`${p.temperature_c} °C`],['Motor current',`${p.current_a} A`],['State',(p.status||'unknown').toUpperCase()]]},
    {ey:'MACHINE CONDITION SENSOR · SENSOR-PUMP-02',title:'Cooling Pump 204',rows:[['Vibration',`${q.vibration_mm_s} mm/s`],['Temperature',`${q.temperature_c} °C`],['Motor current',`${q.current_a} A`],['State',(q.status||'unknown').toUpperCase()]]},
    {ey:'WORKER WEARABLE · WORK-TAG-07',title:'Operator 07',rows:[['Assigned line',w.assignment],['Zone',w.zone],['Distance to press',`${w.distance_to_press_m} m`],['Motion context',w.motion_state]]},
    {ey:'ASSET TRACKING · ASSET-TAG-17',title:'Tooling Cart 17',rows:[['Current zone',a.zone],['Tracking status',a.tracker_status],['Linked machine',a.linked_machine]]},
    {ey:'ENVIRONMENTAL SENSOR · ENV-01',title:'Facility conditions',rows:[['Ambient temperature',`${env.ambient_temperature_c} °C`],['Humidity',`${env.humidity_pct}%`],['Air quality index',env.air_quality_index]]},
    {ey:'EDGE GATEWAY · EDGE-01',title:'ciraXai Edge Intelligence Node',rows:[['Connection',(s.gateway?.status||'unknown').toUpperCase()],['Input mode','Synthetic simulator'],['Latest update',when(s.timestamp)]]},
  ];
  $('data-cards').innerHTML=cards.map(c=>`<div class="data-card"><div class="eyebrow">${esc(c.ey)}</div><h3>${esc(c.title)}</h3>${c.rows.map(r=>`<div class="data-metric"><span>${esc(r[0])}</span><b>${esc(r[1])}</b></div>`).join('')}</div>`).join('');
  $('raw-json').textContent=JSON.stringify(s,null,2);
}
function renderActions(){
  const actions=latestState?.actions||[];
  $('workflow-actions').innerHTML=actions.length?actions.map(a=>`<div class="workflow-action"><span class="pending">${esc((a.status||'').replaceAll('_',' ').toUpperCase())}</span><b>${esc(a.title)}</b><p>${esc(a.description||'Proposed demo workflow.')}</p>${a.status==='awaiting_human_approval'?`<button class="primary-btn" onclick="approveAction('${esc(a.id)}')">Approve in simulation</button><button class="ghost-btn" onclick="rejectAction('${esc(a.id)}')">Reject draft</button>`:'<small class="guardrail-note">Decision recorded in simulation only</small>'}</div>`).join(''):'<div class="feed-empty">No proposed actions yet. Trigger a scenario and analyze.</div>';
}
window.approveAction=async(id)=>{try{const res=await api('/api/agent/approve',{action_id:id});alert(res.message);await refresh();}catch(e){alert(e.message);}};
window.rejectAction=async(id)=>{try{const res=await api('/api/agent/reject',{action_id:id});alert(res.message);await refresh();}catch(e){alert(e.message);}};
async function renderTraces(){
  const [metrics,traceData]=await Promise.all([api('/api/metrics'),api('/api/traces')]);
  const fields=[['SNAPSHOT',metrics.snapshot_id],['TICKS',metrics.tick],['SOURCES',metrics.connected_sources],['ENTITY COUNT',metrics.monitored_entities],['AGENT TRACES',metrics.agent_traces],['WORKFLOW DRAFTS',metrics.workflow_actions]];
  $('trace-metrics').innerHTML=fields.map(([label,value])=>`<div class="data-card"><div class="eyebrow">${esc(label)}</div><h3>${esc(value??0)}</h3></div>`).join('');
  const traces=traceData.traces||[];
  $('trace-list').innerHTML=traces.length?traces.map(t=>`<div class="trace-card"><div class="trace-card-head"><b>${esc(t.trace_id||'Trace')}</b><span class="trace-badge">${esc(t.mode||'LOCAL ANALYSIS')}</span><small>${esc(t.timestamp||'')}</small></div><pre>${esc(JSON.stringify(t,null,2))}</pre></div>`).join(''):'<div class="feed-empty">No analysis trace yet. Run an agent analysis or ask a question.</div>';
  const evals=[
    ['Context-link correctness','Verify that each test event points to the correct source, entity, line and supporting asset.'],
    ['Evidence coverage','Every recommendation must cite source IDs, timestamps and observed measurements.'],
    ['Event classification','Use labeled scenarios to measure precision and recall; do not report metrics before a validated test set exists.'],
    ['Workflow quality','Have an operations reviewer accept, edit or reject suggested work items and record the reason.'],
    ['Approval integrity','No sensitive workflow can proceed beyond draft without an explicit human approval record.'],
    ['Robustness to missing data','Disconnect or delay a source and verify the agent reports uncertainty rather than fabricating missing context.']
  ];
  $('evaluation-checklist').innerHTML=evals.map(([t,d])=>`<div class="evaluation-item"><b>${esc(t)}</b>${esc(d)}</div>`).join('');
}
$('refresh-traces')?.addEventListener('click',renderTraces);
$('copy-json').addEventListener('click',async()=>{await navigator.clipboard.writeText($('raw-json').textContent);$('copy-json').textContent='Copied';setTimeout(()=>$('copy-json').textContent='Copy JSON',1200);});
window.addEventListener('resize',()=>latestState&&drawTrend(latestState.history||[]));
refresh();setInterval(refresh,1300);
