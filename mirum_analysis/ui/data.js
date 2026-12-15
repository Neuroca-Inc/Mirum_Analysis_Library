// Local tables for the Mirum dashboard. A missing observation always stays missing.
const MirumData = (() => {
  'use strict';
  const isRow = v => v !== null && typeof v === 'object' && !Array.isArray(v);
  const eventClocks = ['tick', 'endo_tick', 'tick_idx', 't', 'step', 'update_index',
    'center_tick', 'start_tick', 'first_tick', 'tick_to', 'event_tick', 'time',
    'time_s', 'timestamp', 'ts', 'wall_time_s', 'run_elapsed_s'];
  const clocks = [...eventClocks, 'lag', 'lag_samples', 'scale_ticks', 'scale',
    'frequency_per_endo_tick', 'frequency', 'epsilon', 'eps'];
  const decimal = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;
  function field(key) {
    if (!key.trim() || ['__proto__', 'constructor', 'prototype'].includes(key))
      throw Error('A column has a blank or reserved name.');
    return key;
  }
  function value(cell) {
    if (cell == null) return null;
    if (typeof cell === 'boolean') return +cell;
    if (typeof cell === 'number') return Number.isFinite(cell) ? cell : null;
    if (typeof cell !== 'string') throw Error('Expected scalar table cells.');
    const s = cell.trim();
    if (!s || /^(?:null|none|nan|[+-]?inf(?:inity)?)$/i.test(s)) return null;
    if (/^(?:true|false)$/i.test(s)) return +(s.toLowerCase() === 'true');
    if (!decimal.test(s)) return cell;
    const n = Number(s);
    if (Math.abs(n) > Number.MAX_SAFE_INTEGER) return cell;
    return Number.isFinite(n) ? n : null;
  }
  function finish(name, columns, length) {
    const fields = Object.keys(columns);
    if (!length || !fields.length) throw Error('No rows with scalar fields in ' + name + '.');
    const numeric = fields.filter(k => {
      const vals = columns[k];
      while (vals.length < length) vals.push(null);
      return vals.some(Number.isFinite) && vals.every(v => v === null || Number.isFinite(v));
    });
    const x = clocks.map(c => numeric.find(k => k.toLowerCase() === c)).find(Boolean) || '';
    return {name, columns, numeric, fields, length, x};
  }
  function fromRows(rows, name = 'Table') {
    const columns = Object.create(null);
    let length = 0;
    function put(key, cell) {
      const a = columns[key] ??= Array(length).fill(null);
      const v = value(cell);
      if (a.length > length) {
        if (a[length] !== v) throw Error('Conflicting ' + key + ' at row ' + (length + 1) + '.');
        return;
      }
      while (a.length < length) a.push(null);
      a.push(v);
    }
    function flatten(row, prefix, depth) {
      if (depth > 12) throw Error('Use a flatter table for deeply nested JSON.');
      for (const key of Object.keys(row)) {
        const cell = row[key], k = prefix + field(key);
        // Sparse event maps can have millions of cell IDs. Their native
        // analysis belongs to the pulse/field instruments, never a dense matrix.
        if (Array.isArray(cell) || (isRow(cell) && /^evt_.*_dict$/.test(key))) continue;
        if (isRow(cell)) {
          const next = k === 'metrics' || k === 'telemetry' ? '' :
            k === 'utd_spool' ? 'utd_spool_' : k + '.';
          flatten(cell, next, depth + 1);
        } else put(k, cell);
      }
    }
    for (const row of rows) {
      if (!isRow(row)) throw Error('Expected a JSON object at row ' + (length + 1) + '.');
      flatten(row, '', 0);
      length++;
    }
    return finish(name, columns, length);
  }
  function fromColumns(obj, name) {
    const columns = Object.create(null);
    let length;
    for (const [key, vals] of Object.entries(obj)) {
      if (!Array.isArray(vals)) continue;
      if (length !== undefined && vals.length !== length)
        throw Error('Column lengths differ in ' + name + ' at ' + key + '.');
      length = vals.length;
      columns[field(key)] = vals.map(value);
    }
    return finish(name, columns, length);
  }

  // Build columns directly, including quoted separators, escaped quotes and newlines.
  function delimited(text, name, sep) {
    const columns = Object.create(null);
    let fields, cells = [], i = 0, count = 0;
    while (i < text.length) {
      const start = i;
      let s = '';
      if (text[i] === '"') {
        i++;
        for (;;) {
          const end = text.indexOf('"', i);
          if (end === -1) throw Error('Unclosed quote near record ' + (count + 1) + '.');
          s += text.slice(i, end);
          i = end + 1;
          if (text[i] !== '"') break;
          s += '"';
          i++;
        }
        if (i < text.length && text[i] !== sep && !/[\r\n]/.test(text[i]))
          throw Error('Unexpected text after a closing quote.');
      } else {
        while (i < text.length && text[i] !== sep && text[i] !== '\r' && text[i] !== '\n') {
          if (text[i] === '"') throw Error('Unexpected quote in an unquoted field.');
          i++;
        }
        s = text.slice(start, i);
      }
      const blank = !cells.length && i === start;
      cells.push(s);
      if (text[i] === sep) {
        i++;
        if (i < text.length) continue;
        cells.push('');
      }
      if (text[i] === '\r') i++;
      if (text[i] === '\n') i++;
      if (!blank) {
        if (!fields) {
          fields = cells.map(k => field(k.trim()));
          if (new Set(fields).size !== fields.length) throw Error('Duplicate column name.');
          for (const k of fields) columns[k] = [];
        } else {
          if (cells.length !== fields.length)
            throw Error('Expected ' + fields.length + ' columns at data row ' + (count + 1) + '.');
          for (let j = 0; j < fields.length; j++) columns[fields[j]].push(value(cells[j]));
          count++;
        }
      }
      cells = [];
    }
    return finish(name, columns, count);
  }
  // The JSON parser may already have rounded a clock or cell ID when the
  // reviver runs. Retain the original token or fail closed on older engines.
  function exactNumber(key, v, context) {
    if (typeof v !== 'number' || Math.abs(v) <= Number.MAX_SAFE_INTEGER) return v;
    if (context?.source) return context.source;
    throw RangeError('Unsafe integer in JSON. Quote large identifiers or use a browser with JSON source support.');
  }
  function* lines(text) {
    let line = 0;
    for (const [s] of text.matchAll(/[^\r\n]*(?:\r\n?|\n|$)/g)) {
      line++;
      if (!s.trim()) continue;
      let row;
      try { row = JSON.parse(s, exactNumber); }
      catch (e) {
        if (e instanceof RangeError) throw e;
        throw Error('Invalid JSON at line ' + line + '.');
      }
      yield row;
    }
  }

  // Keep VDM telemetry, utterances and macro status on their own event clocks.
  function withClocks(row, fields) {
    const result = {...fields};
    for (const key of eventClocks) if (row[key] != null) result[key] ??= row[key];
    return result;
  }
  function eventTables(rows, name) {
    const status = [], say = [], macro = [], other = [], pending = [];
    for (const row of rows) {
      if (row?.type === 'text' && row.payload?.type === 'text') {
        pending.push(row);
      } else if (row?.type === 'text' && row.payload?.type === 'status') {
        const input = pending.map(r => r.payload.msg).filter(s => typeof s === 'string').join('\n\n');
        const item = withClocks(row, row.payload);
        item.input_text_chars ??= Array.from(input).length;
        item.input_text_words ??= (input.match(/[\p{L}\p{N}_]+/gu) || []).length;
        item.has_input ??= +Boolean(pending.length);
        status.push(item);
        pending.length = 0;
      } else if (row?.type === 'macro' && row.macro === 'say') {
        const {why, ...args} = row.args || {};
        say.push(withClocks(row, {...args, ...why, t: why?.t ?? args.t, text: args.text ?? ''}));
      } else if (row?.type === 'macro' && row.macro === 'status' && isRow(row.args)) {
        macro.push(withClocks(row, row.args));
      } else other.push(row);
    }
    if (!(status.length || say.length || macro.length)) return [fromRows(rows, name)];
    const tables = [];
    for (const [key, batch] of [['status', status], ['say', say], ['macro status', macro],
                                ['other events', other], ['pending input', pending]])
      if (batch.length) tables.push(fromRows(batch, name + ' / ' + key));
    return tables;
  }

  // A legacy dashboard contains several independent clocks and sample counts.
  function historical(run, name) {
    const out = [];
    function add(key, table) {
      const label = name + ' / ' + key;
      if (Array.isArray(table) && table.length) out.push(fromRows(table, label));
      if (isRow(table) && Object.values(table).some(v => Array.isArray(v) && v.length))
        out.push(fromColumns(table, label));
    }
    add('signals', run.signals);
    for (const [k, table] of Object.entries(run))
      if (k !== 'signals' && Array.isArray(table) && isRow(table[0])) add(k, table);
    if (Array.isArray(run.state?.tick)) {
      const {tick, pc1, pc2, pc3, phase} = run.state;
      add('state', {tick, pc1, pc2, pc3, phase});
    }
    for (const [k, v] of Object.entries(run.psd_curves || {})) add('PSD / ' + k, v);
    add('correlation integral', run.corr_dim?.curve);
    const epci = run.epci;
    if (epci?.events?.length) add('EPCI events', {tick: epci.event_ticks, epci: epci.events});
    if (epci?.baselines?.length) add('EPCI baselines', {tick: epci.baseline_ticks, epci: epci.baselines});
    return out;
  }
  function jsonTables(data, name) {
    if (Array.isArray(data)) {
      if (data.length && data.every(r => isRow(r?.signals))) return jsonTables({runs:data}, name);
      if (data.some(r => r?.type === 'text' || r?.type === 'macro')) return eventTables(data, name);
      return [fromRows(data, name)];
    }
    if (!isRow(data)) throw Error('Expected a JSON table.');
    if (Array.isArray(data.runs) && data.runs.length && data.runs.every(isRow)) {
      const out = data.runs.flatMap((r, i) => historical(r, name + ' / ' + (r.meta?.label || 'Run ' + (i+1))));
      if (out.length) return out;
    }
    if (isRow(data.signals)) {
      const out = historical(data, name);
      if (out.length) return out;
    }
    if (isRow(data.analyses) || isRow(data.tables)) {
      const out = [];
      const groups = isRow(data.analyses) ? Object.entries(data.analyses) : [['', data]];
      for (const [group, analysis] of groups) {
        for (const [key, t] of Object.entries(analysis?.tables || {})) {
          const label = [name, group, key].filter(Boolean).join(' / ');
          if (typeof t?.path === 'string' && !Array.isArray(t.rows)) continue;
          if (Array.isArray(t?.rows ?? t)) {
            const rows = t.rows ?? t;
            if (rows.length) out.push(fromRows(rows, label));
          } else if (isRow(t) && Object.values(t).some(Array.isArray)) out.push(fromColumns(t, label));
        }
      }
      if (out.length) return out;
      throw Error('No inline table rows. Open the CSV files under tables/ for this result.');
    }
    if (Array.isArray(data.rows) && isRow(data.rows[0])) return [fromRows(data.rows, name)];
    if (isRow(data.columns)) return [fromColumns(data.columns, name)];
    // Python's cognitive() returns a bare mapping of table names to row arrays.
    const items = Object.entries(data);
    if (items.length && items.every(([, v]) => Array.isArray(v) && (!v.length || isRow(v[0]))) &&
        items.some(([, v]) => v.length)) {
      return items.filter(([, rows]) => rows.length).map(([key, rows]) => fromRows(rows, name + ' / ' + key));
    }
    if (Object.values(data).some(Array.isArray)) return [fromColumns(data, name)];
    if (isRow(data.metrics) || isRow(data.telemetry) || clocks.some(k => Object.hasOwn(data, k)))
      return [fromRows([data], name)];
    throw Error('Choose a JSON array of rows, named columns, or a dashboard export.');
  }
  function parse(text, filename = 'table.csv') {
    const name = String(filename), type = name.toLowerCase().replace(/\.gz$/, '').split('.').pop();
    text = text.replace(/^\uFEFF/, '');
    if (!text.trim()) throw Error('Empty file.');
    if (type === 'csv' || type === 'tsv') return [delimited(text, name, type === 'csv' ? ',' : '\t')];
    if (type === 'jsonl' || type === 'ndjson') {
      if (/"type"\s*:\s*"(?:macro|text)"/.test(text)) return eventTables(Array.from(lines(text)), name);
      return [fromRows(lines(text), name)];
    }
    if (type === 'json') {
      let data;
      try { data = JSON.parse(text, exactNumber); }
      catch (e) {
        if (e instanceof RangeError) throw e;
        throw Error('Invalid JSON. Use .jsonl for one object per line.');
      }
      return jsonTables(data, name);
    }
    throw Error('Select CSV, TSV, JSON, JSONL or NDJSON, optionally gzip-compressed.');
  }
  async function read(file) {
    if (!/\.gz$/i.test(file.name)) return parse(await file.text(), file.name);
    if (typeof DecompressionStream === 'undefined') throw Error('Decompress this .gz file before opening it in this browser.');
    const stream = file.stream().pipeThrough(new DecompressionStream('gzip'));
    return parse(await new Response(stream).text(), file.name);
  }
  return {parse, read, fromRows};
})();
