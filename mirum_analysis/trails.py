"""Offline link lifetimes and untransferred deposits in native sparse pulse journals."""
from bisect import bisect_left
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from . import nexus_paths as paths_io
from .pulse import _records, _require

TRAFFIC_DEFINITION = "first_strength_zero.v1"

# These sources share the same unit-strength decay time. Other recordings
# declare their own parameters. A seed or directory name never selects a law.
KNOWN={
 '02269bfc6774d7e8f15c63a64a92b972b1b46b1cd06450066dcd5488ec873133':'immediate',
 'e393b9a07230e0c4ffb41f35925b2968cde291e066424c13ccbc028ec1723ed6':'strength_or_trace',
 '6b6f7d6ef602253c1440f2f6adb372a90fcf17541c939254525bd7321662dcdf':'strength_only',
}
def _law(root):
    germ=paths_io.one(root, 'germ.json')
    if not germ.is_file():return
    runtime=json.loads(germ.read_bytes())['initial_configuration']['runtime']
    ends=[json.loads(p.read_bytes()) for p in paths_io.closures(root)]
    if not ends or min(e['start'] for e in ends)!=0:return
    if not all(e['runtime']==runtime for e in ends):return
    source=runtime['source_sha256']
    decl=root/'trail_law.json'
    if decl.is_file():
        d=json.loads(decl.read_bytes())
        if d.get('source_sha256')!=source or d.get('rule') not in KNOWN.values():
            raise ValueError('Trail law and recording need matching identities')
        T=d['unit_lifetime']
        if type(T)!=int or T<=0:raise ValueError('Expected a positive integer unit lifetime')
        if source in KNOWN and (T!=50 or d['rule']!=KNOWN[source]):raise ValueError('Conflicting trail declaration')
        return d['rule'],T,[germ,decl]
    if source in KNOWN:return KNOWN[source],50,[germ]

def supports(path):
    try:return bool(_law(Path(path)))
    except (ValueError,KeyError,TypeError):return (Path(path)/'trail_law.json').is_file()

