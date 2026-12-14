#!/usr/bin/env python3
"""Build and validate a static inventory from the original ZIP. Never import old code."""
import argparse
import ast
from collections import Counter, defaultdict
import csv
import hashlib
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
ORIGINAL = '626955c48723fd7f0807f874b8af8749c875fb1641d1c4d0c51fd5ba163cc395'
SCRIPT_TYPES = {'.py', '.sh', '.js'}
ROLE_LABEL = {
    'analysis':'Analysis scripts and reusable scientific routines',
    'support':'Data preparation, plotting assets, packaging, provenance and helpers',
    'review':'Archive checks, verification and audits',
    'test':'Test programs and test helpers',
    'runtime':'Runtime code, experimental launchers and control overlays',
    'fixture':'Historical implementations and isolated probe inputs',
}
# Classification applies by source path. Identical bytes may have multiple historical roles.
FAMILIES = {}
SCRIPT = {}
def register(family, usage, caution, entries=''):
    FAMILIES[family]=(usage, caution)
    for entry in entries.strip().splitlines():
        names, summary = entry.split(' ',1)
        for name in names.split(','):
            assert name not in SCRIPT, name
            SCRIPT[name]=(family, summary)

register('ingest','Normalize one run of scalar or event logs to indexed tables.','Keep original event type and clock. Use the cleaned core builders for current telemetry.',"""
00_build_tick_table_core.py Construct the scalar tick table from event logs without an output channel.
00_build_tick_table.py Join historical event logs and optional output-channel records by tick.
01_dashboard_metrics_core.py Extract tracked dashboard fields from scalar events and HTML definitions.
01_dashboard_metrics.py Compare historical dashboard fields with telemetry and UTD observations.
create_aura_inputs.py,create_aura_inputs_lean.py Reconstruct Aura time series and derived PCA inputs from raw events and UTD shards.
common.py Shared parsing, dashboard and snapshot utilities for sibling scripts.
""")
register('clock','Reconstruct event timing, SIE cycles and wall-clock controls.','Measured wall time, nominal rates and endogenous tick order carry different evidence.',"""
runtime_timing_audit.py Inspect runtime source for timing touchpoints to review.
sie_periodicity_scan.py Locate SIE peaks, period and amplitude against tick or measured elapsed time.
endogenous_clock_io.py Read clocks, boundary definitions and tick rows for the clock verifier.
endogenous_clock_metrics.py Compute clock evidence tables from aligned rows.
clock_alignment_nulls.py Compare observed clock alignment against timing controls.
verify_endogenous_clock.py Regenerate the clock evidence tables from runtime ticks.
f8_tick_duration.py,F8_script_02_tick_duration.py Measure the endogenous tick-duration sequence.
f8_temporal_microstructure_analysis.py Compare temporal microstructure across epochs.
""")
register('structure','Read a sparse snapshot, then compare compatible snapshots.','Check stable node identity first. The historical Hungarian assignment builds a quadratic cost matrix.',"""
01_compute_snapshot_metrics.py Extract degree, hub membership, territory and sparse connectivity metrics.
02_h5_structural.py Measure sparse edge turnover, distribution drift and territory masses.
run_10k_h5_snapshot_analysis.py Reproduce structural drift tables from the 10k HDF5 snapshot series.
run_connectome_geometry_projectionmap_analysis.py Compare connectome geometry and grid projection against reference layouts.
run_node_correspondence_matching.py Estimate correspondence between adjacent snapshots with embedding and assignment.
compare_engrams.py Compare detached Engram v2 snapshots by registered state family.
""")
register('tails','Compare degree distributions, Lorenz curves, Gini and fitted tails.','Track minimum tail size, cutoff and fit alternatives before interpreting a trend.',"""
run_scale_free_analysis_1k.py,generate_heavytail_scale_free_gini_pack_1k.py Fit degree tails and measure inequality in the archived 1k connectome.
compare_scale_free_ab_template.py Compare heavy-tail and Gini estimates across two runs.
""")
register('territories','Link territory or community summaries to structural and behavioral windows.','Use the event-derived territory series and check the F3/F15 correction notes.',"""
f3_late_territory_community_phenotypes.py Compare late territory masses and community phenotypes.
d57_territory_behavior_analysis.py Align historical behavior with assigned territories.
""")
register('dynamics','Reconstruct state-space recurrence, structural regimes, scalar H and boundaries.','State labels depend on their inputs and fit interval. Record alignment and derivation.',"""
derive_H.py Derive historical H values from raw VDM events.
derive_h.py Derive H-like scalar diagnostics from tick tables.
f13_state_space_recurrence.py Build a recurrence table on a supplied PCA state space at the specified epsilon.
f7_pending_distinctions_analysis.py Reconstruct pending distinctions and phase transition summaries.
run_vdm_deep_transduction_regimes_pca_1k.py Analyze deep transduction, fitted regimes and PCA states in a 1k run.
analyze_scalar_struct_from_logs.py Estimate macrostates and sparse structural summaries over VDM log slices.
mirum_regime_observer.py Track metastable structural regimes using detached snapshots and observations.
transition_eta.py Average scalar trajectories around macrostate transitions.
run_all.py Analyze pre-locality telemetry, gates and macro events from the historical scalar package.
""")
register('criticality','Inspect event cascades, scalar spectra, structural drift and surrogate ensembles.','Use the recorded null model and sampling axis. A fitted slope alone leaves criticality open.',"""
mirum_criticality_probe.py Compare endogenous-tick signal and actuation measures with shuffled references.
iaaft_ensemble.py Build iterative amplitude-adjusted Fourier surrogates of one chosen signal.
render_baseline.py Render observed and shuffled baseline diagnostics from an archived trace.
02_four_proofs.py Combine snapshot and tick tables for four historical complex-adaptive diagnostics.
run_four_proofs.py Produce the four historical diagnostic figures for an archived input layout.
run_four_proofs_fullrun.py Reconstruct full-run diagnostic panels from raw snapshots and scalar slices.
""")
register('information','Estimate cross-channel dependence, lead times and higher-order structure.','Condition on available history and compare lag-preserving controls. Directional estimates need matched clocks.',"""
f7_infoflow_higherorder_landscape.py Estimate higher-order information landscape and divergence summaries.
run_leadtime_macro_te.py Estimate macrostate-conditioned transfer entropy and episode lead times.
run_macrostate_conditioned_analysis.py Analyze high-impact scalar patterns within inferred macrostates.
run_consciousness_suite_aura.py Compute the historical suite including predictive information, connectivity and complexity proxies.
""")
register('intervention','Test operator differentiation, lexical ablation and prospective action timing.','Use separate feature and outcome windows. Keep elapsed-since-event controls and arm labels.',"""
d5_1_operator_state_differentiation_no_say.py Compare operator and corpus conditions through state alone.
d5_1_operator_differentiation.py Compare historical operator and corpus conditions using state and replies.
ablate_input_content.py Separate lexical input content from input presence and volume.
analyze_phase_action.py Compare phase and state predictors of later motor events on contiguous ticks.
timing.py Compare timing feature controls in the original phase-to-action predictor.
""")
register('historical-language','Inspect historical Aura exchanges, emitted text and composer traces.','Requires a recorded output channel. Keep legacy text separate from current receptor or motor events.',"""
03_utd_analysis.py Flatten UTD records and tabulate macro events and speech phases.
build_d14_package_analysis.py,build_d14_package_v6.py Rebuild D1.4 neologism and synthesis analyses from archived provenance.
f10_silence_withholding_analysis.py Measure differences between historical speech and silence windows.
f11_cross_source_direct_analysis.py,f11_thematic_independence_public_archive.py Compare cross-source themes and motif overlap.
f14_composer_audit_analysis.py,utd_parse_and_composer_audit.py Audit emitted text and the historical UTD composer path.
f15_interaction_analysis.py Align exchange turns, probes and lags with optional state measurements.
f4_late_say_state_coupling.py Compare late speech windows and event-triggered state changes.
f5_boundary_attractor_analysis.py Measure historical boundary-attractor patterns.
batch1_fixed.py Recompute transcript content measures from the historical exchange.
session_analysis_bundle.py Produce Aura session tables from exchange and telemetry evidence.
extract_say_texts.py,say_clean_view.py Extract legacy speech text and optional explanation fields.
utd_clean.py Clean and deduplicate selected historical UTD channel records.
utd_event_scan.py Scan historical event records for selected macros.
vdm_events_analyzer.py,vdm_events_heatmaps.py Summarize historical event statistics and visualize event associations.
comm_window_detector.py Derive candidate historical communication windows from scalar thresholds.
""")
register('dashboard','Generate or inspect research dashboards, historical panels and figures.','Use matched mappings and inspect missing channels. The Aura README documents event-schema mismatches.',"""
dashboard_engine.py Read archived scalar telemetry and compute cognitive dashboard measures.
run_dashboard.py Build or serve an observation dashboard with optional aligned comparison.
original_reproduction.py Regenerate original complexity metric panels from the upstream tables.
make_publication_figures.py Render publication panels from existing Aura tables.
vdm_analysis_dashboard.py Serve the legacy interactive VDM dashboard.
vdm_convert.py Convert an HDF5 state and optional legacy event records to dashboard JSON.
vdm_report.py Render a state report from a legacy snapshot and optional event observations.
plotly.min.js Bundled Plotly visualization library. See the original notices.
run_all.sh Run the historical Aura analysis and plotting sequence.
""")
register('archive-audit','Inspect the original historical paper bundles or preregistration assumptions.','The original package is needed for each audit. Preserve the publication and run cutoff.',"""
audit_causal_package.py Verify causal density and Markov entropy package evidence.
mirum_isb_recover.py Recover integration and segregation balance inputs and compare archived outputs.
audit_four_proofs.py Audit the four complex-adaptive signature archive.
analyze_gate.py Reconstruct the predictive feature gate audit.
""")
register('pulse','Read arm trajectories, pulse histories and checkpoints.','Match germ, update horizon and arm. Repeat runs from a shared seed serve as repeatability checks.',"""
collect.py Collect Mirum instrument measurements and output tables by run.
replay.py Replay archived instruments over recorded Nexus telemetry and v2 engrams.
measurement.py Trace movement through the sensor route to actual receptor receipts.
readout.py Measure pulse responsivity from detached engrams and arm contrasts.
increments.py Attribute integration and threshold increments under measured drive.
replay_cells.py Reconstruct local cell histories from recorded activity, arrivals and scores.
compare_causal.py Compare eight checkpoint branches with their two parent trajectories.
review_trajectories.py Compare measured trajectories and their ordered causal records.
summarize.py Compare three historical stock probe arms.
""")
register('walker','Trace scout announcements, order effects and spike feedback on archived adjacency.','The probes exercise historical components. Label frozen-graph controls separately from full runtime results.',"""
bus_trace.py Trace the v0.3 announcement path against frozen adjacency.
presentation.py Locate node presentation-order bias in a detached probe.
spike_feedback.py Isolate scout-induced spikes on frozen graphs.
""")
register('provenance','Index files, validate archives and compare matched runs.','Provide fresh destinations. Some historical utilities replace their manifests in place.',"""
04_manifest_tables.py Summarize artifact coverage and historical metric inventories.
generate_manifest.py Build an archive manifest from designated source roots.
generate_salted_hash.py Generate salted file hashes for recorded provenance.
build_provenance_index.py Reindex the historical VDM evidence hierarchy.
compare_runs.py Compare paired run event streams and configured parity exceptions.
verify_raw.py Cross-check the lossless raw archive.
verify_stock.py Validate compact stock results.
check_release.py Verify historical study release files against stored checksums.
""")
register('experiments','Inspect pulse controls, experimental overlays and isolated assays.','These scripts may launch a runtime or change state. Inspect offline as historical sources.',"""
Mirum_Pulse_Origin_Check.py Isolate shared pulse origin from steering in sphere v0.3.
causal.py Resume experimental branches from a checkpoint to compare interventions.
contact.py Replay movement releases against the archived sphere.
assay.py Isolate intrinsic plasticity probes.
diagnose.py Compare pulse response timing under controlled drive.
stock.py Launch a historical stock runtime with a scout-spike probe.
run.sh Launch and archive the stock control arms.
version.py Materialize a selected historical runtime overlay.
""")
register('runtime','Inspect archived runtime definitions, components and configuration.','These sources identify the measured object. They have no role in the native analysis import path.')
register('tests','Inspect original runtime guards and evidence regression tests.','These tests belong to their historical repository and dependencies. Run the new library tests separately.')
register('support','Read configuration, utility definitions and reference material.','Use the original directory layout for sibling imports.')

