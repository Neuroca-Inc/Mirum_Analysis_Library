"""Native horizon, membrane margin and shared movement receptor measurements."""
from collections import Counter, defaultdict, deque
import hashlib
import json
import math
from pathlib import Path
from . import nexus_paths as paths_io
import re

import numpy as np

from . import events, pulse
from .graph_hdf import BOUNDARY, _bytes, _canonical, _descriptor, _digest, _open
from .ingest import unique
from .pulse import SURFACES, WIDTH, _count, _number, _require, _report

LABELS = ('ute_dark_field', 'ute_occluded', 'dark_len_bucket:0')
GROUPS = ('terminal', 'ordinary_terminal', 'sentinel_terminal', 'all_arrivals')


def _json(b):
    return json.loads(b, object_pairs_hook=unique)


def _layout(path):
    session, = paths_io.sessions(path)
    root = path/'engrams'
    snapshots = sorted(root.glob('*.h5'))
    devices = sorted((root/'io_device').glob('*.json'))
    germ, end = paths_io.one(path, 'germ.json'), paths_io.one(session, 'end.json')
    g, e = _json(germ.read_bytes()), _json(end.read_bytes())
    cfg = g['initial_configuration']
    parts, motors = pulse._segments(session), events._run_files(session)
    _require(e['start'] == 0 and e['next_tick'] > 0 and cfg['launch_mode'] == 'membrane'
             and e['runtime'] == cfg['runtime'] and parts and motors and snapshots
             and (not devices or len(devices) == len(snapshots))
             and all(paths_io.logical(p.name).startswith('motor_traces.') for p in motors)
             and (session == path or (not pulse._segments(path) and not events._run_files(path))), 'expected one closed native run from birth')
    return g, e, parts, motors, snapshots, devices, [germ, end, *parts, *motors, *snapshots, *devices]


def supports(path):
    """Probe filenames and small metadata only. Resumed fragments are excluded."""
    try:
        _layout(Path(path))
        return True
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return False


def _rows(parts, digest):
    for p in parts:
        with pulse._read(p) as stream:
            for line in stream:
                digest.update(line)
                yield _json(line)


def _checkpoint(path, germ):
    with _open(path) as h:
        _require(h.attr('', 'schema') == 'vdm.full_entity_engram.v2' and h.attr('', 'boundary') == BOUNDARY and
                 h.attr('', 'germ_sha256') == germ['germ_sha256'] and _json(_bytes(h, 'germ_json')) == germ, 'wrong Germ')
        b = _json(_bytes(h, 'boundary_json'))
        topo = _descriptor(h,'sparse_topology')
        item = _descriptor(h,'neural_substrate')['pulse']['value']
        _require(re.fullmatch(r'a[0-9]{8}',item['dataset']) and item['dtype']=='|u1', 'pulse dataset')
        key = 'entity/neural_substrate/arrays/'+item['dataset']
        raw = _bytes(h,key)
        _require(item['shape']==[len(raw)] and _digest(raw)==item['sha256']==h.attr(key,'sha256')
                 ==topo['pulse_v1_sha256'], 'unbound pulse state')
        p = _json(raw)
        t, v = b['next_tick'], p['values']
        cfg = germ['initial_configuration']
        _require(p['version']==4 and b['boundary']==BOUNDARY and t==b['completed_tick']+1==v['last_tick']+1
                 and v['n']==cfg['N'] and v['hops']==cfg['hops'] and v['cap']==cfg['walkers'], 'incompatible pulse state')
        a = dict(_descriptor(h,'sensory_afference')['aperture']['items'])
        _require(a['n']==cfg['N'] and a['feature_group_size']==1, 'expected one address per feature')
        return t, b['branch_id'], a['feature_salt'], v


def _addresses(salt, basis, n):
    _require(isinstance(basis,str) and re.fullmatch(r'[0-9a-f]{64}',basis), 'expected proprioceptor identity')
    def address(label):
        key = f'{salt}|receptor:{basis}:ute:dark:{label}|0'.encode()
        return int.from_bytes(hashlib.blake2b(key,digest_size=8).digest(),'little') % n
    return {label: address(label) for label in LABELS}


