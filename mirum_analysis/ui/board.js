'use strict';
(()=>{
const $=id=>document.getElementById(id),el=(tag,text,cls)=>{
  const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;
},row=(...items)=>{const r=el('div',null,'row');r.append(...items);return r},sp=()=>el('span',null,'spacer');
function icon(name){
  const ns='http://www.w3.org/2000/svg',s=document.createElementNS(ns,'svg'),u=document.createElementNS(ns,'use');
  u.setAttribute('href','#i-'+name);s.append(u);s.setAttribute('aria-hidden','true');return s;
}
function button(text,fn,symbol='',cls=''){
  const b=el('button',symbol?'':text,cls);b.title=text;b.setAttribute('aria-label',text);
  if(symbol)b.append(icon(symbol));b.onclick=fn;return b;
}
for(const [key,id] of Object.entries({open:'folder',new:'plus',side:'side',more:'more',dismiss:'close',save:'down'})){
  $(key).prepend(icon(id));
  if($(key).title)$(key).setAttribute('aria-label',$(key).title);
}
function select(options,value,fn){
  const s=el('select');
  for(const a of options){const [k,v]=Array.isArray(a)?a:[a,a];s.add(new Option(v,k));}
  s.value=String(value);s.onchange=()=>fn(s.value);return s;
}
function input(v,fn,type='text'){
  const e=el('input');e.type=type;e.value=v;e.onchange=()=>fn(e.value);return e;
}
function check(label,v,fn){
  const e=el('label'),c=el('input');c.type='checkbox';c.checked=v;c.onchange=()=>fn(c.checked);e.append(c,label);return e;
}
function pair(...items){const r=el('div',null,'pair');r.append(...items);return r}
function control(label,e){const l=el('label',label,'stack');e.setAttribute('aria-label',label);l.append(e);return l}
let timer;
function note(text){
  clearTimeout(timer);$('message').textContent=text;$('message').hidden=false;
  timer=setTimeout(()=>$('message').hidden=true,5500);
}
$('message').onclick=()=>$('message').hidden=true;
function modal(title,...body){
  $('dlgTitle').textContent=title;$('dlgBody').replaceChildren(...body);if(!$('dialog').open)$('dialog').showModal();
}
const close=()=>$('dialog').close();$('dismiss').onclick=close;
function download(data,name,type='application/json'){
  const a=el('a');a.download=name;a.href=URL.createObjectURL(new Blob([data],{type}));a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
const clip=(n,a,b)=>Math.min(b,Math.max(a,n));
const short=s=>String(s||'').slice(0,220);
const bounded=(n,a,b,defaultV)=>Number.isFinite(+n)?clip(Math.round(+n),a,b):defaultV;
const choice=(v,values)=>values.includes(v)?v:values[0];
const stats=['mean','median','min','max','sum','last','count'];
function trace(t){
  return {s:bounded(t.s,0,9999,0),key:short(t.key),x:short(t.x),y:short(t.y),label:short(t.label),right:!!t.right,
    filter:short(t.filter),op:choice(t.op,['=','!=','≥','≤']),value:String(t.value??'').slice(0,250)};
}
function clean(p){
  return {...trace(p),kind:choice(p.kind,Object.keys(Charts.types)),title:short(p.title),z:short(p.z),group:short(p.group),
    w:bounded(p.w,3,12,6),h:bounded(p.h,10,50,18),grid:p.grid!==false,legend:p.legend!==false,weight:Number.isFinite(+p.weight)?clip(+p.weight,1,5):1.4,
    size:bounded(p.size,1,14,4),bins:bounded(p.bins,2,300,36),logX:!!p.logX,logY:!!p.logY,xLabel:short(p.xLabel),yLabel:short(p.yLabel),
    stat:choice(p.stat,stats),extra:(Array.isArray(p.extra)?p.extra:[]).slice(0,16).map(trace)};
}
function layout(a){
  if(a?.schema!=='mirum/layout/1'||!Array.isArray(a.panels)||a.panels.length>64)throw Error('Expected a Mirum layout with up to 64 charts.');
  return {schema:'mirum/layout/1',name:short(a.name)||'Untitled layout',panels:a.panels.map(clean),sync:a.sync!==false,dark:a.dark!==false};
}
let state=layout({schema:'mirum/layout/1',panels:[]}),data=[],current=0,editing=-1,meta=null;
const back=[],forward=[];
function record(){
  back.push(JSON.stringify(state));if(back.length>64)back.shift();forward.length=0;buttons();
}
function undo(from,to){
  if(!from.length)return;to.push(JSON.stringify(state));state=JSON.parse(from.pop());editing=-1;paint();
}
function buttons(){$('undo').disabled=!back.length;$('redo').disabled=!forward.length}
function loadLayout(cfg){
  const next=layout(cfg);record();state=next;editing=-1;paint();
  note('Layout loaded · '+state.panels.length+' charts');
}
function get(t){
  if(!t.key)return data[t.s];
  const exact=data.find(d=>d?.key===t.key);
  if(exact)return exact;
  const canonical=k=>k.replace(/^0\//,'');
  const same=data.filter(d=>d?.key&&canonical(d.key)===canonical(t.key));
  if(same.length===1)return same[0];
  return data[t.s]&&!data[t.s].key?data[t.s]:undefined;
}
function src(d){return {s:data.indexOf(d),key:d?.key||''}}
function start(d,y){
  const num=d.numeric.filter(k=>k!==d.x);
  const varying=num.filter(k=>{const a=d.columns[k],first=a.find(x=>x!=null);return a.some(v=>v!=null&&v!==first)});
  const keyMetrics= ['connectome_entropy','firing_var','complexity_cycles','sie_gate','avg_weight','vt_unique'];
  const field=y||keyMetrics.find(k=>varying.includes(k))||varying[0]||num[0]||d.numeric[0]||'';
  const p=clean({...src(d),y:field,x:d.x===field?'':d.x,kind:!d.numeric.includes(field)?'table':
                           d.length===1?'metric':d.length<5?'bar':'line'});
  if(!y){
    if(d.numeric.includes('pc1')&&d.numeric.includes('pc2'))Object.assign(p,{x:'pc1',y:'pc2',z:'pc3',kind:'dots'});
    else if(d.numeric.includes('perm_entropy_norm')&&d.numeric.includes('lz_fv_z0_norm')&&!d.fields.includes('firing_var'))
      Object.assign(p,{x:'perm_entropy_norm',y:'lz_fv_z0_norm',kind:'dots'});
    else if(d.fields.includes('source')&&d.fields.includes('target')&&num.length)
      Object.assign(p,{x:'source',y:'target',z:num.find(k=>k==='excess_bits')||field,kind:'heat'});
    else if(d.fields.includes('effect')&&d.fields.includes('cause')&&d.numeric.includes('p_value'))
      Object.assign(p,{x:'cause',y:'effect',z:'p_value',kind:'heat',...(d.fields.includes('regime')?{filter:'regime',value:String(d.columns.regime[0])}:{})});
    else if(d.fields.includes('signal')&&d.fields.includes('power')&&d.x)
      Object.assign(p,{y:'power',group:'signal',logX:true,logY:true});
    else if(d.fields.includes('signal')&&!d.x&&num.length)
      Object.assign(p,{x:'signal',kind:'bar'});
  }
  if(!p.z)p.z=d.numeric.find(f=>f!==p.x&&f!==p.y)||'';
  return p;
}
function firstCharts(){
  if(state.panels.length)return;
  const d=data.find(x=>/\/ (ticks|signals|trail_ticks|degree_ticks)(?:\.csv)?$/.test(x?.name))||data.find(x=>x?.numeric.length>1&&x.length>5)||data.find(Boolean);
  if(!d)return;
  current=data.indexOf(d);
  const p=start(d);state.panels.push(p);
  if(p.kind==='line'){
    const choices=d.numeric.filter(f=>f!==p.y&&f!==p.x&&d.columns[f].some(v=>v!=null&&v!==d.columns[f][0]));
    if(choices.length)state.panels.push(start(d,['firing_var','complexity_cycles','vt_unique','sie_gate','avg_weight'].find(k=>choices.includes(k))||choices[0]));
  }
  if(state.panels.length===1)p.w=12;
}
function add(p,edit=false){
  if(state.panels.length>=64){note('A layout supports 64 charts');return}
  record();state.panels.push(p);editing=edit?state.panels.length-1:-1;
  if(innerWidth<=860)$('sidebar').hidden=true;
  paint();$('grid').lastElementChild?.scrollIntoView({block:'nearest'});
}
function overlay(i,s,y){
  const p=state.panels[i],d=data[s];
  if(!Charts.multi(p.kind)||!d.numeric.includes(y))return note('Overlay a numeric field on a line, area, scatter, bar, box or histogram.');
  if(p.extra.length>=16)return note('Use a new chart for additional series');
  record();p.extra.push(trace({...src(d),x:d.x,y}));editing=i;paint();
}
function nameFor(p){
  return p.title|| (p.kind==='table'?'Table':p.kind==='heat'?Charts.pretty(p.z)+(p.filter?' · '+p.filter+' '+p.value:' · '+p.stat):
    Charts.pretty(p.y||'Value')+(p.kind==='hist'?' · distribution':p.kind==='metric'?' · '+p.stat:''));
}
function sidebar(){
  const d=data[current],s=$('source');s.replaceChildren();
  data.forEach((v,i)=>{if(v)s.add(new Option((i+1)+' · '+v.name,i))});
  if(!s.length)s.add(new Option('No tables loaded',''));
  s.value=d?String(current):'';s.disabled=!d;s.title=d?.name||'';
  $('sourceInfo').textContent=d?d.length.toLocaleString()+' rows  ·  '+d.fields.length+' columns':'Local files only';
  $('hint').hidden=!d;$('filter').disabled=!d;
  const box=$('fields');box.replaceChildren();
  if(!d)return;
  for(const name of d.fields.filter(n=>n.toLowerCase().includes($('filter').value.toLowerCase()))){
    const num=d.numeric.includes(name);
    const b=button('',()=>add(start(d,name)),'','field');
    b.title=name;b.setAttribute('aria-label','Plot '+name);b.draggable=true;
    b.ondragstart=e=>e.dataTransfer.setData('application/x-mirum-field',JSON.stringify([current,name]));
    b.append(el('span',d.x===name?'↦':num?'#':'T','mono'),el('span',name),el('span','+','add'));box.append(b);
  }
}
$('source').onchange=e=>{current=+e.target.value;$('filter').value='';sidebar()};
$('filter').oninput=sidebar;
function bind(t,i){
  const d=data[i];t.s=i;t.key=d.key||'';
  if(!d.fields.includes(t.y))t.y=start(d).y;
  if(!d.fields.includes(t.x))t.x=d.x;
  if(!d.fields.includes(t.filter)){t.filter='';t.value=''}
  if(!d.fields.includes(t.group))t.group='';
  if(!d.fields.includes(t.z))t.z=d.numeric.find(f=>f!==t.y&&f!==t.x)||'';
}
function editor(){
  const e=$('editor'),p=state.panels[editing];e.replaceChildren();e.hidden=!p;if(!p)return;
  const d=get(p);
  function change(f){record();f();paint(true)}
  const set=(k,v)=>change(()=>p[k]=v);
  const text=(label,k,o=p)=>control(label,input(o[k],v=>change(()=>o[k]=short(v))));
  const menu=(label,k,options,o=p)=>control(label,select(options,o[k],v=>change(()=>o[k]=v)));
  function num(label,k,min,max){
    const q=input(p[k],v=>set(k,k==='weight'?clip(+v,min,max):bounded(v,min,max,p[k])),'number');q.min=min;q.max=max;if(k==='weight')q.step=.1;
    return control(label,q);
  }
  const source=t=>control('Source',select(data.flatMap((item,i)=>item?[[i,(i+1)+' · '+item.name]]:[]),data.indexOf(get(t)),v=>change(()=>bind(t,+v))));
  const field=(label,k,opts,o=p)=>menu(label,k,opts,o);
  const xaxis=(a,t)=>field('X','x',[['','Row index'],...a.fields],t);
  const filter=(a,t)=>{
    e.append(field('Filter column','filter',[['','All rows'],...a.fields],t));
    if(t.filter)e.append(pair(menu('Condition','op',['=','!=','≥','≤'],t),text('Value','value',t)));
  };
  e.append(row(el('h2','Chart settings'),sp(),button('Close settings',()=>{editing=-1;paint(true)},'close')),
    text('Title','title'),source(p));
  if(!d){e.append(el('p','Choose a loaded table to reconnect this chart.'));return}
  e.append(control('Chart type',select(Object.entries(Charts.types),p.kind,v=>change(()=>{
    p.kind=v;if(!d.numeric.includes(p.y)&&v!=='heat')p.y=d.numeric[0]||'';
  }))));
  if(p.kind!=='table'){
    const y=field(Charts.xy(p.kind)?'Y':'Value','y',p.kind==='heat'?d.fields:d.numeric);
    e.append(Charts.xy(p.kind)?pair(xaxis(d,p),y):y);
    if(['heat','space'].includes(p.kind))e.append(field('Z','z',d.numeric));
    if(['heat','metric'].includes(p.kind))e.append(menu('Statistic','stat',stats));
    if(Charts.multi(p.kind))e.append(field('Group by','group',[['','No grouping'],...d.fields]));
    if(p.kind==='hist')e.append(num('Maximum bins','bins',2,300));
  }
  filter(d,p);
  if(Charts.multi(p.kind)){
    e.append(text('Series label','label'));
    p.extra.forEach((t,i)=>{
      const a=get(t);
      e.append(el('hr'),row(el('h3','Overlay '+(i+1)),sp(),button('Remove overlay',()=>change(()=>p.extra.splice(i,1)),'close')),source(t));
      if(!a)return;
      e.append(Charts.xy(p.kind)?pair(xaxis(a,t),field('Y','y',a.numeric,t)):field('Value','y',a.numeric,t));
      e.append(text('Series label','label',t));
      if(Charts.xy(p.kind))e.append(check('Right Y axis',t.right,v=>change(()=>t.right=v)));
      filter(a,t);
    });
    e.append(button('Add series',()=>{
      const a=data[current]||d;overlay(editing,data.indexOf(a),a.numeric.find(k=>k!==a.x&&k!==p.y)||a.numeric.find(k=>k!==a.x)||a.numeric[0]);
    },'','outline'));
  }
  e.append(el('hr'),el('h3','Appearance'));
  if(!['table','metric'].includes(p.kind)){
    e.append(pair(text('X label','xLabel'),text('Y label','yLabel')),
      pair(check('Log X',p.logX,v=>set('logX',v)),check('Log Y',p.logY,v=>set('logY',v))),
      pair(check('Grid',p.grid,v=>set('grid',v)),check('Legend',p.legend,v=>set('legend',v))));
    if(['line','area'].includes(p.kind))e.append(num('Line width','weight',1,5));
    if(['dots','space'].includes(p.kind))e.append(num('Marker size','size',1,14));
  }
  e.append(pair(num('Width / 12','w',3,12),num('Height / 50','h',10,50)),
    pair(button('Move earlier',()=>move(editing,editing-1),'','outline'),button('Move later',()=>move(editing,editing+1),'','outline')),
    pair(button('Duplicate',()=>duplicate(editing),'','outline'),button('Remove',()=>remove(editing),'','outline')));
}


function duplicate(i){
  if(state.panels.length>=64)return note('Limit of 64 charts per layout');
  record();state.panels.splice(i+1,0,structuredClone(state.panels[i]));editing=i+1;paint();
}
function move(i,j){
  const a=state.panels;if(j<0||j>=a.length||i===j)return;
  record();a.splice(j,0,a.splice(i,1)[0]);editing=editing<0?-1:j;paint();
}
function remove(i){record();state.panels.splice(i,1);editing=-1;paint()}
const ro=new ResizeObserver(entries=>{
  for(const {target:g} of entries)if(g.isConnected&&g._fullLayout&&g.clientWidth>0)
    Plotly.Plots.resize(g).catch(()=>{});
});
let linking=false;
function link(g,p,evt){
  if(linking||!state.sync||!p.x||!['line','area','dots','bar'].includes(p.kind))return;
  const range=evt['xaxis.range']||(evt['xaxis.range[0]']!==undefined?[evt['xaxis.range[0]'],evt['xaxis.range[1]']]:null);
  if(!range&&!evt['xaxis.autorange'])return;
  const targets=[...document.querySelectorAll('.plot')].filter(h=>h!==g&&h._fullLayout&&h.panel.x===p.x&&h.panel.logX===p.logX&&['line','area','dots','bar'].includes(h.panel.kind));
  linking=true;
  Promise.allSettled(targets.map(h=>Plotly.relayout(h,range?{'xaxis.range':range}:{'xaxis.autorange':true}))).finally(()=>linking=false);
}
function panel(p,i){
  const box=el('section',null,'panel'+(editing===i?' active':'')),head=el('div',null,'panel-head'),
    g=el('div',null,'plot'),d=get(p),title=nameFor(p);
  box.style.setProperty('--w',p.w);box.style.setProperty('--h',p.h);g.panel=p;
  const grab=el('span','⠿','grab');grab.draggable=true;grab.title='Drag to reorder';
  grab.ondragstart=e=>e.dataTransfer.setData('application/x-mirum-chart',i);
  box.ondragover=e=>{
    if(e.dataTransfer.types.some(t=>t.startsWith('application/x-mirum-'))){e.preventDefault();box.classList.add('over');}
  };
  box.ondragleave=()=>box.classList.remove('over');
  box.ondrop=e=>{
    const f=e.dataTransfer.getData('application/x-mirum-field'),a=e.dataTransfer.getData('application/x-mirum-chart');
    box.classList.remove('over');e.preventDefault();
    if(f)overlay(i,...JSON.parse(f));else if(a!=='')move(+a,i);
  };
  const edit=()=>{editing=editing===i?-1:i;if(innerWidth<=860)$('sidebar').hidden=true;paint()};
  const titleBtn=button('Configure '+title,edit,'','name');titleBtn.replaceChildren(el('span',title,'clip'));
  const source=el('span',(d?(data.indexOf(d)+1)+' · '+d.name:'Choose source')+(p.filter?' · '+p.filter+p.op+p.value:''),'clip source');
  source.title=source.textContent;
  head.append(grab,titleBtn,source,sp(),button('Chart settings',edit,'setting'),button('Expand chart',()=>box.classList.toggle('full'),'full'),
     button('Chart actions',()=>{
       const action=(label,fn)=>button(label,()=>{close();fn()});
       const ops=[action('Duplicate chart',()=>duplicate(i)),action('Move earlier',()=>move(i,i-1)),action('Move later',()=>move(i,i+1))];
       if(g._fullLayout)ops.push(action('Save PNG',()=>Plotly.downloadImage(g,{format:'png',filename:'Mirum-chart',scale:2}).catch(err=>note(err.message))));
       if(d)ops.push(action('Export primary rows as CSV',()=>{try{csv(d,Charts.select(d,p))}catch(err){note(err.message)}}));
       ops.push(action('Remove chart',()=>remove(i)));
       modal(title,...ops);
     },'more'));
  const handle=el('div',null,'handle');handle.title='Drag to resize';
  handle.onpointerdown=ev=>{
    ev.preventDefault();const x=ev.clientX,y=ev.clientY,w=p.w,h=p.h,unit=($('grid').clientWidth+8)/12;
    let nw=w,nh=h;handle.setPointerCapture(ev.pointerId);
    handle.onpointermove=e=>{
      if(innerWidth>860)nw=clip(w+Math.round((e.clientX-x)/unit),3,12);
      nh=clip(h+Math.round((e.clientY-y)/16),10,50);
      box.style.setProperty('--w',nw);box.style.setProperty('--h',nh);
    };
    handle.onlostpointercapture=()=>{
      handle.onpointermove=null;
      if(nw!==w||nh!==h){record();p.w=nw;p.h=nh;editor()}
    };
  };
  box.append(head,g,handle);$('grid').append(box);
  const error=err=>{
    if(g._fullLayout)Plotly.purge(g);
    const n=el('div',null,'notice');n.append(el('span',err.message||String(err)),button('Configure',()=>{editing=i;paint()},'','outline'));g.replaceChildren(n);
  };
  try{Promise.resolve(Charts.show(g,p,get,link)).then(()=>{if(g.isConnected&&g._fullLayout)ro.observe(g)}).catch(error)}
  catch(err){error(err)}
}
function status(){
  const n=data.filter(Boolean).length;
  $('count').textContent=state.panels.length+' charts';
  $('status').textContent=n+' table'+(n===1?'':'s')+'   /   '+data.reduce((a,v)=>a+(v?.length||0),0).toLocaleString()+' rows';
  $('new').disabled=!n;$('clear').disabled=!state.panels.length;$('reset').disabled=!state.panels.length;
  $('details').hidden=!meta;
  const warnings=meta?(meta.warnings||Object.values(meta.analyses||{}).flatMap(t=>t.warnings||[])):[];
  $('details').textContent=warnings.length?'Analysis · '+warnings.length+' warnings':'Analysis';
}
function paint(keep=false){
  const top=$('editor').scrollTop;
  document.body.classList.toggle('dark',state.dark);
  $('layoutName').value=state.name;$('layoutName').style.width=clip(state.name.length+3,12,32)+'ch';
  $('sync').checked=state.sync;buttons();status();sidebar();editor();$('editor').scrollTop=keep?top:0;
  ro.disconnect();for(const g of document.querySelectorAll('.plot'))if(g._fullLayout)Plotly.purge(g);
  $('grid').replaceChildren();state.panels.forEach(panel);
  $('empty').hidden=!!state.panels.length;const has=data.some(Boolean);
  $('welcomeTitle').textContent=has?'Choose a field':'Start with your data';
  $('welcomeSub').textContent=has?'Select a field at left or add a chart and choose its axes.':'Drop local files here or open a saved layout.';
  $('layoutStart').hidden=has;$('browse').textContent=has?'Add chart':'Open files';$('formats').hidden=has;
}
function csv(d,ids){
  function escape(x){
    let s=String(x??'');if(typeof x==='string'&&/^\s*[=+\-@]/.test(x))s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  }
  const rows=[d.fields.map(escape).join(',')];
  for(const i of ids)rows.push(d.fields.map(k=>escape(d.columns[k][i])).join(','));
  download(rows.join('\r\n')+'\r\n','Mirum-table.csv','text/csv');
}
function accept(tables,replace=-1){
  if(!tables.length)return;
  if(replace>=0){
    if(tables.length!==1)throw Error('Choose a single table for replacement.');
    const old=data[replace],d=tables[0];d.key=old?.key||'';data[replace]=d;current=replace;
  }else{
    current=data.length;data.push(...tables);
    if(!state.panels.length)firstCharts();
  }
  $('filter').value='';if(innerWidth<=860)$('sidebar').hidden=true;paint();
}
async function readFiles(files,replace=-1){
  const tables=[],errors=[];
  for(const f of files){
    $('status').textContent='Opening '+f.name;
    try{tables.push(...await MirumData.read(f))}catch(e){errors.push(f.name+' · '+e.message)}
  }
  try{accept(tables,replace)}catch(err){errors.push(err.message)}
  status();if(errors.length)modal('Files requiring attention',...errors.map(x=>el('p',x)));
}
let replace=-1;
function pick(slot=-1){
  replace=slot;$('files').multiple=slot<0;$('files').value='';$('files').click();
}
$('files').onchange=e=>readFiles([...e.target.files],replace);
$('manage').onclick=()=>{
  const items=[];
  data.forEach((d,i)=>{
    const label=el('span',(i+1)+' · '+(d?.name||'Disconnected'),'clip');label.title=label.textContent;label.style.maxWidth='300px';
    const r=row(label,sp(),button(d?'Replace':'Connect',()=>{close();pick(i)},'','outline'));
    if(d)r.append(button('Export CSV',()=>{close();csv(d,Array.from({length:d.length},(_,j)=>j))},'down'),
      button('Disconnect',()=>{close();data[i]=null;current=Math.max(0,data.findIndex(Boolean));editing=-1;paint()},'close'));
    items.push(r);
  });
  modal('Data sources',el('p','Replace a table to keep its charts and field choices. Missing fields stay visible in chart settings.'),...items,
    button('Open files',()=>{close();pick()}),button('Unload all data and keep layout',()=>{
      close();data=[];meta=null;current=0;editing=-1;paint();
    }));
};
$('details').onclick=()=>{
  const nodes=[];
  for(const [k,v] of Object.entries(meta.analyses||{})){
    const det=el('details');det.append(el('summary',k+'  ·  '+Object.keys(v.tables).length+' tables'));
    for(const w of v.warnings)det.append(el('p',w));
    const t=el('table');
    for(const [field,value] of Object.entries(v.metrics||{})){const tr=el('tr');tr.append(el('td',field),el('td',String(value)));t.append(tr)}
    det.append(t);nodes.push(det);
  }
  for(const w of meta.warnings||[])nodes.push(el('p',w));
  nodes.push(el('h3','Original inputs'),el('pre',JSON.stringify(meta.inputs||[],null,2)));
  modal('Original analysis',...nodes);
};
$('more').onclick=()=>{
  const act=(text,fn)=>button(text,()=>{close();fn()});
  modal('Workspace',act(state.dark?'Light theme':'Dark theme',()=>{record();state.dark=!state.dark;paint()}),
    act('Manage data sources',()=>$('manage').click()),
    act('Clear all charts',()=>$('clear').click()),
    act('How to use the dashboard',()=>modal('Dashboard controls',
      el('p','Open local files, then select a column or use Add chart. Drag another numeric field onto a chart to overlay a series, even from a different table.'),
      el('p','Use the settings button in each chart header to edit axes, fields, filters, grouping and statistics. Drag the left grip to reorder and the bottom right corner to resize.'),
      el('p','Drag over a plot to zoom. Double-click to reset. Linked zoom tracks matching horizontal field names and scale types.'),
      el('p','Save layout writes JSON containing chart choices, field names, titles and filter criteria. Load it with another run. Use Manage to replace tables in their numbered slots.'),
      el('p','Line and area plots above 10,000 rows retain extrema and breaks for display. Statistics and CSV exports use all matching rows. Heatmap cells combine duplicate pairs using the selected statistic.'))));
};
$('open').onclick=()=>pick();$('layoutStart').onclick=()=>$('load').click();
$('browse').onclick=()=>data.some(Boolean)?$('new').click():pick();

$('new').onclick=()=>{if(data[current])add(start(data[current]),true)};
$('side').onclick=()=>{$('sidebar').hidden=!$('sidebar').hidden;if(innerWidth<=860&&!$('sidebar').hidden){editing=-1;editor()}};
$('sync').onchange=()=>{record();state.sync=$('sync').checked};
$('clear').onclick=()=>{record();state.panels=[];editing=-1;paint()};
$('layoutName').onchange=e=>{record();state.name=e.target.value.trim()||'Untitled layout';paint()};
$('undo').onclick=()=>undo(back,forward);$('redo').onclick=()=>undo(forward,back);
$('reset').onclick=()=>paint(true);
$('save').onclick=()=>download(JSON.stringify(state,null,2)+'\n',(state.name.replace(/[^\w.-]+/g,'_')||'Mirum')+'.layout.json');
$('load').onclick=()=>{$('layoutFile').value='';$('layoutFile').click()};
$('layoutFile').onchange=async e=>{
  const f=e.target.files[0];if(!f)return;
  try{if(f.size>2000000)throw Error('Use a layout file, not a recording.');loadLayout(JSON.parse(await f.text()))}
  catch(err){note(err.message)}
};
document.addEventListener('keydown',e=>{
  if($('dialog').open)return;
  if(e.key==='Escape'){
    const big=document.querySelector('.panel.full');
    if(big)big.classList.remove('full');else {editing=-1;paint()}
  }
  if(['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName))return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();$(e.shiftKey?'redo':'undo').click()}
});
window.addEventListener('dragover',e=>{
  if(e.dataTransfer.types.includes('Files')){e.preventDefault();document.body.classList.add('dropping')}
});
window.addEventListener('dragleave',e=>{if(!e.relatedTarget)document.body.classList.remove('dropping')});
window.addEventListener('drop',e=>{
  e.preventDefault();document.body.classList.remove('dropping');
  if(e.dataTransfer.files.length)readFiles([...e.dataTransfer.files]);
});
const phone=matchMedia('(max-width: 860px)');
phone.addEventListener('change',e=>{$('sidebar').hidden=e.matches});
new ResizeObserver(()=>document.body.style.setProperty('--top',$('top').offsetHeight+'px')).observe($('top'));
async function boot(){
  if(innerWidth<=860)$('sidebar').hidden=true;
  let b=JSON.parse($('embedded').textContent);
  if(b.gzip){
    const buf=Uint8Array.from(atob(b.gzip),v=>v.charCodeAt(0));
    const stream=new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'));
    b=await new Response(stream).json();
  }
  meta=b.meta||null;
  const errors=[];
  for(const t of b.tables||[]){
    try{
      const tables=t.rows?[MirumData.fromRows(t.rows,t.name)]:MirumData.parse(t.text,t.name);
      for(const a of tables){if(t.key)a.key=t.key;data.push(a)}
    }catch(err){errors.push(t.name+' · '+err.message)}
  }
  if(b.layout)state=layout(b.layout);else firstCharts();
  paint();
  if(errors.length)modal('Tables requiring attention',...errors.map(x=>el('p',x)));
}
boot().catch(err=>{paint();modal('Unable to load dashboard',el('p',err.message))});
})();