DASH = 'Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/'
DATA = 'tools/data_analysis/'
def classify(path):
    p=PurePosixPath(path)
    name=p.name
    known=SCRIPT.get(name)
    if 'tests' in p.parts or name=='maptests.py':
        return 'tests','test',f'Historical test coverage for {p.stem.removeprefix("test_").replace("_"," ")}.'
    if 'docs/sources/' in path or 'probe/sources/' in path:
        return 'experiments','fixture',f'Historical {p.stem.replace("_"," ")} definition retained for a detached comparison.'
    if path.startswith('Mirum_Pulse_Study/mirum/') and 'vdm_rt' not in p.parts:
        if name=='verify_restart.py':return 'provenance','review','Compare restored and continuous trajectory evidence.'
        if name=='fast_check.py':return 'experiments','test','Compare accelerated sparse operations against the historical owner.'
        return 'experiments','runtime',f'Historical {p.stem.replace("_"," ")} component for a Mirum experiment.'
    if 'vdm_rt' in p.parts or '/variants/' in path:
        if 'tools' in p.parts and name=='check_docs_front_matter.py':
            return 'provenance','review','Check documentation metadata against the original repository rules.'
        return ('experiments' if '/variants/' in path else 'runtime'),'runtime',f'Historical {p.parent.name} component for {p.stem.replace("_"," ")}.'
    if name=='verify.py':
        return 'provenance','review',('Check instrument hashes and dashboard agreement.' if '/analytics/' in path
                                     else 'Reconstruct probe parameters against recorded spike rasters.')
    if name=='__init__.py':
        return 'support','support','Package initializer for archived utilities.'
    if known:
        family,summary=known
        if family=='archive-audit' or name in {'check_release.py','verify_stock.py','verify_raw.py','runtime_timing_audit.py'}:
            role='review'
        elif family=='experiments' and name not in {'version.py','contact.py','assay.py','diagnose.py'}:
            role='runtime'
        elif name in {'common.py','plotly.min.js','version.py','endogenous_clock_io.py',
                    'generate_salted_hash.py','generate_manifest.py','build_provenance_index.py',
                    '04_manifest_tables.py','run_all.sh','vdm_convert.py','create_aura_inputs.py','create_aura_inputs_lean.py'}:
            role='support'
        else:
            role='analysis'
        return family,role,summary
    raise ValueError(f'Unclassified script {path}')

