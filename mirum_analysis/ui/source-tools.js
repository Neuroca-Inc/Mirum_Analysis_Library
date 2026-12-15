(() => {
 const el = id => document.getElementById(id);
 const rows = JSON.parse(el('catalog').textContent);
 const create = (tag, value) => {const n=document.createElement(tag); if(value!=null)n.textContent=value;return n;};
 const quote = value => "'" + value.replaceAll("'", "'\"'\"'") + "'";
 for(const repo of [...new Set(rows.map(r=>r.repo))].sort()) {
   const o=create('option',repo);o.value=repo;el('repo').append(o);
 }
 function draw() {
   const tokens=el('filter').value.trim().toLowerCase().split(/\s+/);
   const repo=el('repo').value;
   const matches=rows.filter(r=>(!repo||r.repo===repo)&&tokens.every(t=>(r.file+' '+(r.summary||'')).toLowerCase().includes(t)));
   el('count').textContent=matches.length+' / '+rows.length;
   const fragment=document.createDocumentFragment();
   for(const r of matches) {
     const details=create('details'), title=create('summary',r.file.split('/').at(-1));
     details.append(title,create('p',r.file),create('p',r.summary||'Original source imported at its recorded revision.'));
     if(r.syntax_error)details.append(create('p','Original parser error: '+r.syntax_error+'; search for syntax-only repair.'));
     if(r.repair)details.append(create('p',r.repair));
     if(r.imports?.length) details.append(create('p','Imports: '+r.imports.join(', ')));
     if(r.flags?.length) details.append(create('p','Discovered flags: '+r.flags.join(' ')));
     if(r.path_bindings?.length)details.append(create('p','Historical paths: '+r.path_bindings.join(', ')));
     const cmd='python -B -m mirum_analysis source info '+quote(r.file);
     const pair=create('pre',cmd);
     const btn=create('button','Copy inspect command');
     btn.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(cmd);btn.textContent='Copied';}catch{const sel=window.getSelection();sel.selectAllChildren(pair);}});
     details.append(pair,btn);
     if(!r.syntax_error && /\.(py|sh|r|jl|pl|js)$/i.test(r.file)) {
       details.append(create('pre','python -B -m mirum_analysis source run '+quote(r.file)+' --work /path/to/new-output -- [original arguments]'));
       if(location.protocol==='http:' && location.hostname==='127.0.0.1') {
         const panel=create('details');panel.append(create('summary','Run in Mirum job queue'));
         panel.append(create('p','Use an array with one string per original argument. Inputs must be inside the workspace or a folder registered with --input. Write to relative paths under the new job folder.'));
         const args=create('textarea');args.value='[]';args.rows=4;args.cols=56;args.setAttribute('aria-label','Original arguments as JSON array');
         const bindings=create('textarea');bindings.value='{}';bindings.rows=2;bindings.cols=56;bindings.setAttribute('aria-label','Historical path bindings as JSON object');
         const status=create('p');status.setAttribute('role','status');
         const launch=create('button','Queue original tool');
         launch.addEventListener('click',async()=>{
           try {
             const arguments_=JSON.parse(args.value), bindings_=JSON.parse(bindings.value);
             if(!Array.isArray(arguments_) || !bindings_ || typeof bindings_!=='object' || Array.isArray(bindings_)) throw Error('Use a JSON array for arguments and a JSON object for bindings.');
             launch.disabled=true;
             const res=await fetch('source-tool',{method:'POST',headers:{'Content-Type':'application/json','X-Mirum-Client':'studio'},body:JSON.stringify({tool:r.file,arguments:arguments_,bindings:bindings_})});
             const data=await res.json();if(!res.ok) throw Error(data.error||'The tool could not be queued');
             const link=create('a',' Open the dashboard Jobs tab.');link.href='index.html#jobs';
             status.replaceChildren(document.createTextNode('Queued. Job '+data.ids[0]+'.'),link);
           } catch(e) {status.textContent=e.message || String(e);}
           finally {launch.disabled=false;}
         });
         const label=create('label','Original arguments');label.append(args);
         const b=create('label','Optional exact path bindings');b.append(bindings);
         panel.append(label,b,launch,status);details.append(panel);
       }
     }
     fragment.append(details);
   }
   el('rows').replaceChildren(fragment);
 }
 el('filter').addEventListener('input',draw);el('repo').addEventListener('change',draw);draw();
})();
