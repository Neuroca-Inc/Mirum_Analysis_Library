"""Self-contained, offline HTML reader. No network, executable source or raw text."""
from __future__ import annotations
from html import escape
import json
import math
from .engine import INSTRUMENTS
from .scalar import PREFERRED

STYLE="""
*{box-sizing:border-box}body{margin:0;background:#f4f5f1;color:#172e35;font:15px/1.5 system-ui,-apple-system,sans-serif}
main, .bar{width:min(1200px,93%);margin:auto}header{background:#102f36;color:#e3f7ef;border-bottom:3px solid #40b7a6}
.bar{display:flex;gap:20px;align-items:center;min-height:60px;letter-spacing:.13em;font:600 12px monospace}
.bar span:last-child{margin-left:auto;color:#a2dbcb}.mark{border:2px solid #72dcbd;padding:2px 7px;border-radius:14px;color:#72dcbd}
h1,h2,h3{line-height:1.2;margin:0;letter-spacing:-.03em}h1{font-size:clamp(27px,4vw,43px);overflow-wrap:anywhere}h2{font-size:25px}
h3{font-size:18px}p{margin:8px 0;color:#4a6468}a{color:#076a63;text-underline-offset:3px}
.intro{padding:30px 0 20px}.eyebrow{font:600 11px monospace;letter-spacing:.1em;text-transform:uppercase;color:#14766e;margin-bottom:10px}
section,.box{background:white;border:1px solid #d6dfda;padding:clamp(15px,2.3vw,27px);border-radius:12px;margin:0 0 16px;scroll-margin-top:12px}
.caption,.nav a,button{font-size:13px}.nav{display:flex;gap:5px;flex-wrap:wrap;margin-bottom:24px}
.nav a,button{display:inline-block;padding:6px 11px;border:1px solid #c4d6d0;background:white;text-decoration:none;border-radius:6px;font-weight:550;color:#145551}
.nav a:hover,button:hover{background:#def5e8}button{cursor:pointer}
.stack{display:flex;justify-content:space-between;gap:12px;align-items:baseline;flex-wrap:wrap}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(170px,100%),1fr));gap:10px;margin:16px 0}
.stat{background:#f2f7f5;border-top:2px solid #66bda6;min-width:0;padding:12px;border-radius:3px}
.stat small{color:#416364}.stat b{display:block;font-size:21px;letter-spacing:-.03em;font-weight:600;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
details{border-top:1px solid #e2e8e5;margin-top:12px}summary{cursor:pointer;padding:10px 0;font-weight:550;font-size:14px}
code,.mono,pre{font:13px/1.5 ui-monospace,monospace;overflow-wrap:anywhere;white-space:pre-wrap}pre{padding:14px;background:#f2f7f5}
select,input{font:inherit;color:#143b3d;background:#fff;border:1px solid #b5ccc3;border-radius:6px;padding:7px 11px;max-width:100%}
scroll-view{display:block;overflow:auto;max-height:435px}table{border-collapse:collapse;width:100%;font:13px/1.5 ui-monospace,monospace;font-variant-numeric:tabular-nums}
th{text-align:left;font-weight:600;position:sticky;top:0;background:#e7f1ec;color:#234f4c}th,td{border-bottom:1px solid #e4eae8;padding:7px 12px;white-space:nowrap}tr:hover{background:#f1f7f2}
.notes{border-left:3px solid #cc9448;padding-left:16px;margin:12px 0}.notes p{font-size:14px;color:#795020}
canvas{width:100%;height:260px;display:block;touch-action:pan-y}.foot{margin:25px 0 45px;font-size:13px;color:#516568}
@media print{section{break-inside:avoid}.nav{display:none}body{background:white}scroll-view{overflow:visible}}
"""
CHART="""
const series=JSON.parse(document.getElementById('series').textContent),sel=document.getElementById('seriesChoice'),canvas=document.querySelector('canvas'),label=document.getElementById('point');
for(const key of Object.keys(series))sel.add(new Option(key,key));
const fmt=x=>Number(x.toPrecision(6)).toLocaleString('en-US',{maximumSignificantDigits:6});
function draw(ev){
 const pts=series[sel.value],w=canvas.clientWidth,h=260,c=canvas.getContext('2d'),ratio=window.devicePixelRatio||1;
 canvas.width=w*ratio;canvas.height=h*ratio;c.scale(ratio,ratio);
 const L=w>520?95:75,R=w-16,B=h-35,T=20,x0=pts[0][0],x1=pts.at(-1)[0];
 const ys=pts.map(p=>p[1]),lo=Math.min(...ys),hi=Math.max(...ys),span=(hi-lo)||1;
 const X=x=>L+(x-x0)/((x1-x0)||1)*(R-L),Y=y=>hi===lo?(B+T)/2:B-(y-lo)/span*(B-T);
 c.font='12px monospace';c.textAlign='right';c.fillStyle='#506d70';c.lineWidth=1;
 for(let i=0;i<=4;i++){let v=lo+(hi-lo)*i/4,y=Y(v);c.strokeStyle='#dce7e1';c.beginPath();c.moveTo(L,y);c.lineTo(R,y);c.stroke();c.fillText(fmt(v),L-8,y+4);if(hi===lo)break}
 c.textAlign='left';c.fillText(fmt(x0),L,h-10);c.textAlign='right';c.fillText(fmt(x1),R,h-10);
 c.strokeStyle='#06776d';c.lineWidth=1.6;c.beginPath();pts.forEach(([x,y,s],i)=>{if(!i||s){c.moveTo(X(x),Y(y));if(!pts[i+1]||pts[i+1][2])c.fillRect(X(x)-1,Y(y)-1,3,3)}else c.lineTo(X(x),Y(y))});c.stroke();
 let p=pts.at(-1);
 if(ev&&ev.type==='pointermove'){let x=ev.clientX-canvas.getBoundingClientRect().left;p=pts.reduce((a,b)=>Math.abs(X(a[0])-x)<Math.abs(X(b[0])-x)?a:b);c.strokeStyle='#bf8240';c.beginPath();c.moveTo(X(p[0]),T);c.lineTo(X(p[0]),B);c.stroke()}
 c.fillStyle='#bb7033';c.beginPath();c.arc(X(p[0]),Y(p[1]),4,0,7);c.fill();
 label.textContent='Tick '+fmt(p[0])+'   /   '+fmt(p[1])+'      ·      Range '+fmt(lo)+' to '+fmt(hi);
}
sel.onchange=draw;canvas.onpointermove=draw;canvas.onpointerleave=draw;window.addEventListener('resize',()=>draw());draw();
"""