def kind(path):
    p=PurePosixPath(path)
    if p.suffix in SCRIPT_TYPES:
        return classify(path)[:2]
    ext=p.suffix
    group=({'.pyc':'cache','.lock':'lock','.zip':'archive','.md':'documentation','.txt':'notes',
            '.png':'figure','.gif':'figure','.pdf':'paper','.html':'web','.csv':'table',
            '.json':'record','.jsonl':'stream','.gz':'gzip','.h5':'snapshot','.npz':'arrays',
            '.toml':'configuration','.yml':'configuration','.ini':'configuration'}).get(ext,'metadata')
    if 'LICENSE' in p.name or 'NOTICES' in p.name: group='license'
    if p.name=='requirements.txt': group='dependencies'
    if 'SHA256SUMS' in p.name: group='hashes'
    family='support'
    for match,label in [('Mirum_Cognitive_Dashboard','dashboard'),('Mirum_Walker_Bus','walker'),
        ('/mirum/vdm_rt/','runtime'),('tests/','tests'),('/variants/','experiments'),
        ('Mirum_Pulse_Study','pulse'),('scale_free','tails'),('Mirum_Criticality','criticality'),
        ('Cognitive_Runtime','dynamics'),('Mirum_Cognition','archive-audit'),('regime_analysis','dynamics'),
        ('consciousness_metrics','information'),('geometry','structure'),('four_proofs','criticality'),
        ('snapshot','structure'),('transition_','dynamics'),('composer','historical-language'),
        ('granger','information'),('territory','territories'),('infoflow','information'),
        ('periodicity','clock'),('leadtime','information'),('macrostate','dynamics')]:
        if match in path:
            family=label
            break
    return family,group

