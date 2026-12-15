// Each panel uses one table, with optional extra traces from other tables.
const Charts = (()=>{
  'use strict';
  const types={line:'Line',dots:'Scatter',area:'Area',bar:'Bar',hist:'Histogram',box:'Box plot',heat:'Heatmap',space:'3D scatter',metric:'Statistic',table:'Table'};
  const multi=k=>['line','dots','area','bar','hist','box'].includes(k);
  const xy=k=>['line','dots','area','bar','heat','space'].includes(k);
  const fmt=n=>Number.isFinite(n)?Number(n.toPrecision(6)).toLocaleString('en-US',{maximumSignificantDigits:6}):'—';
  const safe=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\$/g,'＄');
  const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  const pretty=s=>String(s).replace(/_/g,' ');
  function select(d,p){
    if(p.filter&&!d.fields.includes(p.filter))throw Error('Filter column missing · '+p.filter);
    const out=[];
    for(let i=0;i<d.length;i++){
      const v=d.columns[p.filter]?.[i],n=Number(p.value);
      if(!p.filter || (p.op==='!='?String(v)!==p.value:p.op==='≥'?Number.isFinite(v)&&v>=n:
          p.op==='≤'?Number.isFinite(v)&&v<=n:String(v)===p.value))out.push(i);
    }
    if(!out.length) throw Error('No rows match this filter');
    return out;
  }
  function metric(values,op){
    if(!values.length)return null;
    if(op==='count')return values.length;
    if(op==='min')return values.reduce((a,b)=>Math.min(a,b));
    if(op==='max')return values.reduce((a,b)=>Math.max(a,b));
    if(op==='last')return values.at(-1);
    if(op==='median'){
      const a=[...values].sort((a,b)=>a-b),n=a.length;
      return (a[Math.floor((n-1)/2)]+a[Math.floor(n/2)])/2;
    }
    const sum=values.reduce((a,b)=>a+b,0);
    return op==='sum'?sum:sum/values.length;
  }
  function sheet(g,d,ids){
    let page=0;
    const list=el('div',null,'sheet'),nav=el('div',null,'row pager'),cap=el('span',null,'sub mono'),
          prev=el('button','Previous'),next=el('button','Next');
    const refresh=()=>{
      const t=el('table'),h=el('tr');for(const f of d.fields)h.append(el('th',f));
      t.append(h);
      for(const i of ids.slice(page*75,page*75+75)){
        const r=el('tr');
        for(const f of d.fields){const v=d.columns[f][i],cell=el('td',v??'—');cell.title=v??'';r.append(cell);}
        t.append(r);
      }
      list.replaceChildren(t);list.scrollTop=0;cap.textContent=(1+page*75)+'–'+Math.min(ids.length,(page+1)*75)+' / '+ids.length;
      prev.disabled=page===0;next.disabled=(page+1)*75>=ids.length;
    };
    prev.onclick=()=>{page--;refresh()};next.onclick=()=>{page++;refresh()};
    nav.append(cap,el('span','','spacer'),prev,next);g.append(list,nav);refresh();
  }
  // Preserve extrema and breaks for long ordered lines. Other statistics use full rows.
  function envelope(ids,column){
    if(ids.length<=10000)return ids;
    const result=[],step=Math.ceil(ids.length/2400);
    for(let i=0;i<ids.length;i+=step){
      let lo=-1,hi=-1,missing=-1,j=i;
      for(;j<Math.min(i+step,ids.length);j++){
        const v=column[ids[j]];
        if(v==null){missing=j;continue;}
        if(lo<0||v<column[ids[lo]])lo=j;
        if(hi<0||v>column[ids[hi]])hi=j;
      }
      for(const k of [...new Set([i,lo,hi,missing,j-1])].filter(k=>k>=0).sort((a,b)=>a-b))result.push(ids[k]);
    }
    return result;
  }
  function pivot(d,p,ids,scale){
    const x=[],y=[],grid=new Map(),ys=new Set();
    for(const i of ids){
      const a=p.x?d.columns[p.x][i]:i,b=d.columns[p.y][i],v=d.columns[p.z][i];
      if(a==null||b==null||!Number.isFinite(v))continue;
      if(!grid.has(a)){grid.set(a,new Map());x.push(a);}
      if(!ys.has(b)){ys.add(b);y.push(b);}
      const row=grid.get(a);if(!row.has(b))row.set(b,[]);
      row.get(b).push(v);
    }
    if(!x.length)throw Error('No numeric values for heatmap');
    if(x.length*y.length>250000)throw Error('Choose lower-cardinality axes or filter the rows');
    for(const dim of [x,y])if(dim.every(Number.isFinite))dim.sort((a,b)=>a-b);
    return {type:'heatmap',x:x.map(v=>typeof v==='string'?safe(v):v),y:y.map(v=>typeof v==='string'?safe(v):v),
      z:y.map(b=>x.map(a=>metric(grid.get(a).get(b)||[],p.stat))),
      colorscale:scale,colorbar:{thickness:9,len:.94,xpad:4,tickfont:{size:10}},
      hoverongaps:false,hovertemplate:'%{x} · %{y}<br>'+safe(p.stat)+' '+safe(p.z)+' = %{z:.6g}<extra></extra>'};
  }
  // Keep a measured field's color stable when panels, labels or sources change.
  const signals = new Map();
  for(const [role, names] of Object.entries({
    synapses:['active_synapses','synapses','active_edges'],
    cycles:['complexity_cycles','cycles','cycle_hits','complexity'],
    avgw:['avg_weight','avg_w','avgw'],
    b1z:['b1_z','b1z'],
    components:['cohesion_components','components','components_lb'],
    valence:['sie_valence_01','sie_valence','sie_runtime_valence_01','valence_legacy_01','valence'],
    valence2:['sie_v2_valence_01','sie_v2_valence','sie_v2_cached_valence_01','sie_v2','valence_01'],
    entropy:['connectome_entropy','entropy']
  })) for(const name of names)signals.set(name,role);
  const roleFor=key=>signals.get(String(key).trim().toLowerCase().replace(/[ .-]+/g,'_'));
  function show(g,p,get,link){
    const d=get(p);
    if(!d)throw Error('Load table '+(p.key||p.s+1)+' or choose a source');
    const ids=select(d,p);
    if(p.kind==='table'){sheet(g,d,ids);return;}
    if(!d.fields.includes(p.y))throw Error('Choose a Y field · '+(p.y||'missing column'));
    if(!d.numeric.includes(p.y)&&p.kind!=='heat')throw Error('Select a numeric value');
    if(xy(p.kind)&&p.x&&!d.fields.includes(p.x))throw Error('X column missing · '+p.x);
    if(['space','heat'].includes(p.kind)&&!d.numeric.includes(p.z))throw Error('Choose a numeric Z field');
    if(p.kind==='metric'){
      const values=ids.map(i=>d.columns[p.y][i]).filter(Number.isFinite);
      const box=el('div',null,'kpi');box.append(el('strong',fmt(metric(values,p.stat))),el('span',p.stat+' · '+fmt(values.length)+' observations'));g.append(box);return;
    }
    const css=getComputedStyle(document.body),c=n=>css.getPropertyValue('--'+n).trim();
    const ink=c('ink'),paper=c('paper'),plot=c('plot'),grid=c('grid'),dim=ink;
    const palette=['b1z','synapses','valence','entropy','valence2','components','avgw','cycles'];
    const reserved=new Set([p,...p.extra].map(s=>roleFor(s.y)).filter(Boolean));
    const painted=new Set();
    function traceColor(key){
      const field=roleFor(key);
      let role=field&&!painted.has(field)?field:null;
      if(!role)role=palette.find(r=>!painted.has(r)&&!reserved.has(r))||
                    palette.find(r=>!painted.has(r))||palette[traces.length%palette.length];
      painted.add(role);
      return c(role);
    }
    const styles=['solid','solid','dash','dot','dashdot','longdash'];
    const label=s=>({text:safe(pretty(s)),font:{size:10,color:dim},standoff:5});
    const axis=(name,log=false)=>({title:label(name),automargin:true,nticks:6,tickfont:{size:10,color:dim},
      gridcolor:p.grid?grid:'rgba(0,0,0,0)',showgrid:p.grid,zeroline:false,showline:false,...(log?{type:'log'}:{})});
    const L={paper_bgcolor:paper,plot_bgcolor:plot,autosize:true,margin:{l:38,r:16,t:8,b:34},
      font:{family:'Arial, sans-serif',size:11,color:ink},separators:'.,',hovermode:'closest',
      hoverlabel:{bgcolor:paper,bordercolor:grid,font:{color:ink,size:11}},showlegend:false,
      xaxis:axis(p.xLabel||p.x||'row',p.logX),yaxis:axis(p.yLabel||p.y,p.logY),
      legend:{orientation:'h',x:0,y:1.02,yanchor:'bottom',font:{size:10},itemwidth:30},barmode:'group'};
    const traces=[];
    if(p.kind==='heat'){
      traces.push(pivot(d,p,ids,[[0,grid],[.38,c('synapses')],[.72,c('b1z')],[1,c('valence')]]));
    }else{
      function one(src,series,ix,name,extra){
        if(!src||!src.numeric.includes(series.y)||(xy(p.kind)&&series.x&&!src.fields.includes(series.x)))
          throw Error('Rebind the missing series · '+series.y);
        const n=traces.length;
        const colour=traceColor(p.group&&!extra?name:series.y);
        if(p.kind==='line'||p.kind==='area')ix=envelope(ix,src.columns[series.y]);
        const x=ix.map(i=>series.x?src.columns[series.x][i]:i).map(v=>typeof v==='string'?safe(v):v);
        const y=ix.map(i=>src.columns[series.y][i]);
        const tr={name:safe(name),x,y,type:'scatter',mode:p.kind==='dots'?'markers':'lines',
          connectgaps:false,line:{color:colour,width:p.weight,dash:styles[n%styles.length],simplify:false},
          marker:{size:p.size,color:colour,opacity:.78,symbol:['circle','diamond','square','cross'][n%4]}};
        if(p.kind==='area'){tr.fill='tozeroy';tr.fillcolor='rgba('+colour.slice(1).match(/../g).map(x=>parseInt(x,16)).join(',')+',.18)';}
        if(p.kind==='hist'){
          tr.type='histogram';tr.x=y;delete tr.y;tr.nbinsx=p.bins;tr.opacity=.75;L.barmode='overlay';
          L.xaxis.title=label(p.xLabel||p.y);L.yaxis.title=label(p.yLabel||'count');
        }
        if(p.kind==='bar'){tr.type='bar';tr.marker.opacity=.87;}
        if(p.kind==='box'){tr.type='box';delete tr.x;tr.boxpoints='outliers';L.xaxis.title=label(p.xLabel||'');}
        if(p.kind==='space'){
          tr.type='scatter3d';tr.mode='markers';tr.z=ix.map(i=>src.columns[p.z][i]);
          L.scene={xaxis:L.xaxis,yaxis:L.yaxis,zaxis:axis(p.z),bgcolor:plot};
          L.margin={l:0,r:0,t:0,b:0};delete L.xaxis;delete L.yaxis;
        }
        if(extra&&series.right&&xy(p.kind)){
          tr.yaxis='y2';L.yaxis2={...axis(series.y),side:'right',overlaying:'y',showgrid:false};
        }
        traces.push(tr);
      }
      if(p.group&&multi(p.kind)){
        if(!d.fields.includes(p.group))throw Error('Group column missing');
        const groups=new Map();
        for(const i of ids){
          const name=d.columns[p.group][i]??'∅';
          if(!groups.has(name))groups.set(name,[]);
          if(groups.size>24)throw Error('More than 24 groups · filter the table or choose another field');
          groups.get(name).push(i);
        }
        for(const [name,indices] of groups)one(d,p,indices,String(name),false);
      }else one(d,p,ids,p.label||((p.extra.length&&multi(p.kind))?(p.s+1)+' · '+p.y:p.y),false);
      if(multi(p.kind))for(const e of p.extra){
        const src=get(e);
        if(!src)throw Error('Load source for '+e.y);
        one(src,e,select(src,e),e.label||((e.s+1)+' · '+e.y),true);
      }
      L.showlegend=p.legend&&traces.length>1;
    }
    const cfg={displayModeBar:false,displaylogo:false,responsive:false,scrollZoom:false,doubleClick:'reset',showTips:false};
    return Plotly.newPlot(g,traces,L,cfg).then(()=>{
      if(!g.isConnected)return;
      g.on('plotly_relayout',evt=>link(g,p,evt));
    });
  }
  return {types,multi,xy,pretty,show,select,fmt};
})();
