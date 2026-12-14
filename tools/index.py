"""Generate the private offline catalog. Run in the package root."""
from pathlib import Path
from mirum_analysis.report import shell,encoded
from mirum_analysis.catalog import search
from mirum_analysis.engine import INSTRUMENTS

source=list(search(all_paths=True))
ui=r'''
<style>
.hero{display:grid;grid-template-columns:1.15fr 1fr;gap:20px;margin:27px 0 19px}
.block{padding:26px;border-radius:12px;background:#123940;color:white}
.block p{color:#cee4da}.block a{color:#89ead1} .block h2{font-size:24px}
.block .stat{background:#1b474d;color:white}.block .stat small{color:#b0d9d0}
.block .stats{grid-template-columns:repeat(3,1fr)}.block .eyebrow{color:#83d9c0}
.intro{padding:10px 0 0}.intro h1{font-size:clamp(30px,4vw,48px);line-height:1.07}
.intro p{max-width:495px;font-size:16px;line-height:1.55}
.actions{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0}
.actions a{color:white;background:#0a6f64;display:inline-block;font-size:14px;padding:10px 16px;border-radius:6px;text-decoration:none}
.actions a.alt{background:#e2ece6;color:#185449}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(258px,100%),1fr));gap:12px;margin:15px 0}
.cards>div{border:1px solid #d5e2dd;border-radius:9px;padding:16px}.cards p{font-size:14px;margin-bottom:0}
.filters{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:20px 0 12px}.filters input[type=search]{flex:1 1 230px}
label{font-size:13px}#matches{font:13px monospace;color:#3d625d}#catalog summary{overflow-wrap:anywhere}
.badge{font:12px monospace;color:#17675d;margin-right:10px;background:#ebf3ef;padding:4px 7px;border-radius:4px;display:inline-block}
#catalog pre{white-space:pre-wrap}#commands{margin:13px 0 0}#recipe{max-width:100%}
@media(max-width:810px){.hero{grid-template-columns:1fr}.block{padding:17px}}
</style>
<div class="hero">
<div class="intro"><div class="eyebrow">Research instruments &nbsp; / &nbsp; v1.0.0</div>
<h1>Mirum Analysis Library</h1>
<p>Inspect a recording, compare two runs or recover a historical calculation. All analysis runs offline against recorded data.</p>
<div class="actions"><a href="#use">Analyze a run</a><a class="alt" href="#archive">Find an original tool</a></div>
<div class="nav"><a href="README.md">Guide</a><a href="docs/standard.md">Analysis standard</a><a href="docs/validation.md">Verification</a></div></div>
<div class="block"><div class="eyebrow">Mirum v0.6.0-rc.1 &nbsp; / &nbsp; reference</div>
<h2>One run across two sessions</h2>
<div class="stats"><div class="stat"><small>Ticks</small><b>1,000</b></div><div class="stat"><small>Firings</small><b>10,843</b></div><div class="stat"><small>Launches</small><b>97,587</b></div></div>
<p>The tick, pulse, motor and checkpoint records agreed on all 21 shared checks.</p>
<a href="evidence/rc1/report.html">Explore the recorded signals →</a></div></div>
<section id="use"><div class="stack"><h2>Run an analysis</h2><select id="recipe" aria-label="Choose example"></select></div>
<p>Choose a workflow and run the command from the extracted folder. Python 3.11+ with NumPy and SciPy is required. Each command needs a fresh destination.</p>
<pre id="commands"></pre>
<div class="stack"><button id="copy">Copy command</button><a href="evidence/withdrawal/report.html">Compare stock and withdrawal</a><a href="evidence/response/report.html">Inspect all-cell response</a></div>
<details><summary>Native instruments and coverage</summary><div class="cards" id="native"></div></details></section>
<section><div class="eyebrow">Historical audit &nbsp; / &nbsp; Aura</div><h2>Why the O-information sign changed</h2>
<p>On the first 150-tick window, the archived estimate was −26.239 nats. Restoring a missing joint entropy term while holding the regularization fixed gave +1.469 nats. The full correction also accounts for scale, singular channels and time gaps.</p>
<a href="docs/validation.md">Read the audit</a> &nbsp;·&nbsp; <a href="evidence/information_replay.json">Inspect the replay</a></section>
<section id="archive"><h2>Original source catalog</h2>
<p>Search filenames, purposes, flags or SHA-256 values. The 88 distinct analysis sources include older, study-specific methods. Entries preserve historical code and identify dependencies.</p>
<div class="filters"><input type="search" id="term" aria-label="Search catalog" placeholder="Try entropy, recurrence, UTD…">
<select id="family" aria-label="Family"><option value="">All families</option></select>
<select id="role" aria-label="Role"><option value="analysis">Analysis</option><option value="">All roles</option></select>
<label><input type="checkbox" id="aliases">Show copies</label></div>
<p id="matches" aria-live="polite"></p>
<details><summary>How to restore sources</summary><p>Use a fresh folder. Review scripts and their dependencies before executing original code. The first command restores the archived dashboard too.</p>
<pre>python -m mirum_analysis restore -o originals
python -m mirum_analysis verify originals</pre>
<a href="docs/original-runs.md">Tested historical commands</a></details>
<div id="catalog"></div></section>
<script>
const tools=__SOURCES__,spec=__SPEC__,by=id=>document.getElementById(id);
const cmds={
 'Try 1,000 recorded ticks':'run examples/recordings/telemetry -o results/telemetry',
 'Trace the first 32 ticks':'run examples/recordings/opening -o results/opening',
 'Audit Aura timing':'run examples/recordings/aura.csv.gz --only clock,periodicity --signals sie_v2_valence_01 -o results/aura',
 'Read a detached topology':'run examples/recordings/final_detached_topology.npz -o results/topology',
 'Compare intervention arms':'compare examples/recordings/stock.csv.gz examples/recordings/stock.csv.gz --arm-a original --arm-b withdraw -o results/withdrawal',
 'Open your own recording':'run "/path/to/recording" -o results/new-run',
 'Check the included report':'verify evidence/rc1',
 'Restore the original dashboard':'restore --prefix Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/ -o dashboard'
};
for(const key of Object.keys(cmds))by('recipe').add(new Option(key,key));
function change(){by('commands').textContent='python -m mirum_analysis '+cmds[by('recipe').value];by('copy').textContent='Copy command'}
by('recipe').onchange=change;change();
by('copy').onclick=async()=>{try{await navigator.clipboard.writeText(by('commands').textContent);by('copy').textContent='Copied'}catch(e){getSelection().selectAllChildren(by('commands'));by('copy').textContent='Selected · Ctrl/Cmd+C'}};
function add(el,tag,text,cl=''){let n=document.createElement(tag);n.textContent=text;n.className=cl;el.append(n);return n}
for(let [key,value] of Object.entries(spec)){let d=add(by('native'),'div','');add(d,'h3',key);add(d,'p',value)}
for(const k of ['family','role'])for(let v of [...new Set(tools.map(t=>t[k]))].sort())if(k==='family'||v!=='analysis')by(k).add(new Option(v,v));
function draw(){
 let seen=new Set(),out=by('catalog');out.replaceChildren();
 let words=by('term').value.toLowerCase().trim().split(/\s+/);
 for(let t of tools){
 if(['role','family'].some(k=>by(k).value&&t[k]!==by(k).value))continue;
 if(!words.every(w=>[t.path,t.id,t.summary,t.family,t.sha256,...t.flags].join(' ').toLowerCase().includes(w)))continue;
 if(!by('aliases').checked&&seen.has(t.sha256))continue;
 seen.add(t.sha256);
 let d=add(out,'details',''),s=add(d,'summary','');add(s,'span',t.family,'badge');s.append(t.name);
 add(d,'p',t.summary);add(d,'p',t.path,'mono');
 if(t.syntax_error)add(d,'p',t.syntax_error,'notes');
 if(t.notes.length)add(d,'p',t.notes.join(' '),'notes');
 add(d,'pre','Role  '+t.role+'\nImports  '+(t.imports.join(', ')||'—')+'\nArguments  '+(t.arguments.join(' ')||'—')+'\nSHA-256  '+t.sha256);
 }
 by('matches').textContent=out.childElementCount+' matches  /  '+seen.size+' distinct code files';
}
for(let k of ['term','family','role','aliases'])by(k).oninput=draw;draw();
</script>
'''
Path('START.html').write_text(shell('Mirum Analysis Library',ui.replace('__SOURCES__',encoded(source)).replace('__SPEC__',encoded(INSTRUMENTS))),encoding='utf-8')