def include(path):
    p=PurePosixPath(path)
    if p.suffix in SCRIPT_TYPES: return True
    if path.startswith(DASH) and '!/' not in path: return True
    if path.startswith('Mirum_Cognition_Analytics/Mirum_Cognitive_Runtime_Paper_Reuse_v0.1/'):
        if '/fixtures/' in path or p.name=='PROVENANCE.json': return True
    if p.name in {'requirements.txt','LICENSE.md','THIRD_PARTY_NOTICES.txt','keyboard.json',
                  'dashboard_template.html','inspector.html','vdm_dashboard.html','params.json',
                  'README_refresh_horizon.txt','analysis_notes.txt','instruments.csv'}: return True
    if p.suffix in {'.toml','.ini','.yml'}: return True
    if p.suffix=='.md':
        if p.name=='aura_justin_exchange.md' or '!/' in path: return False
        return ('/Aura_VDM/' not in path or p.name in {'README.md','METHODS.md',
                'SOURCE_CORRECTION_events_based_territory_series.md','F15_REPRO_README.md'})
    return False

def digest(b): return hashlib.sha256(b).hexdigest()

def identifier(path):
    name=re.sub(r'[^a-z0-9]+','-',PurePosixPath(path).stem.lower()).strip('-') or 'module'
    return f'{name}-{digest(path.encode())[:10]}'

def native_candidate(path):
    # A starting point for human inspection, never an execution permission.
    return path.startswith(DATA) or path.startswith('tools/runtime/')