def measure(records,rule,T,last):
    """Records cover [0,last]. Count exposure only after edits at each tick."""
    _require(rule in KNOWN.values() and T>0 and last>=0,'invalid trail parameters')
    cut=max(0,last+1-300)
    live={}; counts=Counter(); by_age=Counter(); censored=Counter()
    when=defaultdict(list); pending=[]; gross=[]; example=[]; hist=Counter()
    initial=None
    trace=rule!='immediate'
    # birth, first strength deadline, pending trace deadline, contributions,
    # whether crossed, transfers before first zero, late fresh traffic
    def get(k):
        if k not in live:
            _require(t<=T,'missing prior link')
            live[k]=[0,float(T),0.,0,False,0,0]
        return live[k]
    def close(k,t,alive):
        x=get(k); b,zero,due,n,used,prior,fresh=x
        age=t-b
        if alive:
            censored[age-1]+=1
            counts['open_crossings']+=n
        else:
            _require(age>=T,'removed before initial decay interval')
            by_age[age]+=1
        if rule=='strength_only':
            _require((math.ceil(zero)>=t if alive else math.ceil(zero)==t),'inconsistent strength deadline')
        if b+T<=last:
            counts['at_risk_at_T']+=1
            counts['survived_T']+=int(age>T)
            if trace and used and not prior:
                counts['used_without_timely_transfer']+=1
                counts['survived_without_timely_transfer']+=int(age>T)
        if trace:
            counts['ever_trace_only']+=int(math.ceil(zero)<t)
        start=max(cut,b+T)
        if t>start:
            counts['late_old_link_ticks']+=t-start
            counts['late_reuse']+=fresh
            # continuity.py freezes the first zero forever within this lifetime.
            # A later rescue never erases a previous loss of strength.
            if trace:
                counts['late_after_zero_ticks']+=max(0,t-max(start,math.ceil(zero)))
            hist[fresh]+=1
        del live[k]
    observed=0
    for t,native,r in records:
        _require(native and t==observed and t<=last and 'topology_edits' in r,'incomplete native history')
        observed+=1
        if t==0:initial=r['structural_edges']
        spikes={v[1] for v in r['spikes']}
        for u in spikes:when[u].append(t)
        removes=set();adds=set()
        if trace:
            if 'trace_expirations' not in r or 'trace_consolidations' not in r:
                raise ValueError('missing trace journal')
            for i,j,n in r['trace_expirations']:
                k=(i,j);x=get(k)
                _require(n==x[3] and n>0,'expired trace episode disagrees')
                if x[2]>t:
                    _require(rule=='strength_only','live trace discarded in historical arm')
                    counts['discarded_crossings']+=n
                    counts['discarded_events']+=1
                    counts['discarded_mass']+=((x[2]-t)/T)**2
                    pending.append((i,j,t,x[2]))
                else:counts['naturally_expired_crossings']+=n
                x[2:4]=[0.,0]
        for op,i,j,_ in r['topology_edits']:
            k=(i,j)
            if op=='remove':
                _require(k not in removes and not adds,'bad removal ordering')
                _require(not get(k)[3],'unreported residual trace')
                close(k,t,False);removes.add(k)
            else:
                _require(op=='add' and k not in live,'duplicate link')
                live[k]=[t,t+T,0.,0,False,0,0];adds.add(k)
        counts['added']+=len(adds);counts['removed']+=len(removes)
        _require(initial+counts['added']-counts['removed']==r['structural_edges'],'graph budget mismatch')
        if trace:
            for i,j,n,e,s,total in r['trace_consolidations']:
                x=get((i,j))
                _require(n==x[3] and n>0 and e>0 and (i in spikes or j in spikes),'transfer mismatch')
                _require(abs(((x[2]-t)/T)**2-e)<1e-8 and abs(e+s-total)<1e-8,'bad trace mass')
                counts['transferred_crossings']+=n
                counts['transfers']+=1
                counts['transferred_mass']+=e
                if s==0:counts['zero_strength_transfers']+=1
                if t<x[1]:
                    _require(s>0,'unexpected loss before deadline')
                    # Recompute from the recorded post-transfer strength, just as
                    # in the original continuity calculation.
                    x[1]=math.ceil(t+T*math.sqrt(total))
                    x[5]+=1
                x[2:4]=[0.,0]
        hits=Counter();fresh=0
        for a in r['observations']:
            if not a['hop']:continue
            k=tuple(sorted((a['source'],a['node'])))
            hits[k]+=1
            x=get(k);x[4]=True
            if t>=cut and a['born']>=x[0]+T:
                fresh+=1;x[6]+=1
                if trace and t>=x[1]:counts['late_after_zero_hops']+=1
        counts['crossings']+=hits.total()
        if trace:
            for k,n in hits.items():
                x=live[k];x[2]=t+math.hypot(max(0,x[2]-t),T*math.sqrt(n));x[3]+=n
        gross.append(dict(tick=t,born=len(adds),removed=len(removes),reborn=len(adds&removes),links=r['structural_edges'],
                          crossings=hits.total(),new_signal_on_old_link=fresh if t>=cut else None))
    _require(observed==last+1,'unexpected final tick')
    if last>=T:_require(len(live)==r['structural_edges'],'missing surviving link')
    # For short runs the unobserved germ links have all survived.
    censored[last]+=r['structural_edges']-len(live)
    for k in list(live):close(k,last+1,True)
    waiting=Counter()
    for i,j,t,due in pending:
        nxt=last+1
        for u in (i,j):
            a=when[u];p=bisect_left(a,t)
            if p<len(a):nxt=min(nxt,a[p])
        if nxt<=last and nxt<due:
            waiting[nxt-t]+=1
            if len(example)<8:example.append(dict(u=i,v=j,removed=t,next_firing=nxt,trace_zero=due))
        elif due>last+1:counts['wait_censored']+=1
        else:counts['wait_expired']+=1
    if trace:
        _require(sum(counts[k] for k in ('transferred_crossings','discarded_crossings','naturally_expired_crossings','open_crossings'))==counts['crossings'],'unbalanced trace counts')
    risk=initial+counts['added'];ages=[]
    for i in range(max(list(by_age)+list(censored))+1):
        ages.append(dict(age=i,at_risk=risk,expired=by_age[i],censored=censored[i],loss=by_age[i]/risk if risk else None))
        risk-=by_age[i]+censored[i]
    _require(risk==0,'lifetime accounting mismatch')
    keys='added removed crossings late_old_link_ticks late_reuse at_risk_at_T survived_T'.split()
    if trace:keys+=' used_without_timely_transfer survived_without_timely_transfer ever_trace_only open_crossings transferred_crossings transfers transferred_mass zero_strength_transfers naturally_expired_crossings discarded_crossings discarded_events discarded_mass wait_censored wait_expired'.split()
    m=dict(rule=rule,unit_lifetime=T,ticks=observed,late_start=cut,**{k:counts[k] for k in keys})
    m['reuse_per_1000']=1000*m['late_reuse']/m['late_old_link_ticks'] if m['late_old_link_ticks'] else None
    for suffix,den in (("hops","late_reuse"),("ticks","late_old_link_ticks")):
        num=counts['late_after_zero_'+suffix]
        _require(0<=num<=m[den],'first-zero numerator outside its exposure')
        if rule!='strength_or_trace':_require(num==0,'loss of strength on a surviving strict trail')
        m['late_after_zero_'+suffix]=num
        key='traffic' if suffix=='hops' else 'availability'
        m['zero_strength_'+key+'_share']=num/m[den] if m[den] else None
    m['traffic_definition']=TRAFFIC_DEFINITION
    if trace:
        m.update(associated_fraction=m['transferred_crossings']/m['crossings'] if m['crossings'] else None,
                 endpoint_before_trace_zero=waiting.total(),endpoint_on_drop_tick=waiting[0])
    return dict(metrics=m,tables=dict(trail_ticks=gross,lifetimes=ages,
            late_usage=[dict(crossings=k,lives=v) for k,v in sorted(hist.items())],
            next_endpoint=[dict(delay_after_drop=k,episodes=v) for k,v in sorted(waiting.items())],examples=example),
            warnings=['Endpoint delays use actual firings after removal. They measure timing overlap only. Each re-formed pair starts a new lifetime.'])
