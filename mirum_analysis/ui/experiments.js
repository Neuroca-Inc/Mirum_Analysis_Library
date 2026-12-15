// Plans are editable in this tab. Only a deliberate queue or export writes a plan.
(()=>{
  'use strict';
  const limits = {
    ticks:['Ticks / run',1000,1,10000000], neurons:['Neurons',1000,16,1000000],
    walkers:['Walkers',1200,9,10000000], k:['Initial k',12,1,1024],
    hops:['Hops',3,1,1024], every:['Save every',100,1,10000000], keep:['Keep saves',10,1,10000]
  };
  const defaults = Object.fromEntries(Object.entries(limits).map(([k,v])=>[k,v[1]]));
  const encoder = new TextEncoder();
  const bytes = text=>encoder.encode(text).length;
  const number = n=>n.toLocaleString('en-US');
  const fresh = ()=>({label:'',seeds:'0',params:{...defaults},compare:true,
    arms:[{label:'Quiet',schedule:[]},{label:'Input',schedule:[{tick:0,text:''}]}]});
  let draft = fresh();
  const expect = (test,message)=>{if(!test)throw new Error(message)};
  function object(o,keys,label){
    expect(o && typeof o==='object' && !Array.isArray(o), 'Expected '+label+'.');
    for(const k of Object.keys(o)) expect(keys.includes(k),'Unknown '+label+' field “'+k+'”.');
  }
  function integer(n,min,max,label){
    expect((typeof n==='number'||typeof n==='string'&&/^\d+$/.test(n.trim()))&&
      Number.isSafeInteger(+n)&&+n>=min&&+n<=max,label+' must be an integer from '+number(min)+' to '+number(max)+'.');
    return +n;
  }
  function seedsOf(value){
    expect(typeof value==='string'||Array.isArray(value),'Enter a list of seeds.');
    const seeds = Array.isArray(value)?value:value.trim().split(/[\s,]+/).filter(Boolean);
    expect(seeds.length>0,'Enter a seed or a list of seeds.');
    expect(seeds.length<=32,'A batch can include at most 32 model runs.');
    const nums=seeds.map(n=>integer(n,0,4294967295,'Seed'));
    expect(new Set(nums).size===nums.length,'Use each seed once.');
    return nums;
  }
  function compile(raw){
    object(raw,['label','seeds','params','compare','arms'],'plan');
    const validLabel = text=>typeof text==='string'&&text.trim()&&!/[\x00-\x1f\ud800-\udfff]/u.test(text)&&text.trim().length<=52;
    expect(validLabel(raw.label),'Name the experiment using 1–52 characters.');
    const seeds=seedsOf(raw.seeds), params={};
    object(raw.params,Object.keys(limits),'parameters');
    for(const [key,[name,initial,min,max]] of Object.entries(limits))
      params[key]=integer(raw.params[key]===undefined?initial:raw.params[key],min,max,name);
    expect(params.k<params.neurons,'Initial k must be smaller than the neuron count.');
    expect(Array.isArray(raw.arms)&&raw.arms.length>=1&&raw.arms.length<=8,'Choose 1–8 conditions.');
    expect(seeds.length*raw.arms.length<=32,'Reduce the number of seeds or conditions to stay within 32 runs.');
    expect(typeof raw.compare==='boolean','Set compare to true or false.');
    expect(!raw.compare||raw.arms.length>1,'A comparison needs two or more conditions.');
    const names=new Set();
    const arms=raw.arms.map((a,i)=>{
      const name='Condition '+(i+1);
      object(a,['label','schedule'],name);
      expect(validLabel(a.label),name+' needs a name of 1–52 characters.');
      const label=a.label.trim().replace(/\s+/g,' ');
      expect(!names.has(label.toLowerCase()),'Give each condition a distinct name.');
      names.add(label.toLowerCase());
      expect(Array.isArray(a.schedule)&&a.schedule.length<=4096,name+' requires a schedule with at most 4,096 inputs.');
      let size=0;
      const schedule=a.schedule.map((v,j)=>{
        const item=label+' · input '+(j+1);
        object(v,['tick','text'],item);
        const tick=integer(v.tick,0,params.ticks-1,item+' tick');
        expect(typeof v.text==='string'&&v.text.length>0,item+' needs text. Remove the row for silence.');
        expect(!/[\ud800-\udfff]/u.test(v.text),item+' has invalid Unicode.');
        const n=bytes(v.text);
        expect(n<=65536,item+' exceeds 65,536 UTF-8 bytes.');
        size+=n;
        return {tick,text:v.text};
      }).sort((x,y)=>x.tick-y.tick);
      expect(size<=1048576,label+' exceeds 1 MiB of scheduled text.');
      return {label,schedule};
    });
    const spec={label:raw.label.trim().replace(/\s+/g,' '),seeds,params,arms,compare:raw.compare};
    expect(bytes(JSON.stringify(spec))<=10*1024*1024,'The encoded plan exceeds 10 MiB.');
    return spec;
  }
  function el(tag,cls='',text=''){
    const n=document.createElement(tag); if(cls)n.className=cls; n.textContent=text;return n;
  }
  function button(name,action,cls='',title=name){
    const b=el('button',cls,name); b.type='button'; b.title=title;b.setAttribute('aria-label',title);b.onclick=action;return b;
  }
  function input(id,label,value,type='text'){
    const n=el('input');n.type=type;n.value=value;n.autocomplete='off';n.setAttribute('aria-label',label);
    if(id)n.id='experiment-'+id;return n;
  }
  function field(text,n){const box=el('label','xp-field',text);box.append(n);return box}
  function normal(raw){const plan=compile(raw);plan.seeds=plan.seeds.join(', ');return plan}
  window.experimentView=function(target,preset={}){
    const studio=window.MirumStudio;
    if(preset && preset.arms){try{draft=normal(preset)}catch(e){studio.error(e)}}
    const root=el('div','xp-studio');
    target.replaceChildren(root);
    let pending=false;
    function draw(){
      const plan=draft;
      const toolbar=el('div','xp-toolbar'),body=el('div','xp-body');
      const setup=el('div','xp-setup xp-card'),right=el('div','xp-right');
      const lanes=el('div','xp-lanes'),line=el('div','xp-timeline xp-card');
      const timeline=el('div','xp-graphic'),ruler=el('div','xp-ruler');
      const summary=el('div','xp-total'),status=el('div','xp-status');
      status.setAttribute('role','status');
      const download=button('Export plan',save,'outline'),upload=el('input');
      upload.hidden=true;upload.type='file';upload.accept='.json,application/json';
      upload.onchange=async()=>{
        const f=upload.files[0];upload.value='';if(!f)return;
        try{
          expect(f.size<=10*1024*1024,'Choose a JSON plan of at most 10 MiB.');
          const loaded=normal(JSON.parse(await f.text()));
          draft=loaded;draw();
        }catch(e){studio.error(e)}
      };
      const queue=button('Queue experiment',submit,'solid');queue.id='experiment-run';
      const title=el('h1','','Experiment designer');
      toolbar.append(title,button('New plan',()=>{draft=fresh();draw()}),
        button('Import plan',()=>upload.click(),'outline'),download,upload,queue);
      function save(){
        try{
          const spec=compile(plan),a=el('a');
          let data=JSON.stringify(spec,null,2)+'\n';
          if(bytes(data)>10*1024*1024)data=JSON.stringify(spec);
          a.href=URL.createObjectURL(new Blob([data],{type:'application/json'}));
          a.download=(spec.label.replace(/[^a-z0-9_.-]+/gi,'_')||'Mirum')+'.plan.json';
          a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
        }catch(e){studio.error(e)}
      }
      async function submit(){
        if(pending)return;
        try{
          const spec=compile(plan);
          pending=true;queue.disabled=true;queue.textContent='Queuing…';
          await studio.experiment(spec);
        }catch(e){studio.error(e)}
        finally{pending=false;update()}
      }
      const titleField=input('label','Experiment name',plan.label);
      titleField.maxLength=52;titleField.placeholder='Experiment name';
      titleField.oninput=()=>{plan.label=titleField.value;update()};
      const seeds=input('seeds','Seeds',plan.seeds);seeds.placeholder='Comma-separated integers';
      seeds.oninput=()=>{plan.seeds=seeds.value;update()};
      const grid=el('div','xp-values');
      for(const [key,[name,_,min,max]] of Object.entries(limits)){
        const n=input(key,name,plan.params[key],'number');n.min=min;n.max=max;n.step=1;
        n.oninput=()=>{plan.params[key]=n.value;update()};
        grid.append(field(name,n));
      }
      const opt=el('label','xp-compare'),check=el('input');
      check.type='checkbox';check.id='experiment-compare';check.checked=plan.compare;
      check.onchange=()=>{plan.compare=check.checked;update()};
      opt.append(check,'Compare each condition to the first');
      setup.append(el('h2','','Shared settings'),field('Experiment name',titleField),field('Seeds · comma separated',seeds),
        grid,opt,el('div','xp-caption','One Germ per seed. Each condition starts from that same birth configuration.'));
      const panelTitle=el('div','xp-row');
      const ticksLabel=el('span','xp-axis');panelTitle.append(el('h2','','Input schedule'),ticksLabel);
      line.append(panelTitle,timeline,ruler);
      const heading=el('div','xp-row xp-subhead'),addArm=button('+ Condition',()=>{
        let i=plan.arms.length+1;while(plan.arms.some(a=>a.label==='Condition '+i))i++;
        plan.arms.push({label:'Condition '+i,schedule:[]}); redraw();
        lanes.lastElementChild.querySelector('input').focus();
      },'outline','Add condition');
      heading.append(el('h2','','Conditions'),el('span','xp-caption','Tick 0 is the first update.'),addArm);
      const execution=el('div','xp-summary xp-card');
      execution.append(el('h2','','Queue preview'),summary,status);
      if(!studio.connected||!studio.runtime){
        execution.append(el('div','xp-caption xp-offline',studio.connected?
          'Connect Mirum by starting with --runtime PATH. You can save plans now.':
          'Start the local dashboard with python3 -B start.py --browser and connect Mirum to queue runs.'));
      }
      right.append(execution,line,heading,lanes);body.append(setup,right);root.replaceChildren(toolbar,body);
      // Bound the number of DOM controls even when all eight schedules are full.
      const pageSize=32,pages=new WeakMap();
      function redraw(){
        lanes.replaceChildren();
        plan.arms.forEach((a,i)=>{
          const section=el('div','xp-card xp-arm'),head=el('div','xp-arm-head');
          const name=input('','Condition '+(i+1)+' name',a.label);name.maxLength=52;name.className='experiment-arm';
          name.oninput=()=>{a.label=name.value;update()};
          const plus=button('+ Input',()=>{
            const last=a.schedule.at(-1),end=Math.max(0,Number(plan.params.ticks)-1);
            pages.set(a,Math.floor(a.schedule.length/pageSize));
            a.schedule.push({tick:last?Math.min((Number(last.tick)||0)+1,end):0,text:''});
            redraw();lanes.children[i].querySelector('.xp-event:last-child textarea').focus();
          },'outline','Add text to condition '+(i+1));
          plus.disabled=a.schedule.length>=4096;
          head.append(el('span','xp-index',String.fromCharCode(65+i)),name);
          if(i===0)head.append(el('span','xp-base','Baseline'));
          else head.append(button('Set baseline',()=>{
            plan.arms.unshift(...plan.arms.splice(i,1));redraw();
          },'xp-switch','Use condition '+(i+1)+' as baseline'));
          const del=button('×',()=>{
            plan.arms.splice(i,1);if(plan.arms.length===1)plan.compare=false;redraw();
          },'xp-delete','Remove condition '+(i+1));
          del.disabled=plan.arms.length===1;
          head.append(plus,del);section.append(head);
          if(!a.schedule.length)section.append(el('div','xp-caption xp-quiet','Quiet · no external input'));
          const pageCount=Math.ceil(a.schedule.length/pageSize);
          const page=Math.max(0,Math.min(pages.get(a)||0,pageCount-1)),from=page*pageSize;
          if(pageCount>1){
            const bar=el('div','xp-pages'),range=el('select');
            range.setAttribute('aria-label','Inputs shown for condition '+(i+1));
            for(let p=0;p<pageCount;p++){
              const first=p*pageSize,last=Math.min(a.schedule.length,first+pageSize);
              range.append(el('option','','Inputs '+(first+1)+'–'+last+' of '+a.schedule.length));
            }
            range.selectedIndex=page;
            const move=p=>{pages.set(a,p);redraw();lanes.children[i].querySelector('select').focus()};
            range.onchange=()=>move(range.selectedIndex);
            const prev=button('‹',()=>move(page-1),'outline','Previous inputs'),next=button('›',()=>move(page+1),'outline','Next inputs');
            prev.disabled=page===0;next.disabled=page===pageCount-1;
            bar.append(prev,range,next);section.append(bar);
          }
          a.schedule.slice(from,from+pageSize).forEach((event,index)=>{
            const j=from+index;
            const r=el('div','xp-event'),id='condition '+(i+1)+', input '+(j+1);
            const n=input('','Tick for '+id,event.tick,'number');n.min=0;n.step=1;n.className='experiment-tick';
            n.oninput=()=>{event.tick=n.value;update()};
            const text=el('textarea','experiment-text');text.rows=1;text.value=event.text;
            text.setAttribute('aria-label','Text for '+id);text.placeholder='Text to offer at this tick';
            text.oninput=()=>{event.text=text.value;update()};
            const tickWrap=el('label','xp-tick','Tick');tickWrap.append(n);
            r.append(tickWrap,text,button('×',()=>{a.schedule.splice(j,1);redraw()},'xp-delete','Remove '+id));
            section.append(r);
          });
          lanes.append(section);
        });
        check.checked=plan.compare;check.disabled=plan.arms.length===1;
        addArm.disabled=plan.arms.length>=8;update();
      }
      function update(){
        const t=Number(plan.params.ticks),validTicks=Number.isSafeInteger(t)&&t>0&&t<=limits.ticks[3];
        const end=validTicks?t-1:0;
        ticksLabel.textContent=(validTicks?number(t):'—')+' ticks per run';
        ruler.replaceChildren(el('span','','0'),el('span','',validTicks?number(end):'—'));
        for(const n of lanes.querySelectorAll('.experiment-tick')) n.max=end;
        timeline.replaceChildren();
        let offers=0;
        plan.arms.forEach((a,i)=>{
          const row=el('div','xp-lane'),track=el('div','xp-track'),name=el('span','xp-lane-name',a.label||'Unnamed');
          name.title=name.textContent;
          const positions=new Map();
          for(const e of a.schedule){
            const offset=Number(e.tick);
            if(validTicks&&e.tick!==''&&Number.isInteger(offset)&&offset>=0&&offset<=end){
              const percent=Math.round(offset/Math.max(1,end)*1000)/10;
              positions.set(percent,offset);
            }
          }
          for(const [pct,offset] of positions){
            const dot=el('i');dot.style.left=pct+'%';dot.title='Tick '+number(offset);track.append(dot);
          }
          offers+=a.schedule.length;
          row.append(name,track,el('span','xp-count',a.schedule.length?number(a.schedule.length)+' input'+(a.schedule.length===1?'':'s'):'Quiet'));
          timeline.append(row);
        });
        let count=null;
        try{count=seedsOf(plan.seeds).length}catch{}
        const total=count*plan.arms.length;
        summary.replaceChildren();
        const metric=(label,n)=>{const c=el('div');c.append(el('b','',n==null?'—':number(n)),el('span','',label));summary.append(c)};
        metric('Model runs',count?total:null);
        metric('Comparisons',count?plan.compare?total-count:0:null);
        metric('Total ticks',validTicks&&count?t*total:null);
        metric('Text inputs',count?offers*count:null);
        let error='';
        try{compile(plan)}catch(e){error=e.message}
        status.textContent=error;
        if(!pending)queue.textContent='Queue experiment';
        queue.disabled=pending||!!error||!studio.connected||!studio.runtime;
        download.disabled=!!error;
      }
      redraw();
    }
    draw();
  };
})();