def script_info(path,blob):
    family,role,summary=classify(path)
    p=PurePosixPath(path)
    notes=[]
    flags=[]
    arguments=[]
    imports=set()
    error=None
    guard=False
    if p.suffix=='.py':
        try:
            tree=ast.parse(blob,filename=path)
        except SyntaxError as exc:
            error=f'Line {exc.lineno}: {exc.msg}'
            notes.append('Original syntax error. See the correction in docs/catalog.md.')
        else:
            for node in ast.walk(tree):
                if isinstance(node,ast.Import):
                    imports.update(alias.name for alias in node.names)
                elif isinstance(node,ast.ImportFrom):
                    imports.add('.'*node.level + (node.module or ''))
                elif isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='add_argument':
                    names=[a.value for a in node.args if isinstance(a,ast.Constant) and isinstance(a.value,str)]
                    arguments.extend(names)
                    flags.extend(a for a in names if a.startswith('-'))
                elif isinstance(node,ast.If) and isinstance(node.test,ast.Compare):
                    if any(isinstance(n,ast.Name) and n.id=='__name__' for n in ast.walk(node.test)) and any(
                        isinstance(n,ast.Constant) and n.value=='__main__' for n in ast.walk(node.test)):
                        guard=True
            if not guard and role in {'analysis','support','review'}:
                notes.append('No main guard detected. Inspect module-level effects before import.')
        if re.search(rb'/(?:mnt/data|workspace|home/[\w.-]+|media/[\w.-]+|Users/[\w.-]+)(?:/|\b)',blob):
            notes.append('Original contains machine-specific path literals. Review inputs and outputs.')
        if b'vdm_rt' in blob and role in {'analysis','support','review'}:
            notes.append('Original references vdm_rt. Check runtime coupling before use.')
    if path.startswith('vdm_data_analysis/'):
        notes.append('Historical VDM schema. Confirm source records, channel definitions and timebase.')
    if p.name in {'vdm_convert.py','run_all.py'} and '/Aura_VDM/' in path:
        notes.append('Aura README records a failed event or speech schema match.')
    if p.name=='run_node_correspondence_matching.py':
        notes.append('Historical assignment builds a quadratic cost matrix.')
    if p.name=='00_build_tick_table_core.py':
        notes.append('Requires both ute_text_count and ute_in_count columns. Drops duplicate t and expands integer ticks across gaps.')
    if p.name=='01_compute_snapshot_metrics.py':
        notes.append('Use --snap_dir as declared by argparse. The historical README example uses --h5_dir.')
    if p.name=='run_dashboard.py':
        notes.append('Supply a fresh --out destination to retain the historical recording.')
    if family=='walker':
        notes.append('Historical probe. Review external imports and source state before launching.')
    if role in {'fixture','test','runtime'}:
        notes.append('Archived context, kept outside the native analysis import path.')
    if '!/' in path: notes.append('Nested archive origin.')
    return dict(id=identifier(path),family=family,role=role,name=p.name,summary=summary,path=path,
        sha256=digest(blob),bytes=len(blob),imports=sorted(imports),flags=sorted(set(flags)),
        arguments=list(dict.fromkeys(arguments)),notes=notes,syntax_error=error,main_guard=guard)

def walk(z, prefix='', depth=0):
    seen=set()
    for item in z.infolist():
        p=PurePosixPath(item.filename)
        if (p.is_absolute() or '..' in p.parts or any(c in item.filename for c in ('\\',':','\x00','!/')) or
                stat.S_ISLNK(item.external_attr>>16)):
            raise ValueError(f'Unsafe path {item.filename!r}')
        if item.is_dir(): continue
        if item.file_size > 512_000_000 or depth>4:
            raise ValueError('Unexpected input size or archive depth')
        if depth==0: p=p.relative_to('Analysis_Tools')
        path=prefix+str(p)
        if path in seen: raise ValueError(f'Duplicate member {path}')
        seen.add(path)
        data=z.read(item)
        yield path,data
        if p.suffix.lower()=='.zip':
            with ZipFile(BytesIO(data)) as nested:
                yield from walk(nested, path+'!/', depth+1)

def priority(path):
    if path.startswith('tools/'): preferred=0
    elif path.startswith('Mirum_Cognition_Analytics/'): preferred=1
    elif path.startswith('vdm_data_analysis/'): preferred=2
    else: preferred=3
    return ('!/' in path,preferred,len(path),path)

