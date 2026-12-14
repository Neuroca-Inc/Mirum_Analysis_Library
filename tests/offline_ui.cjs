/* Test the report's local UI code with an in-memory DOM. No web connections. */
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
function test(page){
  const html=fs.readFileSync(page,'utf8');
  const els={};
  const calls=[];
  class Element{
    constructor(tag){this.tag=tag;this.value='';this.children=[];this.textContent='';this.clientWidth=680}
    get childElementCount(){return this.children.length}
    append(node){this.children.push(node)}
    replaceChildren(){this.children=[]}
    add(opt){if(!this.children.length)this.value=opt.value;this.append(opt)}
    getBoundingClientRect(){return {left:0}}
    getContext(){return new Proxy({}, {get:(p,k)=> (...args)=>{calls.push([k,...args]);for(let a of args)if(typeof a==='number')assert(Number.isFinite(a))}})}
  }
  for (let [,id] of html.matchAll(/ id="([\w-]+)"/g))els[id]=new Element(id);
  const series=html.match(/<script id="series" type="application\/json">(.+?)<\/script>/);
  if(series)els.series.textContent=series[1];
  const canvas=new Element("canvas");
  const context={document:{getElementById:id=>els[id], createElement:name=>new Element(name),querySelector:q=>canvas},
    window:{addEventListener(){},devicePixelRatio:1},Option:class{constructor(name,value){this.value=value}}};
  if(els.role){els.role.append({});els.family.append({});els.role.value='analysis';}
  for (let [,script] of html.matchAll(/<script>([\s\S]*?)<\/script>/g)){
    vm.runInNewContext(script,context,{timeout:5000});
  }
  if(els.catalog){
    assert.equal(els.catalog.childElementCount,88);
    els.aliases.checked=true;els.aliases.oninput();
    assert.equal(els.catalog.childElementCount,160);
    els.role.value='';els.role.oninput();assert.equal(els.catalog.childElementCount,497);
    els.term.value='criticality';els.term.oninput();
    assert(els.catalog.childElementCount>0 && els.catalog.childElementCount<497);
    for(let item of els.recipe.children){
      els.recipe.value=item.value;els.recipe.onchange();
      assert(els.commands.textContent.startsWith('python -m mirum_analysis '));
    }
    console.log('Catalog filters, aliases and '+els.recipe.children.length+' recipes passed');
  }
  if(series){
    for (let item of els.seriesChoice.children){
      els.seriesChoice.value=item.value;els.seriesChoice.onchange();
      canvas.onpointermove({clientX:388,type:'pointermove'});
      assert(els.point.textContent.startsWith('Tick '));
    }
    assert(calls.length>0);
    console.log(els.seriesChoice.children.length+' signal selectors and pointer lookups passed');
  }
}
test('START.html');
test('evidence/rc1/report.html');