def analyze(path,*,seed=0):
    root=Path(path);spec=_law(root)
    if not spec:raise ValueError('Need a complete run from birth and a known or declared trail law.')
    rule,T,files=spec
    last=max(json.loads(f.read_bytes())['next_tick'] for f in paths_io.closures(root))-1
    sessions=[];h=hashlib.sha256()
    out=measure(_records(root,files,h,sessions),rule,T,last)
    config=json.loads((paths_io.one(root, 'germ.json')).read_bytes())['initial_configuration']
    out['metrics'].update(pulse_sha256=h.hexdigest(), seed=config.get('seed'), neurons=config.get('N'))
    out['warnings'].append('Late traffic counts new-signal crossings on older links at or after their first zero, including subsequent restorations. Availability uses link-ticks.')
    out['inputs']=files
    return out


def compare(left, right):
    """Compare two trails packets, result dictionaries or their metrics, B minus A."""
    from .scalar import packet

    def unpack(obj):
        for level in ('analyses','trails','metrics'):
            _require(isinstance(obj,dict),'Expected a trails metrics object')
            obj=obj.get(level,obj)
        _require(isinstance(obj,dict),'Expected a trails metrics object')
        if obj.get('traffic_definition')!=TRAFFIC_DEFINITION:
            raise ValueError('Need first-zero traffic counts. Rerun trails on the original recording with the updated library.')
        required=('late_after_zero_hops','late_reuse','late_after_zero_ticks','late_old_link_ticks',
                  'zero_strength_availability_share','zero_strength_traffic_share')
        _require(all(k in obj for k in required),'Incomplete trails counts or shares')
        _require(obj.get('rule') in KNOWN.values(),'Unknown trail law')
        _require(all(type(obj.get(k)) is int for k in ('ticks','late_start','unit_lifetime'))
                 and obj['ticks']>0 and obj['unit_lifetime']>0 and obj['late_start']==max(0,obj['ticks']-300),
                 'Invalid lifetime or late interval')
        return obj

    a,b=unpack(left),unpack(right)
    for key in ('unit_lifetime','late_start','ticks'):
        _require(a[key]==b[key],f'Cannot compare unmatched trail scopes ({key})')
    m={key:a[key] for key in ('unit_lifetime','late_start','ticks','traffic_definition')}
    entries=[];warnings=[]
    for side,item in [('a',a),('b',b)]:
        m['rule_'+side]=item['rule']
        m['seed_'+side]=item.get('seed')
        row=dict(side=side.upper(),rule=item['rule'],seed=item.get('seed'))
        for label,num,den in [('traffic','late_after_zero_hops','late_reuse'),
                              ('availability','late_after_zero_ticks','late_old_link_ticks')]:
            key='zero_strength_'+label+'_share'
            n,d=item[num],item[den]
            _require(type(n)==int and type(d)==int and 0<=n<=d, f'Invalid {label} counts')
            value=n/d if d else None
            _require((item[key] is None or type(item[key]) in (int,float)) and value==item[key],f'Inconsistent {label} share and counts')
            if d==0:warnings.append(f'{side.upper()} has no eligible {label} observations. Share and difference are undefined.')
            for field,val in [(num,n),(den,d),(key,value)]:
                m[field+'_'+side]=row[field]=val
        if item['rule']!='strength_or_trace':
            _require(item['late_after_zero_hops']==item['late_after_zero_ticks']==0,
                     'A trail removed at first zero cannot have post-zero traffic or exposure')
        _require(not item['late_reuse'] or item['late_old_link_ticks']>0,'Traffic without link exposure')
        _require(not item['late_after_zero_hops'] or item['late_after_zero_ticks']>0,
                 'Post-zero traffic without link exposure')
        entries.append(row)
    for label in ('traffic','availability'):
        key='zero_strength_'+label+'_share'
        x,y=m[key+'_a'],m[key+'_b']
        m[key+'_delta']=y-x if x is not None and y is not None else None
    if a.get('seed')!=b.get('seed'):
        warnings.append('Different seeds. The observed share difference includes initial-condition differences.')
    warnings.append('B minus A in fractions. Counts use the first zero in each lifetime, including later restorations. Pool by summing numerator and denominator separately.')
    return packet(m,dict(zero_strength=entries),warnings)