def write_assets(archive,resources):
    resources.mkdir(parents=True,exist_ok=True)
    rows={}
    entries={}
    selected={}
    with ZipFile(archive) as z:
        for path,blob in walk(z):
            if path in rows: raise ValueError(f'Conflicting origin {path}')
            family,role=kind(path)
            key=digest(blob)
            rows[path]=dict(path=path,bytes=len(blob),sha256=key,kind=role,family=family)
            if PurePosixPath(path).suffix in SCRIPT_TYPES: entries[path]=script_info(path,blob)
            if include(path):
                selected[path]=blob
    def unique_paths(paths):
        result={}
        for path in sorted(paths,key=priority): result.setdefault(rows[path]['sha256'],path)
        return result
    origins=unique_paths(rows)
    scripts=unique_paths(entries)
    selected_paths=unique_paths(selected)
    payload={path.replace('!/', '.d/'):selected[path] for path in selected_paths.values()}
    assert len(payload)==len(selected_paths)
    with ZipFile(resources/'sources.zip','w',compression=ZIP_DEFLATED,compresslevel=9) as out:
        for path in sorted(payload):
            entry=ZipInfo(path,(1980,1,1,0,0,0))
            entry.external_attr=0o100644<<16
            out.writestr(entry,payload[path],compress_type=ZIP_DEFLATED,compresslevel=9)
    with (resources/'inventory.csv').open('w',encoding='utf-8',newline='') as fh:
        writer=csv.DictWriter(fh,fieldnames=['path','bytes','sha256','kind','family','canonical_path','source'],lineterminator='\n')
        writer.writeheader()
        for path,row in sorted(rows.items()):
            key=row['sha256']
            row['canonical_path']=origins[key]
            source=selected_paths[key].replace('!/', '.d/') if path in selected else ''
            row['source']=source
            writer.writerow(row)
            if path in entries:
                entries[path].update(source=source,canonical=identifier(scripts[key]))
    tools=sorted(entries.values(),key=lambda r: (r['family'],r['path']))
    (resources/'tools.json').write_text(json.dumps(tools,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return rows,tools

def verify(resources):
    with (resources/'inventory.csv').open(encoding='utf-8',newline='') as fh: records=list(csv.DictReader(fh))
    rows={x['path']:x for x in records}
    assert len(rows)==len(records)
    paths=set()
    with ZipFile(resources/'sources.zip') as z:
        assert len(z.namelist())==len(set(z.namelist()))
        hashes={n:digest(z.read(n)) for n in z.namelist()}
        assert len(set(hashes.values()))==len(hashes)
        assert set(hashes)=={r['source'] for r in records if r['source']}
        for r in records:
            assert rows[r['canonical_path']]['sha256']==r['sha256']
            if r['source']:
                out=r['path'].replace('!/', '.d/')
                assert out.casefold() not in paths
                paths.add(out.casefold())
                assert hashes[r['source']]==r['sha256']
                assert z.getinfo(r['source']).file_size==int(r['bytes'])
                if r['path'].endswith('/run_four_proofs_fullrun.py'):
                    b=z.read(r['source'])
                    lines=b.splitlines(keepends=True)
                    assert lines[456].count(b'\\"')==2
                    lines[456]=lines[456].replace(b'\\"',b'"')
                    ast.parse(b''.join(lines))
    tools=json.loads((resources/'tools.json').read_text(encoding='utf-8'))
    ids={item['id']:item for item in tools}
    assert len(ids)==len(tools)
    assert {t['path'] for t in tools}=={n for n in rows if PurePosixPath(n).suffix in SCRIPT_TYPES}
    for item in tools:
        assert item['source'] and item['source']==rows[item['path']]['source']
        assert item['sha256']==ids[item['canonical']]['sha256']==rows[item['path']]['sha256']
    assert all(r['source'] for r in records if r['path'].startswith(DASH) and '!/' not in r['path'])
    assert all(t['role'] in ROLE_LABEL and t['family'] in FAMILIES for t in tools)
    with ZipFile(resources/'sources.zip') as z:
        def read(path):
            return z.read(rows[path]['source'])
        manifest=json.loads(read(DASH+'FILE_SHA256_MANIFEST.json'))['files']
        for path,entry in manifest.items():
            data=read(DASH+path)
            assert len(data)==entry['size_bytes'] and digest(data)==entry['sha256']
        prefix='Mirum_Pulse_Study/analytics/'
        provenance=csv.DictReader(read(prefix+'instruments.csv').decode().splitlines())
        for entry in provenance:
            assert digest(read(prefix+'instruments/'+entry['file']))==entry['sha256']
    return records,tools

def document(rows, tools):
    total=len(rows)
    relatives=sum('!/' in r['path'] for r in rows)
    py=[t for t in tools if t['name'].endswith('.py')]
    nested=[t for t in tools if '!/' in t['path']]
    canonical=[t for t in tools if t['id']==t['canonical']]
    cli=[t for t in tools if t['main_guard'] and t['arguments'] and native_candidate(t['path'])]
    selected=[r for r in rows if r['source']]
    assert all(t['id']!=t['canonical'] for t in nested)
    lines=[f"""# Original instrument catalog

This is a static source index for §Mirum_Analysis_Tools-20261213-185642.zip§. Use the library's native commands for routine analysis. Use the sources here when reproducing a specific historical measurement or checking how the original measured it.

**Original archive SHA-256** §{ORIGINAL}§

The source tree contains {total-relatives:,} ordinary files including {sum(r['kind']=='archive' for r in rows)} ZIP containers. The containers add {relatives:,} file paths. Across the {total:,} paths there are {len({r['sha256'] for r in rows}):,} distinct byte strings. Counts exclude directory entries. A sum of file sizes would count the nested contents twice.

## What is preserved

| Index | Contents |
|---|---|
| §mirum_analysis/resources/inventory.csv§ | Every file path, byte count, digest, category, family, representative path and bundled source if available |
| §mirum_analysis/resources/tools.json§ | {len(tools)} script origins with purpose, role, arguments, imports, static cautions and canonical IDs |
| §mirum_analysis/resources/sources.zip§ | {len(set(r['source'] for r in selected))} unique payloads restoring {len(selected)} selected files, including every script, original notices, configuration, selected documentation, the complete offline cognitive dashboard and the regime observer's three fixtures |

All original code bytes are preserved, including the historical defect described below. Other run data, outputs, author exchanges and caches generally stay in the original archive. Retrieve them by exact path and digest. Keep archived sources in a separate work tree. Some launch experiments, change files, import the runtime or assume machine-specific paths. Original licenses and third-party notices travel with their files. The current library does not import the archived code.

### Source counts

The archive contains {len(py)-sum('!/' in t['path'] for t in py)} ordinary Python files and {sum('!/' in t['path'] for t in py)} nested Python copies. The {len(py)} Python origins resolve to {len({t['sha256'] for t in py})} distinct Python bodies. The other original scripts are shell and JavaScript. Every nested script has an exact outer copy.

| Role | Origins | Unique representatives | Purpose |
|---|---:|---:|---|"""]
    for role,label in ROLE_LABEL.items():
        lines.append(f"| {role} | {sum(t['role']==role for t in tools)} | {sum(t['role']==role for t in canonical)} | {label} |")
    lines.append(f"""| **Total** | **{len(tools)}** | **{len(canonical)}** | |

An origin represents one path. A representative is one exact SHA-256 identity, counted under its selected path's role. Selection prioritizes a direct file, the cleaned §tools§ branch, cognition packages, VDM packages, then other locations. This chooses a convenient copy of identical bytes. Different revisions remain distinct. A family can contain several implementations or a script used with multiple datasets.

## Finding an original

Paths start inside §Analysis_Tools/§. A nested ZIP member is written as §archive.zip!/directory/file§. In a restored directory it becomes §archive.zip.d/directory/file§. In the inventory, §canonical_path§ identifies an identical file. A nonempty §source§ identifies the one ZIP member whose bytes restore that path. To rebuild sibling imports, restore each selected destination including aliases. Extracting the inner ZIP alone omits repeated paths.

Each tool has a stable slug with a path-digest suffix. §canonical§ refers to another tool ID or the same ID. §arguments§ and §flags§ record statically detected argparse declarations. §imports§ lists syntactic imports, including optional and local modules. §main_guard§ indicates a detected main guard. Inspect defaults, dynamic arguments, environment and dependencies in the actual file before using it. Scripts with checked syntax can still depend on unavailable runs or external scientific libraries.

### Offline historical displays and fixtures

Open §{DASH}MIRUM_Dashboard.html§ in the restored tree to explore the recorded 15,040 ticks. The original dashboard manifest verifies all 30 listed files. Keep the original HTML and pass a fresh §--out§ when rebuilding. The 14 entries in §Mirum_Pulse_Study/analytics/instruments.csv§ also match their restored source hashes.

The regime observer directory §Mirum_Cognition_Analytics/Mirum_Cognitive_Runtime_Paper_Reuse_v0.1/§ includes its snapshot metrics, transition events and input-flag fixture. Use the original README's parameter choices only for the historical fixture. Leave historical expected-input labels out of new work unless the design independently specifies them.

### Corrections that affect reuse

- §tools/data_analysis/README.md§ separates current state observations from historical speech and composer measures. Keep the historical §say§ channel on the VDM/Aura branch. Preserve modern UTE input, reafference and motor activity in their own fields.
- The archived core tick builder drops duplicate §t§ values and expands missing ticks. It calls §.fillna()§ on both §ute_in_count§ and §ute_text_count§. The fallback integer cannot support that method if either column is absent. Inspect the original gaps before using its table.
- The snapshot script §01_compute_snapshot_metrics.py§ requires §--snap_dir§, as its parser specifies. The original README uses §--h5_dir§, which belongs to a different script.
- The F3 and F15 event-based correction reports nine territories in three recovered segments. The ranges are 9343–10489, 12441–12930 and 15537–15924. There are gaps between them. Keep the scope of any constancy claim to those intervals.
- §vdm_data_analysis/Aura_VDM/aura_analysis_bundle/README.md§ records an empty event projection in §vdm_convert.py§ and a speech-schema failure in §run_all.py§. Confirm event counts against the source before interpreting the historical panels.
- The only failed Python syntax check is §vdm_data_analysis/bundles/vdm_four_proofs_fullrun_from_snapshots_v1/scripts/run_four_proofs_fullrun.py§. Preserve its original. In a separate working copy, remove the two stray backslashes on line 457 to obtain the line below. The modified bytes pass Python AST parsing. The historical dataset and numerical outputs still require a separate reproduction.

§§§python
    plt.xticks(range(len(epochs)), [f"{'{'}e['start']{'}'}-{'{'}e['end']{'}'}" for e in epochs], rotation=45, ha='right')
§§§

## Independent check of Aura O-information

The source at §vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/run_consciousness_suite_aura.py§ uses §gaussian_mi_matrix§ on nine measured channels. Its dual total correlation calculation omits the joint term §½ ln det Σ§. With entropy constants canceled, Gaussian DTC is the joint log volume minus the sum of the single-channel conditional log standard deviations. O-information is TC minus DTC. The omitted joint term makes the result sensitive to the units of an individual signal.

I checked the original nine-channel table and its §window_TC_DTC_O.csv§ using QR factorization of centered observations for joint log volume and nine separate least-squares residuals for conditional log scales. The production routine uses eigenvalues and a precision diagonal instead. Appending square-root ridge rows to the observations isolates the original term error from the choice of regularization.

| First interval, ticks 9343–9492 | O-information |
|---|---:|
| Archived value at center tick 9418 | −26.2388694034 nats |
| Archived formula after multiplying complexity by 1,000 | −19.3311141244 nats |
| Joint term restored with the original ridge | +1.4690971496 nats |
| Corrected estimate without the ridge, either unit convention | +2.6989525064 bits |

The independent implementation and library agreed on all 502 eligible windows within 4 × 10⁻¹² bits for TC, DTC and O in this run. Another 234 windows had a constant channel and 30 crossed a tick gap. Of the eligible windows, 385 had positive O after the term repair alone and 334 had positive O after removing the ridge as well. The overlapping windows describe one recording. Any conclusion based on the original all-negative series needs reanalysis, including downstream uses in §f7_infoflow_higherorder_landscape.py§. The [information-flow guide](flow.md) gives the definitions and controls.

Reproduce from the project root using the unchanged original ZIP. The audit validates the original SHA-256 and tests both independent synthetic channels and the historical data. It prints JSON on successful comparison.

§§§sh
python tests/independent_information.py /path/to/Mirum_Analysis_Tools-20261213-185642.zip
§§§

## Current-use source candidates

The §tools/§ tree contains {len(cli)} scripts with both a detected main guard and declared command-line arguments. These are candidates for original-method inspection. The count measures interface availability. Supplied files, dependency versions and results need separate validation. Read the current-use README first. Use the restored root as the import root when a script imports §tools.data_analysis.common§.

| Source | Static positional and option names |
|---|---|""")
    for t in sorted(cli,key=lambda t:t['path']):
        lines.append(f"| §{t['path']}§ | §{' '.join(t['arguments'])}§ |")
    lines.append("""
## Instrument families

For each family, the table gives a representative path for every distinct analysis, review or support script. Runtime, test and fixture paths are searchable in the full machine index. The ID distinguishes different versions with the same filename. §CLI§ means a main guard and explicit argparse parameters were found. §Inspect§ includes modules, templates and fixed-path programs.
""")
    for family,(usage,caution) in FAMILIES.items():
        reps=[t for t in canonical if t['family']==family and t['role'] in {'analysis','review','support'}]
        lines.extend([f"### {family}","",usage+" "+caution,""])
        if reps:
            lines.extend(["| ID and purpose | Source | Entry |","|---|---|---|"])
            for t in reps:
                label='Syntax repair' if t['syntax_error'] else 'CLI' if t['main_guard'] and t['arguments'] else 'Inspect'
                lines.append(f"| §{t['id']}§ · {t['summary']} | §{t['path']}§ | {label} |")
            lines.append("")
    return '\n'.join(lines).replace('§',chr(96)).rstrip()+'\n'

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path)
    p.add_argument('--project',type=Path,default=ROOT/'project')
    p.add_argument('--check-only',action='store_true')
    args=p.parse_args()
    resources=args.project/'mirum_analysis'/'resources'
    if not __debug__: p.error('Enable Python assertions to run the integrity checks.')
    if not args.check_only:
        archive=args.archive or ROOT/'original'/'Mirum_Analysis_Tools-20261213-185642.zip'
        with archive.open('rb') as fh: checksum=hashlib.file_digest(fh,'sha256').hexdigest()
        if checksum!=ORIGINAL: p.error('This catalog is pinned to a different archive digest.')
        write_assets(archive,resources)
    rows,tools=verify(resources)
    out=args.project/'docs'/'catalog.md'
    body=document(rows,tools)
    if args.check_only:
        assert out.read_text(encoding='utf-8')==body
    else:
        out.parent.mkdir(exist_ok=True)
        out.write_text(body,encoding='utf-8',newline='\n')
    print(json.dumps(dict(origins=len(rows),scripts=len(tools),script_hashes=len({s['sha256'] for s in tools}),
                          paths=sum(bool(r['source']) for r in rows),payloads=len({r['source'] for r in rows if r['source']}))))

if __name__=='__main__':
    main()