def encoded(data):
    return json.dumps(data,allow_nan=False,ensure_ascii=True,separators=(',',':')).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')


def shell(title,body):
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">
<title>{escape(title)}</title><style>{STYLE}</style></head><body><header><div class="bar"><span class="mark">M</span>
<span>MIRUM &nbsp; / &nbsp; VDM</span><span>ANALYSIS &nbsp; 1.0</span></div></header><main id="top">{body}
<div class="foot">Mirum / VDM &nbsp;·&nbsp; Offline analysis &nbsp;·&nbsp; <a href="#top">Back to top</a></div></main></body></html>'''


def display(v):
    if v is None:
        return '—'
    if isinstance(v,bool):
        return 'Yes' if v else 'No'
    if isinstance(v,int):
        return format(v,',')
    if isinstance(v,float):
        return format(v,'.6g')
    return escape(str(v))


def table(rows,keys):
    headings=''.join(f'<th>{escape(k)}</th>' for k in keys)
    body=''.join('<tr>'+''.join(f'<td>{display(r.get(k))}</td>' for k in keys)+'</tr>' for r in rows)
    return f'<scroll-view><table><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table></scroll-view>'


def chart(results):
    raw=results.get('telemetry',{}).get('tables',{})
    rows=raw.get('ticks',[])
    if len(rows)<2:
        return ''
    names=[r['signal'] for r in raw['summary'] if r['high']>r['low']]
    chosen=list(dict.fromkeys([k for k in PREFERRED if k in names]+names))[:24]
    panels={}
    for k in chosen:
        points=[]
        prev=None
        stride=math.ceil(len(rows)/800)
        for i in range(0,len(rows),stride):
            bucket=[(r['tick'],r[k]) for r in rows[i:i+stride] if k in r]
            if not bucket:
                prev=None
                continue
            gap=(prev is None or bucket[0][0]!=prev+1)
            if len(bucket)<stride or bucket[-1][0]-bucket[0][0]+1!=len(bucket):
                # Retain local break information, never draw across a missing sample.
                gap=True
            for x,y in sorted({min(bucket,key=lambda p:p[1]),max(bucket,key=lambda p:p[1])}):
                points.append([x,y,int(gap)])
                gap=bucket[-1][0]-bucket[0][0]+1!=len(bucket)
            prev=bucket[-1][0]
        panels[k]=points
    if not panels:
        return ''
    return f'''<section><div class="stack"><h2>Signal explorer</h2><select id="seriesChoice" aria-label="Signal"></select></div>
