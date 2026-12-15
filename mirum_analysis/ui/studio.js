(() => {
'use strict';
const $ = id => document.getElementById(id);
const el=(tag,cls='',...items)=>{
  const node=document.createElement(tag);
  if(cls) node.className=cls;
  node.append(...items);
  return node;
};
const txt=(cls,...s)=>el('span',cls,...s), row=(...s)=>el('div','sp-row',...s);
const pathLine=p=>el('div','path',p||'—');
const head=(title,...items)=>el('div','sp-head',el('h2','sp-detail-name',title),...items);
const json=v=>el('pre','log',JSON.stringify(v,null,2));
const fold=(title,...s)=>el('details','',el('summary','',title),...s);
const link=(label,url)=>{const a=el('a','',label);a.href=url;a.download='';return a;};
const numeric=v=>v==null?'—':Number.isInteger(v)?v.toLocaleString('en-US'):Number(v).toPrecision(4);
function when(s){
  if(!s)return '—';
  const d=new Date(s.replace(/^(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z$/,'$1-$2-$3T$4:$5:$6Z'));
  return Number.isFinite(d.getTime())?d.toLocaleString():s;
}
const bytes=n=>n>=1073741824?(n/1073741824).toFixed(1)+' GiB':n>=1048576?(n/1048576).toFixed(1)+' MiB':n>=1024?Math.round(n/1024)+' KiB':n+' B';
const kv=pairs=>el('div','kv',...Object.entries(pairs).flatMap(([key,val])=>[txt('',key),el('b','',val??'—')]));
let timer;
function error(e) {
  const message=String(e.message||e);
  if($('modal').open && $('modal-alert')){$('modal-alert').textContent=message;return;}
  $('alert').textContent=message;$('alert').hidden=false;
  clearTimeout(timer);timer=setTimeout(()=>$('alert').hidden=true,7200);
}
function btn(label,fn,cls='outline'){
  const b=el('button',cls,label);b.type='button';
  b.onclick=async()=>{try{await fn();}catch(e){error(e);}};
  return b;
}
const catalog=JSON.parse($('tools').textContent);
const linked=location.protocol==='http:'&&location.hostname==='127.0.0.1';
const app=window.MirumStudio={catalog,connected:false,error,browse,jobs:[],runtime:null,
  startAnalysis:async data=>submit('analyze',data),experiment:async data=>submit('experiment',data)};
const sections={overview:'Overview',runs:'Runs',germs:'Germs',chat:'Live chat',experiments:'Experiments',analysis:'Analysis',charts:'Charts',jobs:'Jobs'};
const byId=id=>app.jobs.find(j=>j.id===id);
const isLive=j=>j&&['running','paused'].includes(j.state);
const waiting=j=>isLive(j)||['queued','stopping'].includes(j?.state);
const state=j=>txt('sp-state '+j.state,j.state);
let page='overview',monitor='',conversation='',job='',germ='',parent=null,records=[],revision='';
let sample={cursor:0},recordSearch='',jobSearch='',runSearch='';
const jobsFor=()=>app.jobs.filter(j=>j.kind==='run');
async function request(name,payload={}){
  if(!linked)throw Error('Start the local dashboard with python3 -B start.py --browser');
  const response=await fetch(name,{method:'POST',headers:{'Content-Type':'application/json','X-Mirum-Client':'studio'},body:JSON.stringify(payload)});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'Local request failed');
  return result;
}
function dialog(title,...content){
  const d=$('modal');if(d.open)d.close();
  const warn=el('p','bad');warn.id='modal-alert';
  d.replaceChildren(head(title,btn('Close',()=>d.close(),'')),el('div','sp-pad',...content,warn));
  d.showModal();return d;
}
function setup(){
  const cmd='python3 -B start.py --browser --runtime ../Mirum_v0.6.0-rc.2 --workspace ../Mirum_Workspace';
  dialog('Local setup',el('h3','','Launch from the extracted analysis folder on Linux'),
    el('p','','Use an existing Mirum environment with the analysis dependencies. Put the extracted rc.2 folder beside this folder for automatic detection.'),
    el('pre','','python3 -B start.py --browser'),el('p','','To choose the installation and the location for new runs, use your own paths here.'),
    el('pre','',cmd+' \\\n  --input /path/to/recordings'),
    el('p','','Repeat --input for more read-only folders. Keep the terminal open. The local URL includes a private session key.'),
    kv({'Service':app.connected?'Connected':'Offline','Runtime':app.runtime||'Disconnected','Workspace':app.workspace,'HDF5':app.connected?(app.hdf5?'Available':'Install h5py'):'—'}));
}
async function browse(start=''){
  const input=el('input');input.placeholder='Folder inside your workspace or an input root';
  const list=el('div');list.id='picker';
  const here=el('div','sub'), up=btn('↑ Up',()=>load(data.parent)), choose=btn('Use this folder',()=>select(data.path),'solid');
  let data,resolve;
  const promise=new Promise(r=>resolve=r);
  const d=dialog('Select input',row(up,input,btn('Go',()=>load(input.value))),list,row(here,txt('spacer'),choose));
  d.onclose=()=>{d.onclose=null;resolve(null);};
  function select(path){resolve(path);d.close();}
  async function load(path){
    data=await request('browse',{path});
    $('modal-alert').textContent='';
    input.value=data.path;up.disabled=choose.disabled=!data.path;
    list.replaceChildren(...data.items.map(i=>btn((i.directory?'›  ':'    ')+i.name,()=>i.directory?load(i.path):select(i.path),i.directory?'sp-link':'mono')));
    list.scrollTop=0;here.textContent=(data.total>1000?'First 1,000 of '+data.total:data.items.length)+' entries';
  }
  input.onkeydown=e=>{if(e.key==='Enter')load(input.value).catch(error);};
  try{await load(start);}catch(e){await load('');error(e);}
  return promise;
}
for(const [id,name] of Object.entries(sections)){
  const b=btn(name,()=>go(id),'');b.id='nav-'+id;$('pages').append(b);
}
document.addEventListener('click',e=>{const id=e.target.closest('[data-go]')?.dataset.go;if(id)go(id);});
function go(id,preset){
  if(id==='setup'){setup();return;}
  page=id;
  for(const node of $('views').children)node.hidden=node.id!==id;
  for(const b of $('pages').children)b.setAttribute('aria-current',b.id==='nav-'+(id==='viewer'?'jobs':id)?'page':'false');
  if(id==='analysis'&&(preset||!$('analysis').childElementCount))window.analysisView($('analysis'),preset);
  if(id==='experiments'&&(preset||!$('experiments').childElementCount))window.experimentView($('experiments'),preset);
  if(id==='charts'&&!$('charts').childElementCount){
    const f=el('iframe');f.title='Custom charts';const packed=$('portable-charts');
    if(packed) f.srcdoc=packed.content.querySelector('textarea').value;
    else f.src='charts.html';
    $('charts').append(f);
  }
  if(id==='jobs'||id==='runs')renderJobs(true);
  if(id==='germs')loadGerms(preset?.path).catch(error);
  if(id==='chat'){setChat(preset?.id||conversation);refreshChat().catch(error);}
  if(id==='overview')refreshMonitor().catch(error);
}
function setStatus(){
  const ready=app.connected&&app.runtime&&app.hdf5;
  $('connection').textContent=ready?'Runtime ready':app.connected?'Analysis only':linked?'Disconnected':'Offline';
  $('connection').classList.toggle('good',!!ready);
  $('start-run').disabled=$('start-chat').disabled=!ready;
  const banner=$('banner');banner.hidden=!!ready;
  if(!ready)banner.replaceChildren(!app.connected?(linked?'Local service unavailable. Reopen the URL printed by the launcher.':'Offline · Charts and planning are ready. For live runs and analysis, launch'):(app.runtime?'Install h5py in this Python environment.':'Connect Mirum to launch a model.'),
    el('code','',app.connected?'python3 -B start.py --browser --runtime /path/to/Mirum_v0.6.0-rc.2':'python3 -B start.py --browser'),btn('Setup',setup,'sp-link'));
  $('work-location').textContent=app.workspace||'Local charts and tool configuration';
  $('work-location').title=app.workspace||'';
  $('disk').textContent=app.connected?bytes(app.free)+' free':'';
  const q=app.jobs.filter(j=>j.state==='queued').length;
  const current=byId(app.active);
  $('queue').textContent=(current?current.state+' · ':'')+q+' queued';
}
async function sync(){
  if(linked)Object.assign(app,await request('status'),{connected:true});
  setStatus();
}
async function submit(action,data,mode){
  const {ids}=await request(action,data);await sync();
  job=ids[0];jobSearch='';
  if(action==='run'){
    monitor=job;conversation=job;
    go(mode==='chat'?'chat':byId(job)?.state==='queued'?'jobs':'overview');
  }else go('jobs');
}
function controlButtons(j){
  const buttons=[];
  if(isLive(j)){
    if(j.kind==='run')buttons.push(btn(j.state==='paused'?'Resume':'Pause',()=>control(j,j.state==='paused'?'resume':'pause')));
    buttons.push(btn('Stop',()=>control(j,'stop'),'outline bad'));
  }else if(j?.state==='queued')buttons.push(btn('Cancel',()=>control(j,'cancel')));
  return buttons;
}
async function control(j,op){
  await request('control',{id:j.id,op});await sync();await redraw(true);
}
const field=(key,name,value,min,max,group)=>{
  const i=el('input');i.name=key;i.id='run-'+key;i.value=value;i.required=true;
  if(typeof value==='number'){i.type='number';i.min=min;i.max=max;i.step=1;}
  else {i.pattern='[a-z][a-z0-9]{0,31}';i.maxLength=32;}
  $(group).append(el('label','stacked',name,i));
};
field('ticks','Ticks',1000,1,10000000,'basic');field('seed','Seed',0,0,4294967295,'basic');
for(const params of [['neurons','Neurons',1000,16,1000000],['k','Connections · k',12,1,1024],['walkers','Walkers',1200,9,10000000],['hops','Hops',3,1,1024],['name','Given name','mirum'],['surname','Surname','native']])field(...params.slice(0,3),params[3],params[4],'geometry');
field('every','Save every (ticks)',100,1,10000000,'saves');field('keep','Engrams to retain',10,1,10000,'saves');
function launchMode(g,mode){
  parent=g?{[mode]:g.path}:null;
  $('origin').hidden=!g;$('geometry').hidden=!!g;$('run-seed').parentElement.hidden=!!g;
  for(const i of document.querySelectorAll('#geometry input,#run-seed'))i.disabled=!!g;
  $('launch-title').textContent=!g?'Start a model':mode==='birth'?'Replay Germ':'Continue Engram';
  $('parent-name').textContent=g?g.name+' · seed '+g.seed:'';
  $('launch').elements.label.value=g?g.name+' · '+(mode==='birth'?'replay':'continuation'):'';
  go('overview');$('overview').scrollTop=0;
}
$('fresh').onclick=()=>launchMode(null);
$('launch').onsubmit=async e=>{
  e.preventDefault();
  const values=new FormData(e.target),chat=e.submitter===$('start-chat');
  const params={paused:chat||values.has('paused'),schedule:values.get('text')?[{tick:0,text:values.get('text')}]:[]};
  for(const k of ['ticks','neurons','k','walkers','hops','seed','every','keep'])if(values.has(k))params[k]=Number(values.get(k));
  for(const k of ['name','surname'])if(values.has(k))params[k]=values.get(k);
  $('start-run').disabled=$('start-chat').disabled=true;
  try{await submit('run',{label:values.get('label'),params,...parent},chat?'chat':'');}catch(e){error(e);}
  finally{setStatus();}
};
const colors=['accent','b1z','entropy','valence','synapses','valence2'];
const quick=[
  ['germs','Explore Germs','Inspect identity, sessions and paired Engrams.','M10 5H3v15h18V8H11Z M7 15h3l3-4 2 6 2-2'],
  ['chat','Live chat','Send text and watch native keyboard output by tick.','M3 4h18v13H9l-5 4v-4H3Z M7 9h10M7 12h6'],
  ['experiments','Run an experiment','Set seeds, conditions and timed inputs.','M8 3h8M10 3v7l-7 10h18l-7-10V3 M7 15h10'],
  ['charts','Build a chart','Plot local tables and customize your layout.','M3 3v18h18 M3 15l5-4 4 3 4-9 5 4']
];
quick.forEach(([id,title,desc,d],i)=>{
  const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');
  const p=document.createElementNS(icon.namespaceURI,'path');icon.setAttribute('viewBox','0 0 24 24');p.setAttribute('d',d);icon.append(p);icon.style.color='var(--'+colors[i]+')';
  const b=btn('',()=>go(id));b.replaceChildren(icon,el('b','',title),txt('',desc));$('standby').append(b);
});
function tools(){
  const query=$('tool-match').value.trim().toLowerCase();
  const result=catalog.filter(t=>[t.id,t.label,t.group,t.description].join(' ').toLowerCase().includes(query));
  $('n-tools').textContent=result.length;
  const cols=[['Overview','Validation'],['Signals'],['Structure and traffic'],['Time and phase','Paired']];
  const groups=[...new Set(catalog.map(t=>t.group))];
  for(const g of groups)if(!cols.flat().includes(g))cols[3].push(g);
  $('groups').replaceChildren();
  for(const col of cols){
    const stack=el('div');
    for(const g of col){
      const list=result.filter(t=>t.group===g);if(!list.length)continue;
      const heading=el('h3','',g),box=el('div','',heading);
      box.style.setProperty('--group','var(--'+colors[groups.indexOf(g)%colors.length]+')');heading.style.color='var(--group)';
      for(const t of list){
        const b=btn(t.label,()=>go('analysis',{tool:t.id}),'');b.title=t.description;box.append(b);
      }
      stack.append(box);
    }
    if(stack.childElementCount)$('groups').append(stack);
  }
  if(!result.length)$('groups').append(el('p','','No matching tools.'));
}
$('tool-match').oninput=tools;tools();
function runsMenu(menu,selected){
  const items=jobsFor(),id=items.some(j=>j.id===selected)?selected:(items.find(isLive)||items[0])?.id||'';
  const key=items.map(j=>j.id+j.state).join();
  if(menu.dataset.key!==key){
    menu.replaceChildren(...items.map(j=>new Option(j.label+' · '+j.state+' · '+j.id.slice(-5),j.id)));
    menu.dataset.key=key;
  }
  menu.hidden=!id;menu.value=id;return id;
}
let series=[];
const metrics=[
  ['active_synapses','Synapses','synapses'],['avg_weight','Avg weight','avgw'],
  ['sie_runtime_valence_01','SIE valence','valence'],['connectome_entropy','Entropy','entropy'],
  ['complexity_cycles','Cycles','cycles'],['b1_z','B1 z','b1z'],
  ['cohesion_components','Components','components'],['sie_v2_cached_valence_01','SIE v2','valence2']
].map(([key,label,color],i)=>{
  const c=el('input'),v=el('b','','—');c.type='checkbox';c.checked=[0,2,3,5].includes(i);
  const item=el('label','',c,label,v);
  item.style.color=c.style.accentColor='var(--'+color+')';
  item.title=key;$('metrics').append(item);c.oninput=draw;
  return {key,c,v,item};
});
function draw(){
  const canvas=$('trace'),w=canvas.clientWidth,h=canvas.clientHeight;
  if(!w||!h)return;
  const px=window.devicePixelRatio||1;canvas.width=w*px;canvas.height=h*px;
  const ctx=canvas.getContext('2d');ctx.scale(px,px);
  ctx.lineWidth=1;ctx.strokeStyle=getComputedStyle(document.body).getPropertyValue('--grid');
  for(let i=0;i<=6;i++){const x=12+i*(w-24)/6;ctx.beginPath();ctx.moveTo(x,.5);ctx.lineTo(x,h-4);ctx.stroke();}
  for(let i=0;i<=4;i++){const y=i*(h-12)/4+5;ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();}
  for(const {key,c,item,v} of metrics){
    const vals=series.map(s=>s[key]),valid=vals.filter(Number.isFinite);
    v.textContent=numeric(vals.at(-1));if(!c.checked||!valid.length)continue;
    const lo=Math.min(...valid),hi=Math.max(...valid);let pen=false;
    ctx.strokeStyle=getComputedStyle(item).color;ctx.lineWidth=1.35;ctx.beginPath();
    for(let i=0;i<vals.length;i++){
      if(!Number.isFinite(vals[i])){pen=false;continue;}
      const x=12+(w-24)*i/Math.max(1,vals.length-1), y=hi===lo?h/2:5+(h-12)*(hi-vals[i])/(hi-lo);
      if(pen)ctx.lineTo(x,y);else ctx.moveTo(x,y);pen=true;
      if(valid.length===1)ctx.lineTo(x+3,y);
    }
    ctx.stroke();
  }
}
new ResizeObserver(draw).observe($('trace'));
function stable(node,key,...items){
  if(node.dataset.key===key)return;
  node.dataset.key=key;node.replaceChildren(...items);
}
async function refreshMonitor(){
  monitor=runsMenu($('monitor-run'),monitor);
  $('standby').hidden=!!monitor;$('signals').hidden=!monitor;
  if(!monitor)return;
  const id=monitor,j=byId(id);
  stable($('monitor-state'),id+j.state,state(j),txt('mono',''),txt('spacer'),...controlButtons(j));
  const m=await request('sample',{id,cursor:-1});
  if(id!==monitor||page!=='overview')return;
  const s=m.status;
  $('monitor-state').children[1].textContent=(s.completed||0)+' / '+j.ticks+' ticks';
  series=m.signals;
  $('timespan').textContent=series.length?'Ticks '+series[0].tick+'–'+series.at(-1).tick+' · independent scales':j.state==='failed'?'Open Details to view the error.':j.state==='paused'?'Resume to advance the clock.':'Waiting for telemetry';
  draw();
}
$('monitor-run').onchange=e=>{monitor=e.target.value;refreshMonitor().catch(error);};
$('monitor-chat').onclick=()=>go('chat',{id:monitor});
$('monitor-job').onclick=()=>openJob(monitor);
function setChat(id){
  const pick=runsMenu($('chat-run'),id);
  if(conversation!==pick||sample.id!==pick){
    conversation=pick;sample={cursor:0,id:pick,total:0,received:0};
    $('transcript').replaceChildren();$('ack').textContent='';$('say').value='';
  }
}
$('chat-run').onchange=e=>{setChat(e.target.value);refreshChat().catch(error);};
const liveNote='Input enters the UTE at a tick boundary. Output is the literal virtual keyboard stream. Silent ticks produce no messages.';
async function refreshChat(){
  setChat(conversation);const id=conversation,j=byId(id);
  const log=$('transcript'),info=$('io-info');
  const sendable=isLive(j)&&!j.experiment;
  $('send').disabled=$('say').disabled=!sendable;
  stable($('chat-actions'),(j?.id||'')+(j?.state||''),...(j?[state(j),...controlButtons(j),btn('Details',()=>openJob(j.id))]:[]));
  if(!j){
    log.replaceChildren(el('h2','','Start a conversation'),el('p','','Choose Start chat under Overview to open Mirum paused. Send the first text, then resume.'),
      btn('Go to model controls',()=>go('overview'),'solid'));
    info.replaceChildren(el('h2','','Keyboard'),el('p','',liveNote));return;
  }
  const at=sample.cursor,reply=await request('sample',{id,cursor:at});
  if(page!=='chat'||id!==conversation||sample.cursor!==at)return;
  sample.cursor=reply.cursor;const s=reply.status;
  const bottom=log.scrollHeight-log.clientHeight-log.scrollTop<54;
  for(const entry of reply.chat){
    const meta=entry.role==='user'?entry.kind+' · '+entry.accepted+' accepted · '+entry.rejected+' rejected':entry.motor_trace_id||entry.kind;
    const who=entry.role==='user'?'You':entry.role==='model'?'Mirum':'System';
    const line=el('div','entry '+entry.role,el('strong','',who+' · '+entry.tick),el('pre','',entry.text),txt('sub',meta));
    log.append(line);sample.total++;if(entry.role==='model')sample.received++;
    if(log.childElementCount>1500)log.firstChild.remove();
  }
  if(sample.total&&$('waiting-chat'))$('waiting-chat').remove();
  if(!sample.total){
    const prompt=el('p','',j.state==='paused'?'Send text, then Resume to process it on the next tick.':j.error||liveNote);
    prompt.id='waiting-chat';log.replaceChildren(prompt);
  }
  if(bottom)log.scrollTop=log.scrollHeight;
  info.replaceChildren(el('h2','','Native I/O'),kv({'Next tick':s.next_tick,'Queued input':s.queued||0,'Output events':sample.received,'Events read':sample.total}),el('p','',liveNote),
    el('h3','','Run'),pathLine(s.assigned_name||j.label),pathLine(j.run),el('p','','Logs retain the full stream. The view shows up to 1,500 recent events.'));
  if(!sendable)$('ack').textContent=j.experiment?'Experiment inputs are scheduled.':j.state==='queued'?'Waiting for an earlier job.':'Read-only transcript · '+j.state;
  else if(j.state==='paused')$('ack').textContent=(s.queued||0)+' queued · Resume to deliver input.';
  else $('ack').textContent='Live input · one message per tick. Watch the transcript for acceptance counts.';
}
$('say').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('send-form').requestSubmit();}};
$('send-form').onsubmit=async e=>{
  e.preventDefault();
  const id=conversation,text=$('say').value;
  if(!text||$('send').disabled)return;
  $('send').disabled=true;
  try{
    await request('control',{id,op:'text',text});
    if(conversation===id&&$('say').value===text)$('say').value='';
    $('ack').textContent='Sent to the input queue.';
  }catch(e){error(e);}
  finally{$('send').disabled=false;$('say').focus();}
};
function filterBox(placeholder,value,fn){
  const i=el('input');i.type='search';i.placeholder=placeholder;i.value=value;
  i.setAttribute('aria-label',placeholder);i.oninput=()=>fn(i.value);return i;
}
function split(id,title,...buttons){
  const list=el('div'),detail=el('div','card detail');
  list.id=id+'-list';detail.id=id+'-detail';
  $(id).replaceChildren(el('div','sp-list wrap',el('div','card',head(title,...buttons),list),detail));
}
function selectDetail(id,chosen,scroll=false){
  for(const x of $(id+'-list').children)x.classList.toggle('chosen',x.dataset.key===chosen);
  const detail=$(id+'-detail');detail.scrollTop=0;
  if(scroll&&innerWidth<=740)detail.scrollIntoView({block:'start'});
  return detail;
}
function pickItem(key,name,sub,fn,...items){
  const pick=btn('',fn,'pick');pick.replaceChildren(name,txt('sub',sub));
  const item=el('div','sp-item',pick,...items);item.dataset.key=key;return item;
}
function analyze(path,tool='run'){go('analysis',{tool,source:path});}
async function loadGerms(path){
  const query=filterBox('Name, path or hash',recordSearch,v=>{recordSearch=v;showGerms();});
  split('germs','Germs',query,btn('Browse',async()=>{const p=await browse();if(p)await viewGerm(p,true);}),btn('Refresh',()=>loadGerms()));
  if(!app.connected){
    $('germs-list').append(el('div','sp-pad',el('p','','Connect to your recording folders to inspect Germs.'),btn('Setup',setup)));
    $('germs-detail').hidden=true;return;
  }
  $('germs-list').append(el('p','sp-pad','Looking for Germs…'));
  records=await request('recordings');
  if(page!=='germs')return;
  showGerms();
  const g=path||germ||records[0]?.path;
  if(g)await viewGerm(g,!!path);
  else $('germs-detail').replaceChildren(el('div','sp-pad',el('p','','Start a run or add a recording directory with --input.'),btn('New run',()=>go('overview'))));
}
function showGerms(){
  const list=$('germs-list');list.replaceChildren();
  for(const g of records){
    if(![g.name,g.germ_sha256,g.path].join(' ').toLowerCase().includes(recordSearch.toLowerCase()))continue;
    const item=pickItem(g.path,g.name,g.root+' · '+g.ticks+' closed ticks · '+g.paired_count+' pairs · '+g.germ_sha256.slice(0,12),()=>viewGerm(g.path,true),txt(g.valid?'good':'bad',g.valid?'Valid':'Check'),btn('Analyze',()=>analyze(g.path)));
    item.title=g.path;item.classList.toggle('chosen',g.path===germ);list.append(item);
  }
  if(!list.children.length)list.append(el('p','sp-pad',records.length?'No matching Germs.':'No Germs found in the connected folders. Browse to a run or germ.json.'));
}
async function viewGerm(path,scroll){
  germ=path;
  const g=await request('germ',{path});if(page!=='germs'||path!==germ)return;
  germ=g.path;
  const pane=selectDetail('germs',germ,scroll);
  const controls=row(btn('Analyze',()=>analyze(g.path)));
  if(g.valid){
    controls.append(btn('Replay Germ',()=>launchMode(g,'birth')));
    if(g.paired_count)controls.append(btn('Continue latest pair',()=>launchMode(g,'resume'),'solid'));
  }
  const content=el('div','sp-pad',pathLine(g.path),controls,
    kv({'Created':when(g.genesis_timestamp_utc),'Runtime':g.version,'Seed':g.seed,'Neurons':g.neurons,'Walkers':g.walkers,'Next tick':g.next_tick,'Germ SHA-256':g.germ_sha256,'Computed':g.computed_sha256,'Source':g.source_sha256}),
    ...g.warnings.map(w=>el('p','bad',w)),fold('Germ JSON',json(g.germ)),
    el('h3','','Sessions · '+g.sessions.length));
  for(const s of g.sessions)content.append(fold(s.name+' · '+(s.closed?s.ticks+' ticks':'open'),pathLine(s.path),...s.artifacts.map(f=>pathLine(f.name+' · '+bytes(f.bytes)))));
  content.append(el('h3','','Engrams · '+g.paired_count+' paired'));
  for(const e of g.engrams)content.append(fold('Tick '+e.tick+' · '+e.kind+' · '+(e.io_verified?'I/O verified':e.paired?'I/O unverified':'No pair'),pathLine(e.path),pathLine(e.io_path),pathLine(bytes(e.bytes))));
  pane.replaceChildren(head(g.name),content);
}
function openJob(id){
  job=id;jobSearch='';go('jobs');
}
function renderJobs(reset=false){
  const id=page,only=id==='runs';
  const jobs=only?jobsFor():app.jobs;
  const key=jobs.map(j=>j.id+'/'+j.state).join(',');
  if(reset||!$(id+'-list')){
    const search=filterBox('Filter by name or state',only?runSearch:jobSearch,v=>{
      if(only)runSearch=v;else jobSearch=v;
      revision='';renderJobs();
    });
    split(id,only?'Model runs':'Jobs',search,...(only?[btn('Recordings',()=>go('germs')),btn('New run',()=>go('overview'),'solid')]:[btn('New analysis',()=>go('analysis'))]));
    revision='';
  }
  const query=(only?runSearch:jobSearch).toLowerCase();
  const list=$(id+'-list'),detail=$(id+'-detail');
  const matches=jobs.filter(j=>[j.label,j.group_label,j.kind,j.id,j.state,j.tool].join(' ').toLowerCase().includes(query));
  detail.hidden=!matches.length;
  if(!matches.some(j=>j.id===job))job=matches[0]?.id||'';
  const sig=id+key+query;
  if(revision!==sig){
    revision=sig;list.replaceChildren();
    if(!matches.length){
      const hint=query?'No matching jobs.':!app.connected?'Start the local service to manage your jobs.':only?'Start a model here or open an existing recording under Germs.':'New runs, experiments and analysis results appear here.';
      list.append(el('div','sp-pad',el('p','',hint),row(btn('Start a model',()=>go('overview')),btn('Browse Germs',()=>go('germs')))));
    }
    for(const j of matches){
      const actions=controlButtons(j);
      if(j.kind==='run'&&j.state!=='queued')actions.push(btn('Chat',()=>go('chat',{id:j.id})));
      const sub=[j.group_label||j.kind,when(j.created),j.id.slice(-5)].join(' · ');
      const item=pickItem(j.id,j.label,sub,()=>{job=j.id;return jobDetail(id,j.id,true);},state(j),...actions);
      item.classList.toggle('chosen',j.id===job);list.append(item);
    }
  }
  if(job&&(reset||detail.dataset.key!==job+byId(job)?.state||waiting(byId(job))))jobDetail(id,job,false).catch(error);
}
const encodeFile=(j,f)=>j.id+'/'+f.name.split('/').map(encodeURIComponent).join('/');
function preview(j,f){
  const v=$('viewer'),r=encodeFile(j,f);v.querySelector('iframe')?.remove();
  $('back').onclick=()=>openJob(j.id);$('report-title').textContent=j.label+' · '+f.name;$('report-download').href='download/'+r;
  const frame=el('iframe');frame.title='Interactive results';
  frame.setAttribute('sandbox','allow-scripts allow-downloads allow-modals');
  frame.src='preview/'+r;v.append(frame);go('viewer');
}
async function jobDetail(id,jid,scroll){
  const j=await request('job',{id:jid});if(jid!==job||page!==id)return;
  const root=$(id+'-detail'),key=j.id+j.state;
  if(root.dataset.key===key){
    const stats=root.querySelector('.run-progress');
    if(stats)stats.textContent=progress(j);
    return;
  }
  const pane=selectDetail(id,j.id,scroll);pane.dataset.key=key;
  const acts=row(...controlButtons(j)),body=el('div','sp-pad');
  if(j.group_label)body.append(el('h3','',j.group_label));
  body.append(pathLine(j.folder),acts);
  if(j.error)body.append(el('pre','log bad',j.error));
  if(j.kind==='run'){
    body.append(txt('run-progress mono',progress(j)));
    if(j.state!=='queued'){
      acts.append(btn('Monitor',()=>{monitor=j.id;go('overview');}),btn('Transcript',()=>go('chat',{id:j.id})));
      if(j.live?.germ_sha256||['completed','stopped','paused','running'].includes(j.state))acts.append(btn('Germ',()=>go('germs',{path:j.run})));
      if(!waiting(j)&&j.final_tick!=null){
        acts.append(btn('Analyze',()=>analyze(j.run),'solid'),btn('Compare',()=>analyze(j.run,'compare')));
      }
    }
    body.append(kv({'Germ':j.live?.germ_sha256,'Identity':j.live?.assigned_name,'Source':j.resume||j.birth||'Fresh birth'}));
    if(j.live?.metrics)body.append(fold('Last measurements',json(j.live.metrics)));
  }else{
    if(j.source)body.append(el('h3','','Input'),pathLine(j.source));
    if(!waiting(j))acts.append(btn('Configure again',()=>go('analysis',{tool:j.tool,source:j.source,params:j.params})));
    const reports=j.files.filter(f=>f.name.endsWith('.html'));
    for(const f of reports){
      const name=reports.length===1?'Open report':'Open '+f.name.replace('result/','').replace('/report.html','');
      if(f.name.endsWith('report.html'))acts.prepend(btn(name,()=>preview(j,f),'solid open-report'));
    }
    if(j.files.length){
      const downloads=fold('Files · '+j.files.length);
      for(const f of j.files)downloads.append(row(link(f.name,'download/'+encodeFile(j,f)),txt('sub',bytes(f.size))));
      body.append(downloads);
    }
  }
  body.append(kv({'Created':when(j.created),'Started':when(j.started),'Ended':when(j.ended)}),fold('Parameters',json(j.params)));
  if(j.stdout){const log=fold('Output · tail',el('pre','log',j.stdout));log.open=['inspect','verify'].includes(j.tool);body.append(log);}
  if(j.stderr)body.append(fold('Diagnostics · tail',el('pre','log',j.stderr)));
  pane.replaceChildren(head(j.label,state(j)),body);
}
function progress(j){return (j.live?.completed??'—')+' / '+j.ticks+' ticks · next '+(j.live?.next_tick??j.final_tick??'—');}
async function redraw(force){
  if(page==='overview')await refreshMonitor();
  if(page==='chat')await refreshChat();
  if(page==='runs'||page==='jobs')renderJobs(force);
}
async function loop(){
  try{
    await sync();
    await redraw(false);
  }catch(e){
    if(!app.connected||e instanceof TypeError){app.connected=false;setStatus();}
    else error(e);
  }finally{
    if(linked)setTimeout(loop,document.hidden?3000:app.active?500:1900);
  }
}
go('overview');loop();
})();

if (location.hash==='#jobs') {const item=document.querySelector('[data-go="jobs"]'); if(item) item.click();}