def _motor(parts, terms, n, end):
    ids = list(dict.fromkeys(terms.values()))
    h = hashlib.sha256()
    released = {}
    joint, amounts, movement, lexical, batch = Counter(), Counter(), Counter(), Counter(), {}
    frames = []
    count = 0
    channels = set()
    for r in _rows(parts,h):
        kind = r['trace_kind']
        if kind=='aperture_state':
            _require(r['tick']==len(frames),'discontinuous aperture')
            a = r['aperture_state']
            frames.append((a['occlusion_level'],_number(a['gains']['dark'])))
        elif kind=='release_event':
            released[r['motor_trace_id']] = r['tick']
        elif kind=='receptor_applied':
            t = _count(r['tick'])
            somatic = r['source']=='somatosensory'
            count += int(somatic)
            for j,b in enumerate(r['batches']):
                rec = b['native_receipt']
                _require(rec['indices']==sorted(set(b['nodes'])),'stimulus recipients')
                exact = (somatic and b['nodes']==ids and j==len(r['batches'])-1 and t>0
                         and t<=len(frames) and frames[t-1][1]>0)
                if exact:
                    mid = r['motor_trace_id']
                    _require(mid in released and released[mid]<t,'missing prior motor release')
                    channels.add(r['channel_index'])
                    joint[t] += 1
                    batch[t] = batch.get(t,dict(tick=t,first_motor=mid,release_tick=released[mid],
                                              previous_occlusion=frames[t-1][0],gain=frames[t-1][1],
                                              first_channel=r['channel_index'],amplitude=b['amplitude']))
                for cell,a,z in zip(rec['indices'],rec['before_stim'],rec['after_stim'],strict=True):
                    _require(0<=cell<n,'receptor outside substrate')
                    delta = _number(z)-_number(a)
                    if somatic:
                        movement[cell] += delta
                    elif r['source']=='reafference':
                        lexical[cell] += delta
                    if exact:
                        amounts[cell] += delta
    _require(len(frames)==end,'aperture coverage')
    m = dict(motor_sha256=h.hexdigest(),somatic_receipts=count,shared_batches=sum(joint.values()),
             shared_ticks=len(joint),shared_channels=len(channels),other_somatic_recipients=len(set(movement)-set(ids)),
             applied_somatic_delta=sum(movement.values()),first_shared_tick=min(joint,default=None))
    leaders = [dict(cell=i,somatic_delta=x,shared_delta=amounts[i],reafferent_delta=lexical[i],
                    shared_feature_recipient=i in ids) for i,x in movement.most_common(10)]
    sites = {i:dict(cell=i,features=' '.join(k for k,v in terms.items() if v==i),
                    somatic_delta=movement[i],shared_delta=amounts[i],reafferent_delta=lexical[i],
                    somatic_rank=1+sum(x>movement[i] for x in movement.values()) if i in movement else None,
                    first_firing=None,firings=0,first_arrival=None,arrivals=0) for i in ids}
    return m, sites, leaders, [dict(**batch[t],batches=v) for t,v in sorted(joint.items())]


class _Limits:
    def __init__(self,name,values,lo,hi):
        self.name, self.x, self.b = name, values, (lo,hi)
        self.birth=values.copy()
        self.stats=Counter()
        self.cells=defaultdict(set)
        self.first={}
        self.lo,self.hi=None,None

    def update(self,t,rows,expected):
        _require([r[0] for r in rows]==expected,'eligibility mismatch')
        for i,*_,a,b in rows:
            _require(self.x[i]==a and self.b[0]<=_number(b)<=self.b[1], 'parameter mismatch')
            self.x[i]=b
            self.stats['updates']+=1
            self.stats['changed']+=int(a!=b)
            self.lo=b if self.lo is None else min(b,self.lo)
            self.hi=b if self.hi is None else max(b,self.hi)
            if b in self.b:
                self.stats[b]+=1
                self.stats[b,'entered']+=int(a!=b)
                self.cells[b].add(i)
                self.first.setdefault(b,(t,i))

    def result(self):
        return [dict(parameter=self.name,side=k,bound=b,updates=self.stats['updates'],changed=self.stats['changed'],
                     minimum=self.lo,maximum=self.hi,initial_cells=int((self.birth==b).sum()),
                     updates_at_bound=self.stats[b],entered=self.stats[b,'entered'],
                     stayed=self.stats[b]-self.stats[b,'entered'],cells=len(self.cells[b]),
                     first_tick=self.first.get(b,(None,None))[0],first_cell=self.first.get(b,(None,None))[1],
                     final_cells=int((self.x==b).sum())) for k,b in zip(('lower','upper'),self.b)]


def _margin(voltage,threshold,arrivals,terminal):
    """Test signed sums. The non-sentinel horizon comes from the Germ."""
    _require(_number(voltage)>=threshold,'observed firing below recorded threshold')
    ordinary = math.fsum(f for k,f in terminal if SURFACES[k]!='sentinel')
    sentinel = math.fsum(f for k,f in terminal if SURFACES[k]=='sentinel')
    amounts = [math.fsum(f for _,f in terminal),ordinary,sentinel,arrivals]
    return {name:delta for name,delta in zip(GROUPS,amounts) if voltage-delta<threshold}


