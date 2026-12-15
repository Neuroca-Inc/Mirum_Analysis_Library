// Local dashboard catalog and typed forms. The Python registry owns all tool definitions.
(() => {
  'use strict';

  const make = (tag, cls, text) => {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text != null) item.textContent = text;
    return item;
  };
  const btn = (label, cls) => {
    const b = make('button', cls, label);
    b.type = 'button';
    return b;
  };
  const svg = kind => {
    const paths = {
      folder: 'M1.5 4h6l2 2h7v9h-15zM2 8h14',
      arrow: 'M3 9h12m-5-5 5 5-5 5',
      find: 'M12 12l4 4 M13 7.5a5.5 5.5 0 1 1-11 0 5.5 5.5 0 1 1 11 0',
      reset: 'M3 8a6 6 0 1 1 1 4M3 3v5h5',
      chevron: 'M7 5l4 4-4 4'
    };
    const ns = 'http://www.w3.org/2000/svg';
    const icon = document.createElementNS(ns, 'svg');
    icon.setAttribute('viewBox','0 0 18 18');
    icon.setAttribute('aria-hidden','true');
    const p = document.createElementNS(ns,'path');
    p.setAttribute('d', paths[kind]);
    icon.append(p);
    return icon;
  };

  window.analysisView = function analysisView(target, preset = {}) {
    const studio = window.MirumStudio;
    const tools = studio.catalog;
    const toolMap = new Map(tools.map(t => [t.id, t]));
    const groups = [...new Set(tools.map(t => t.group))];
    const drafts = new Map();
    const root = make('div','analysis');
    target.replaceChildren(root);
    if (!tools.length) {
      root.append(make('p', '', 'No analysis tools are registered.'));
      return;
    }

    if (preset.tool && !toolMap.has(preset.tool)) {
      studio.error(new Error('This tool is unavailable. Choose another analysis.'));
      preset = {source:preset.source};
    }
    let active = toolMap.get(preset.tool || 'run') || tools[0];
    let source = preset.source || '';
    let busy = false;
    drafts.set(active.id, {...preset.params});
    const catalog = make('div','an-catalog');
    const head = make('div','an-searchbox');
    const caption = make('div','an-caption');
    const count = make('span','an-count');
    count.setAttribute('role','status');
    caption.append(make('h2', '', 'Analysis tools'), count);
    const searchBox = make('div','an-search');
    const search = make('input');
    search.type = 'search';
    search.id = 'analysis-search';
    search.placeholder = 'Search tools';
    search.setAttribute('aria-label','Search tools');
    searchBox.append(svg('find'),search);
    const group = make('select');
    group.id = 'analysis-group';
    group.setAttribute('aria-label','Tool group');
    group.add(new Option('All groups',''));
    for (const name of groups) group.add(new Option(name, name));
    const list = make('div','an-list');
    list.setAttribute('role','navigation');
    list.setAttribute('aria-label','Available analysis tools');
    head.append(caption, searchBox, group);
    catalog.append(head, list);

    const form = make('form','an-form');
    form.autocomplete = 'off';
    root.append(catalog, form);

    function showTools() {
      const q = search.value.toLowerCase().trim().split(/\s+/);
      let shown = 0;
      list.replaceChildren();
      for (const name of groups) {
        if (group.value && group.value !== name) continue;
        const box = make('div','an-section');
        const label = make('h3','an-category',name);
        box.append(label);
        for (const t of tools) {
          if (t.group !== name) continue;
          const tokens = [t.id, t.label, t.description, t.group, t.input_label].join(' ').toLowerCase();
          if (!q.every(word => tokens.includes(word))) continue;
          shown++;
          const choice = btn('', 'an-choice');
          choice.dataset.tool = t.id;
          choice.title = t.id + ' · ' + t.description;
          choice.append(make('span','',t.label), svg('chevron'));
          if (t.id === active.id) choice.setAttribute('aria-current','true');
          choice.onclick = () => {
            if (busy) return;
            active = t;
            list.querySelector('[aria-current]')?.removeAttribute('aria-current');
            choice.setAttribute('aria-current','true');
            renderForm();
            if (root.clientWidth < 700) form.scrollIntoView({block:'nearest'});
          };
          box.append(choice);
        }
        if (box.childElementCount > 1) list.append(box);
      }
      count.textContent = shown === tools.length ? String(shown) : shown + ' / ' + tools.length;
      if (!shown) {
        const empty = make('div','an-no-match','No matching tools.');
        const clear = btn('Clear filters','outline');
        clear.onclick = () => { search.value=''; group.value=''; showTools(); search.focus(); };
        empty.append(clear);
        list.append(empty);
      }
      list.scrollTop = 0;
    }

    search.oninput = group.onchange = showTools;
    search.onkeydown = event => {
      const top = list.querySelector('button');
      if (event.key === 'Enter' || event.key === 'ArrowDown') {
        event.preventDefault();
        if (event.key === 'Enter') top?.click();
        else top?.focus();
      }
    };
    list.onkeydown = event => {
      if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
      event.preventDefault();
      const choices = [...list.querySelectorAll('button')];
      const next = choices.indexOf(event.target) + (event.key === 'ArrowUp' ? -1 : 1);
      (next < 0 ? search : choices[next])?.focus();
    };

    // User selections survive a switch to a different instrument on this page.
    // The input path follows the user. Each instrument retains its own options.
    function renderForm() {
      const tool = active;
      if (!drafts.has(tool.id)) drafts.set(tool.id, {});
      const draft = drafts.get(tool.id);
      const fields = tool.fields || [];
      const controls = new Map();
      const scroll = make('div','an-settings');
      const title = make('div','an-heading');
      title.append(make('h1','',tool.label),make('code','',tool.id));
      const description = make('p','an-description',tool.description);
      scroll.append(title,description);

      const inputArea = make('div','an-inputs');
      const options = make('div','an-options');
      const connections = (studio.jobs || []).filter(j => j.kind === 'run' &&
        j.state === 'completed' && j.run).slice(0,30);

      function addPathButtons(to, field, control) {
        const pick = btn('Browse','outline an-browse');
        pick.prepend(svg('folder'));
        pick.setAttribute('aria-label','Browse for ' + field.label);
        pick.disabled = !studio.connected;
        pick.onclick = async () => {
          pick.disabled = true;
          try {
            const selected = await studio.browse(control.value);
            if (selected) {
              control.value = selected;
              control.dispatchEvent(new Event('input'));
            }
          } catch (err) {
            studio.error(err);
          } finally {
            pick.disabled = !studio.connected;
          }
        };
        to.append(pick);
        if (!connections.length || !tool.accepts_run || !['source','other'].includes(field.key)) return;
        const recent = make('select','an-recent');
        recent.setAttribute('aria-label','Recent runs for ' + field.label);
        recent.add(new Option('Recent runs',''));
        for (const r of connections) {
          const item = new Option((r.label || r.id) + ' · ' + r.id,r.run);
          item.title = r.run;
          recent.add(item);
        }
        recent.onchange = () => {
          if (!recent.value) return;
          control.value = recent.value;
          control.dispatchEvent(new Event('input'));
          recent.value = '';
        };
        to.append(recent);
      }

      function addControl(field, parent) {
        const {key, label, type, required} = field;
        const wrap = make('div','an-field');
        wrap.dataset.field = key;
        const id = key === 'source' ? 'analysis-source' : 'analysis-option-' + key;
        const caption = make('label','an-label',label);
        caption.htmlFor = id;
        const value = key === 'source' ? source : draft[key] ?? field.default ?? '';
        if (required) caption.append(make('span','an-necessary','*'));
        const input = make(type === 'select' ? 'select' : 'input');
        input.id = id;
        input.name = key;
        input.required = !!required;
        controls.set(key,input);
        if (type === 'select') {
          if (!required && !field.default && !field.options.includes('')) input.add(new Option('Default',''));
          for (const s of field.options) input.add(new Option(s,s));
          input.value = value;
        } else {
          input.type = ['checkbox','number'].includes(type) ? type : 'text';
          if (type === 'number') {
            input.step = field.step ?? 'any';
            if (field.min != null) input.min = field.min;
            if (field.max != null) input.max = field.max;
          }
          if (type === 'checkbox') input.checked = value === true;
          else {
            input.spellcheck = false;
            input.value = value;
            input.placeholder = field.placeholder || (type === 'path' ? 'Local file or folder' : '');
          }
        }
        const remember = () => {
          if (key === 'source') source = input.value;
          else draft[key] = type === 'checkbox' ? input.checked : input.value;
        };
        input.oninput = input.onchange = remember;
        if (type === 'checkbox') {
          caption.prepend(input);
          wrap.classList.add('an-flag');
          wrap.append(caption);
        } else if (type === 'path') {
          const path = make('div','an-path');
          path.append(input);
          addPathButtons(path, field, input);
          wrap.append(caption,path);
        } else {
          wrap.append(caption,input);
        }
        if (field.hint) {
          const hint = make('div','an-help',field.hint);
          hint.id = id + '-hint';
          wrap.append(hint);
          input.setAttribute('aria-describedby', hint.id);
        }
        parent.append(wrap);
        return input;
      }

      // Use the same native route identifiers as the checked command builder.
      function addInstrumentPicker(field) {
        const wrap = make('div','an-instruments');
        const top = make('div','an-caption');
        const coverage = field.key === 'require';
        const heading = make('h3','',coverage ? field.label : 'Instruments');
        const clear = btn(coverage ? 'Clear requirements' : 'Use automatic selection','an-link');
        top.append(heading,clear);
        const grid = make('div','an-picks');
        grid.setAttribute('role','group');
        grid.setAttribute('aria-label',heading.textContent);
        const selected = new Set(String(draft[field.key] ?? '').split(',').map(s=>s.trim()).filter(Boolean));
        const ctrl = make('input');
        ctrl.type = 'hidden';
        ctrl.name = field.key;
        ctrl.id = 'analysis-option-' + field.key;
        controls.set(field.key,ctrl);
        const status = make('div','an-help');
        status.setAttribute('role','status');
        const update = () => {
          ctrl.value = [...selected].join(',');
          draft[field.key] = ctrl.value;
          status.textContent = coverage
            ? 'All compatible instruments run. Missing checked instruments fail the coverage check.'
            : selected.size ? selected.size + ' selected' :
              'Automatic selection runs the instruments supported by this input.';
          clear.disabled = !selected.size;
        };
        for (const id of field.choices) {
          const entry = toolMap.get(id);
          const check = make('input');
          check.type = 'checkbox';
          check.value = id;
          check.checked = selected.has(id);
          const label = make('label','an-option',entry?.label || id);
          label.prepend(check);
          label.title = entry?.description || id;
          check.onchange = () => {
            if (check.checked) selected.add(id);
            else selected.delete(id);
            update();
          };
          grid.append(label);
        }
        clear.onclick = () => {
          selected.clear();
          for (const c of grid.querySelectorAll('input')) c.checked = false;
          update();
        };
        update();
        wrap.append(top, grid, status, ctrl);
        scroll.append(wrap);
      }

      addControl({key:'source',label:tool.input_label,required:true,type:'path'},inputArea);
      for (const field of fields.filter(f => f.type === 'path')) addControl(field,inputArea);
      scroll.append(inputArea);
      for (const field of fields) {
        if (field.type === 'path') continue;
        if (field.choices?.length) {
          addInstrumentPicker(field);
        } else addControl(field,options);
      }
      if (options.childElementCount) {
        const bar = make('div','an-caption an-subhead');
        const reset = btn('Reset options','an-link');
        reset.prepend(svg('reset'));
        reset.onclick = () => {
          const nextDraft = {};
          for (const f of fields) {
            if (f.type === 'path' || f.choices?.length) nextDraft[f.key] = draft[f.key];
          }
          drafts.set(tool.id,nextDraft);
          const y = scroll.scrollTop;
          renderForm();
          form.firstElementChild.scrollTop = y;
        };
        bar.append(make('h3','','Parameters'),reset);
        scroll.append(bar, options);
      }

      const action = make('div','an-action');
      const tip = make('div','an-action-info');
      const launch = btn('Run analysis','solid');
      launch.id = 'analysis-run';
      launch.type = 'submit';
      launch.append(svg('arrow'));
      launch.disabled = !studio.connected || busy;
      if (studio.connected) {
        tip.textContent = 'Each job writes to a new output folder. Track it in Jobs.';
      } else {
        tip.append('Start the local dashboard with ', make('code','','python3 -B start.py --browser'),
          ' to browse files and run analyses.');
      }
      action.append(tip, launch);
      form.replaceChildren(scroll, action);
      form.onsubmit = async event => {
        event.preventDefault();
        if (!studio.connected || busy || !form.reportValidity()) return;
        function warn(key, message) {
          const input = controls.get(key);
          input.setCustomValidity(message);
          input.reportValidity();
          input.setCustomValidity('');
        }
        const primary = controls.get('source').value.trim();
        if (!primary) return warn('source','Choose an input file or directory.');
        const params = {};
        for (const field of fields) {
          const control = controls.get(field.key);
          if (field.required && !control.value.trim()) return warn(field.key,field.label + ' is required.');
          if (field.type === 'checkbox') params[field.key] = control.checked;
          else if (control.value.trim()) {
            params[field.key] = field.type === 'number' ? control.valueAsNumber : control.value.trim();
            if (field.step === 1 && !Number.isSafeInteger(params[field.key])) {
              return warn(field.key,field.label + ' requires a safe integer.');
            }
          }
        }
        // Catch common combinations before queueing. The server validates all arguments.
        if (tool.id === 'transition' && (params.at != null) === !!params.drop) {
          return warn('at','Choose either a step tick or a list of drop columns.');
        }
        if (tool.id === 'rhythm' && !(params.fit_start < params.fit_stop &&
            params.fit_stop <= params.evaluate_start && params.evaluate_start < params.evaluate_stop)) {
          return warn('fit_start','Choose non-overlapping intervals with calibration before evaluation.');
        }
        if (tool.id === 'verify' && params.input_b && !params.input_a) {
          return warn('input_a','Enter the first input before adding the second.');
        }
        if (['dashboard','cognitive'].includes(tool.id) && params.other && params.member) {
          return warn('member','Choose a file within a ZIP only when using a single input.');
        }
        busy = true;
        launch.disabled = true;
        try {
          await studio.startAnalysis({tool:tool.id, source:primary, params});
        } catch (err) {
          studio.error(err);
        } finally {
          busy = false;
          const current = form.querySelector('#analysis-run');
          if (current) current.disabled = !studio.connected;
        }
      };
    }
    showTools();
    renderForm();
    const selected = list.querySelector('[aria-current]');
    if (selected) list.scrollTop = Math.max(0, selected.getBoundingClientRect().top - list.getBoundingClientRect().top - 55);
  };
})();