<p class="mono" id="point"></p><canvas aria-label="Value by observed tick"></canvas>
<p class="caption">Observed axis · {len(panels)} changing signals · display retains bucket extrema for long series. The full numeric table is in Telemetry.</p>
<script id="series" type="application/json">{encoded(panels)}</script><script>{CHART}</script></section>'''


def render(meta,results):
    title=' · '.join(meta['roots'])
    acq=meta.get('acquisition',{})
    note=(f" &nbsp; / &nbsp; {acq['rows']:,} ticks &nbsp; / &nbsp; {acq['first']:,} – {acq['last']:,}" if acq else '')
    body=f'''<div class="intro"><div class="eyebrow">Observation report</div><h1>{escape(title)}</h1>
<p>{len(results)} analyses &nbsp; / &nbsp; {len(meta["inputs"])} source files{note}</p></div>
<div class="nav">'''+''.join(f'<a href="#{k}">{k.title()}</a>' for k in results)+'<a href="#sources">Provenance</a></div>'
    if acq and 'telemetry' not in results:
        body+='<div class="notes">'+''.join(f'<p>{escape(w)}</p>' for w in acq['warnings'])+'</div>'
    body+=chart(results)
    priorities={'pulse':['firings','launches','announcements','cells_fired','threshold_changes'],
                'events':['native_releases','keystrokes','reafference_applied','completed_ticks','records'],
                'telemetry':['ticks','signals','missing_ticks','sessions'],
                'clock':['intervals','seconds_median','seconds_p95','session_boundary'],
                'flow':['n_channels','n_directed_pairs','information_valid','information_rejected']}
    for name,block in results.items():
        body+=f'<section id="{name}"><h2>{name.title()}</h2><p>{escape(INSTRUMENTS[name])}</p>'
        m=block['metrics']
        keys=[k for k in dict.fromkeys(priorities.get(name,[])+list(m)) if k in m and len(str(m[k]))<25][:5]
        body+='<div class="stats">'+''.join(f'<div class="stat"><small>{escape(k.replace("_"," "))}</small><b>{display(m[k])}</b></div>' for k in keys)+'</div>'
        if block['warnings']:
            body+='<div class="notes">'+''.join(f'<p>{escape(w)}</p>' for w in block['warnings'])+'</div>'
        body+='<details><summary>All metrics</summary>'+table([dict(metric=k,value=v) for k,v in m.items()],['metric','value'])+'</details>'
        for k,info in meta['analyses'][name]['tables'].items():
            if info['rows']:
                link=info['path']
                body+=f'<details><summary>{escape(k.replace("_"," ").title())} · {info["rows"]:,} rows</summary>'
                body+=f'<p class="caption"><a href="{link}">Open full CSV</a> · Preview of up to 12 rows</p>'
                body+=table(block['tables'][k][:12],info['columns'])+'</details>'
        body+='</section>'
    body+='<section id="sources"><h2>Provenance</h2><p><a href="result.json">Result JSON</a> · <a href="SHA256SUMS">Checksums</a></p>'
    body+=table(meta['inputs'],['root','path','bytes','sha256'])
    body+='<pre>'+escape(json.dumps(dict(parameters=meta['parameters'],environment=meta['environment']),indent=2))+'</pre></section>'
    return shell(title,body)