def _analyze(path):
    germ,end,parts,motors,snapshots,devices,files = _layout(path)
    cfg = germ['initial_configuration']
    n, limit, count = _count(cfg['N']), _count(cfg['hops']), _count(end['next_tick'])
    _require(n>0 and limit>0 and _digest(_canonical({k:v for k,v in germ.items() if k!='germ_sha256'}))==
             germ['germ_sha256'],'Germ fingerprint or dimensions')
    boundaries={}
    for d in devices:
        obj=_json(d.read_bytes())
        p=obj['payload']
        tick=_count(p['next_tick'])
        _require(_digest(_canonical(p))==obj['sha256'] and p['germ_sha256']==germ['germ_sha256']
                 and 0<tick<=count and tick not in boundaries,'device checkpoint')
        boundaries[tick]=(p['branch_id'],p['device']['proprioceptor_identity'])
    if not devices:
        for snap in snapshots:
            with _open(snap) as h:
                b=_json(_bytes(h,'boundary_json'))
                paths_io.check_identity(snap.name, germ, b)
                embedded = h.attr('', 'nexus_schema') is not None
            basis = None
            if embedded:
                from .nexus_engram import read_device
                basis = read_device(snap).get('proprioceptor_identity')
            t=_count(b['next_tick'])
            _require(0<t<=count and t not in boundaries,'repeated or out-of-session checkpoint')
            boundaries[t]=(b['branch_id'],basis)
        if boundaries.get(count, (None, None))[1] is not None:
            devices = snapshots
    ticks=sorted(boundaries)
    _require(ticks[-1]==count and len(set(boundaries.values()))==1,'final or consistent device missing')
    def check(t):
        b,branch,salt,v=_checkpoint(snapshots[ticks.index(t)],germ)
        _require((t,branch)==(b,boundaries[t][0]),'snapshot ordering')
        return salt,v
    feature_salt,initial_check=check(ticks[0])
    labels=_addresses(feature_salt,boundaries[count][1],n) if devices else {}
    m,sites,leaders,shared=_motor(motors,labels,n,count)
    if not devices:
        for key in ('shared_batches','shared_ticks','shared_channels','other_somatic_recipients'):
            m[key]=None
        for leader in leaders:
            leader.update(shared_delta=None,shared_feature_recipient=None)
    rng=np.random.default_rng([_count(cfg['seed']),38023])
    tau=_Limits('tau',rng.normal(20,math.sqrt(2),n).clip(15,25),15.,25.)
    theta=_Limits('threshold',(.003*rng.normal(10,math.sqrt(2),n)).clip(.018,.045),.018,.045)
    _require(np.array_equal(theta.birth,initial_check['unit']), 'birth scale')
    h=hashlib.sha256()
    measures=[Counter() for _ in SURFACES]
    prior=[]; active={};queue=deque()
    counts=Counter(); rows=[]; cases=[]; pair_rows={}
    deposits=Counter();terminal=defaultdict(list)
    for t,raw in enumerate(_lines(parts)):
        h.update(raw)
        r=_json(raw)
        _require(r['schema']=='mirum.pulses.v1' and r['tick']==t<count,'pulse clock or schema')
        tau.update(t,r['tau_changes'],prior)
        theta.update(t,r['threshold_changes'],prior)
        prior=[s[1] for s in r['spikes']]
        _require(len(set(prior))==len(prior),'repeated firing')
        c=Counter()
        for sid,i,v,q,_,arrival in r['spikes']:
            _require(0<=i<n and counts['spikes']+c['spikes']==sid and deposits[i]==arrival and
                     abs(q)==theta.birth[i],'spike identity, charge or input')
            queue.append((sid,i,t))
            c['spikes']+=1
            if i in sites:
                sites[i]['firings']+=1
                if sites[i]['first_firing'] is None:sites[i]['first_firing']=t
            group=terminal[i]
            c['terminal_present']+=int(bool(group))
            c['any_single_terminal']+=int(any(v-f<theta.x[i] for _,f in group))
            for name,delta in _margin(v,float(theta.x[i]),arrival,group).items():
                c[name]+=1
                cases.append(dict(tick=t,spike_id=sid,cell=i,omission=name,voltage=v,threshold=float(theta.x[i]),
                                  received=arrival,removed=delta,without=v-delta))
        deposits=Counter()
        terminal=defaultdict(list)
        launched=defaultdict(set)
        for op,i,j,_ in r.get('topology_edits',[]):
            if op=='add' and i in sites and j in sites:
                pair_rows.setdefault(tuple(sorted((i,j))),{}).setdefault('first_add',t)
        for k,seq,w,prev,born,hop,origin,src,node,flux in pulse._observations(r,True):
            _require(0<=k<WIDTH and w%WIDTH==k and 0<=node<n and 0<=origin<n,'invalid map or node')
            a=measures[k]
            _require(a['visits']==seq,'surface sequence')
            a['visits']+=1
            if hop:
                _require(active.get(w)==(t-1,prev,hop-1,src,origin,born),'walker continuity')
                deposits[node]+=_number(flux)
                a['traversals']+=1
                a['absolute_flux']+=abs(flux)
                if node in sites:
                    sites[node]['arrivals']+=1
                    if sites[node]['first_arrival'] is None:sites[node]['first_arrival']=t
                    if src in sites:
                        b=pair_rows.setdefault(tuple(sorted((src,node))),{})
                        b['hops']=b.get('hops',0)+1
                        b['external']=b.get('external',0)+int(origin not in sites)
            else:
                _require(w not in active and prev==src==-1 and node==origin and flux==0,'invalid launch')
                launched[(w//WIDTH,origin,born)].add(k)
                a['launches']+=1
            active[w]=(t,seq,hop,node,origin,born)
            if hop==(1 if SURFACES[k]=='sentinel' else limit):
                terminal[node].append((k,flux))
                a['terminal_signed_flux']+=flux
                a['terminal_absolute_flux']+=abs(flux)
                a['terminal_positive']+=int(flux>0)
                a['terminal_negative']+=int(flux<0)
        for item, maps in launched.items():
            _require(queue and queue.popleft()==item and len(maps)==WIDTH,'family membership')
        for w,reason in r['closed']:
            last,_,hop,*_=active.pop(w)
            k=w%WIDTH
            horizon=1 if SURFACES[k]=='sentinel' else limit
            _require((reason=='horizon' and last==t and hop==horizon) or
                     (reason=='no_edge' and last==t-1 and hop<horizon),'invalid closure')
            measures[k][reason]+=1
        seq=[a['visits'] for a in measures]
        _require(len(active)==r['live'] and len(queue)==r['waiting'] and seq==r['adc']==r['sie']==r['seq']
                 and all(z[0]==t and z[2]<(1 if SURFACES[w%WIDTH]=='sentinel' else limit)
                         for w,z in active.items()),'unfinished closure, queue or cursor')
        if t+1 in boundaries:
            salt,x=check(t+1)
            _require(salt==feature_salt and np.array_equal(x['tau'],tau.x) and np.array_equal(x['threshold'],theta.x)
                     and np.array_equal(x['deposit'],[deposits[i] for i in range(n)]),'checkpoint disagreement')
        rows.append(dict(tick=t,**{k:c[k] for k in ('spikes','terminal_present','any_single_terminal',*GROUPS)}))
        counts.update(c)
    _require(len(rows)==count and counts['spikes']==end['total_firings'] and
             len(active)==end['active'] and len(queue)==end['queued'] and
             seq==end['adc']==end['sie']==end['seq'],'session discrepancy')
    for w in active:measures[w%WIDTH]['unresolved']+=1
    fields=('visits','traversals','absolute_flux','launches','horizon','no_edge','unresolved',
            'terminal_signed_flux','terminal_absolute_flux','terminal_positive','terminal_negative')
    surfaces=[dict(surface=s,hops=1 if s=='sentinel' else limit,**{k:a[k] for k in fields},no_edge_closure_flux=0)
              for s,a in zip(SURFACES,measures)]
    for name in ('spikes','terminal_present','any_single_terminal',*GROUPS):
        counts.setdefault(name,0)
    m.update(recorded_seed=cfg['seed'],pulse_log_sha256=h.hexdigest(),updates=count,cells=n,checkpoints=len(ticks),
             **counts,**{key:sum(a[key] for a in measures) for key in fields})
    pairs=[dict(cell_a=i,cell_b=j,first_add=v.get('first_add'),hops=v.get('hops',0),origin_elsewhere=v.get('external',0))
           for (i,j),v in sorted(pair_rows.items())]
    notes=['One-step signed omissions overlap. Prior state, routes and all other arrivals are fixed. '
           'Only observed firings are tested. The last deposits have no following decision in this recording.',
           'Contact with a parameter bound counts recorded values. Trial updates before clipping are unavailable.']
    if len(set(labels.values()))<len(labels):notes.append('Feature address collisions are combined by neuron.')
    if not devices:
        notes.append('Device checkpoints unavailable. Shared recipients and their measurements are unknown.')
    elif not shared:notes.append('No exact shared occlusion receipts in this recording.')
    return _report(m,dict(horizon_surfaces=surfaces,parameter_bounds=tau.result()+theta.result(),
               decisions=rows,margin_crossings=cases,movement_sites=list(sites.values()),
               movement_leaders=leaders,shared_receipts=shared,internal_pairs=pairs),notes,files)


def _lines(parts):
    for p in parts:
        with pulse._read(p) as f:
            yield from f


def analyze(path, *, seed=0):
    """Return a file instrument packet. The recording supplies its own seed."""
    try:
        return _analyze(Path(path))
    except (TypeError,KeyError,IndexError,OverflowError) as ex:
        raise ValueError('Malformed horizon recording') from ex
