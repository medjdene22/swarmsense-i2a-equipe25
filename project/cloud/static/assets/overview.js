// Overview page: KPIs, status pills, hive picker + charts, latest alerts.
let lastUpdate = null, threshold = null;      // Fog alert threshold, from the Fog heartbeat
let currentHive = null;
const hiddenSeries = {};                      // chart title -> Set of hidden series indexes
let chartState = [];                          // geometry+data of the charts on screen (for hover)

async function refreshOverview() {
  const o = await api('/api/overview');
  lastUpdate = Date.now();
  threshold = o.fog_rule?.threshold ?? o.fog_rule?.threshold_bundled ?? null;
  if ($('kpis')) $('kpis').innerHTML = [
    ['Hives', o.hives], ['Apiaries', o.apiaries],
    ['Measurements (24 h)', o.measurements_24h], ['Alerts (24 h)', o.alerts_24h],
    ['Model', o.model ? esc(o.model.version) : 'none'],
  ].map(([l, v]) => `<div class="kpi"><div class="v">${v}</div><div class="l">${l}</div></div>`).join('');

  const fog = o.fog || {};
  const pill = (cls, text) => `<span class="pill ${cls}">${text}</span>`;
  const pills = $('pills');
  if (pills) pills.innerHTML =
    (fog.online ? pill('ok', `Fog online · spool ${Number(fog.status?.spool_pending) || 0} · model ${esc(fog.status?.model_sha ?? '?')}${fog.status?.model_version ? ' (' + esc(fog.status.model_version) + ')' : ''}`)
                : pill('bad', 'Fog offline')) +
    pill(o.bot.configured ? 'ok' : 'warn', o.bot.configured ? 'Telegram @' + esc(o.bot.bot_username || '?') : 'Telegram off') +
    (o.drift.flagged.length ? pill('warn', `Drift: ${o.drift.flagged.map(esc).join(', ')}`) : pill('', o.drift.enabled ? 'No drift' : 'Drift monitor off')) +
    pill('', `updated <span id="upd"></span>`);

  // hive picker: keep the selection, default to hive-001 when present
  const sel = $('hive'), current = sel.value;
  const hives = (await api('/api/hives')).hives;
  sel.innerHTML = hives.length
    ? hives.map(h => `<option value="${esc(h.hive_key)}">${esc(h.label || h.hive_key)}${h.label ? ' (' + esc(h.hive_key) + ')' : ''}</option>`).join('')
    : '<option value="">no hive yet</option>';
  if (hives.some(h => h.hive_key === current)) sel.value = current;
  if (!sel.value && hives.some(h => h.hive_key === 'hive-001')) sel.value = 'hive-001';
  if (!sel.value && hives.length) sel.value = hives[0].hive_key;
  const h = hives.find(x => x.hive_key === sel.value);
  if (h) showVerdict(h.last_verdict);
  if (sel.value) { currentHive = sel.value; refreshSeries(sel.value); }
}

function showVerdict(v) {
  if (!v) { $('verdict').innerHTML = '<span class="muted">no Edge window yet</span>'; return; }
  $('verdict').innerHTML =
    `Edge: <b>${Number(v.abnormal) || 0}/${Number(v.n_trees) || 8} trees abnormal</b>${v.escalate ? ' → handed to the Fog' : ''} · ` +
    `Fog: P(swarm) <b class="${v.fog_alert ? 'alert' : ''}">${fmt(v.fog_score, 3)}</b>` +
    (threshold != null ? ` <span class="muted">alert at ≥ ${Number(threshold).toFixed(3)}</span>` : '') +
    (v.fog_alert ? ' <b class="alert">ALERT ' + esc(v.fog_class || '') + '</b>' : ` (${esc(v.fog_class || 'no alert')})`) +
    ` <span class="muted">${ago(v.observed_at)}</span>`;
}

// ---------------------------------------------------------------- charts
const fmtTickTime = (t, spanMs) => {
  const d = new Date(t);
  return spanMs > 48 * 3600e3
    ? d.toLocaleDateString(undefined, {day: 'numeric', month: 'short'}) + ' ' + d.toLocaleTimeString(undefined, {hour: '2-digit', minute: '2-digit'})
    : d.toLocaleTimeString(undefined, {hour: '2-digit', minute: '2-digit'});
};

function chart(title, unit, series, opts = {}) {
  const W = 620, Hh = 170, P = {l: 46, r: 14, t: 14, b: 22};
  const hidden = hiddenSeries[title] || new Set();
  const visible = series.map((s, i) => ({...s, i})).filter(s => !hidden.has(s.i));
  const vals = visible.flatMap(s => s.points.filter(p => p.v != null).map(p => p.v));
  const times = visible.flatMap(s => s.points.map(p => p.t)).filter(Number.isFinite);
  let [min, max] = opts.range || (vals.length ? [Math.min(...vals), Math.max(...vals)] : [0, 1]);
  if (max - min < 1e-9) { min -= 1; max += 1; }
  const pad = (max - min) * 0.08; min -= pad; max += pad;
  const t0 = times.length ? Math.min(...times) : 0, t1 = Math.max(times.length ? Math.max(...times) : 1, t0 + 1);
  const X = t => P.l + (t - t0) / (t1 - t0) * (W - P.l - P.r);
  const Y = v => Hh - P.b - (v - min) / (max - min) * (Hh - P.t - P.b);
  const dec = opts.dec ?? (max - min >= 10 ? 0 : max - min >= 1 ? 1 : 2);
  let svg = '';
  for (let i = 0; i <= 3; i++) {
    const v = min + (max - min) * i / 3, y = Y(v);
    svg += `<line x1="${P.l}" x2="${W - P.r}" y1="${y}" y2="${y}" stroke="var(--line)"/>
            <text x="${P.l - 6}" y="${y + 4}" text-anchor="end" font-size="11" fill="var(--muted)">${v.toFixed(dec)}</text>`;
  }
  if (times.length) for (let i = 0; i <= 4; i++) {
    const t = t0 + (t1 - t0) * i / 4, x = X(t);
    svg += `<line x1="${x}" x2="${x}" y1="${P.t}" y2="${Hh - P.b}" stroke="var(--line)" stroke-width="0.5"/>
            <text x="${x}" y="${Hh - 6}" text-anchor="middle" font-size="11" fill="var(--muted)">${fmtTickTime(t, t1 - t0)}</text>`;
  }
  (opts.markers || []).forEach(t => {
    svg += `<line x1="${X(t)}" x2="${X(t)}" y1="${P.t}" y2="${Hh - P.b}" stroke="var(--bad)" stroke-dasharray="3 3"/>`;
  });
  if (opts.threshold != null)
    svg += `<line x1="${P.l}" x2="${W - P.r}" y1="${Y(opts.threshold)}" y2="${Y(opts.threshold)}" stroke="var(--bad)" stroke-dasharray="5 4"/>
            <text x="${W - P.r}" y="${Y(opts.threshold) - 4}" text-anchor="end" font-size="11" fill="var(--bad)">alert at ${opts.threshold.toFixed(3)}</text>`;
  const sparse = visible.reduce((n, s) => n + s.points.filter(p => p.v != null).length, 0) <= 120;
  visible.forEach(s => {
    let d = '', pen = false, last = null;
    s.points.forEach(p => {
      if (p.v == null || !Number.isFinite(p.t)) { pen = false; return; }
      d += `${pen ? 'L' : 'M'}${X(p.t).toFixed(1)},${Y(p.v).toFixed(1)} `;
      pen = true; last = p;
      if (sparse) d += '', svg += `<circle cx="${X(p.t)}" cy="${Y(p.v)}" r="2" fill="${s.color}"/>`;
    });
    svg += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2"/>`;
    if (last) svg += `<circle cx="${X(last.t)}" cy="${Y(last.v)}" r="3" fill="${s.color}"/>`;
    svg += `<circle class="hover-dot" data-s="${s.i}" r="4" fill="${s.color}" stroke="var(--card)" stroke-width="1.5" style="display:none"/>`;
  });
  svg += `<line class="cross" y1="${P.t}" y2="${Hh - P.b}" stroke="var(--muted)" stroke-dasharray="3 3" style="display:none"/>`;
  const legend = series.map((s, i) =>
    `<button type="button" class="legend-btn ${hidden.has(i) ? 'off' : ''}" data-chart="${esc(title)}" data-series="${i}" title="Toggle series"><span style="color:${s.color}">●</span> ${esc(s.name)}</button>`).join(' ');
  const idx = chartState.length;
  chartState.push({title, unit, series, visible, hidden, X, Y, t0, t1, W, Hh, P});
  return `<div class="chart"><div class="t">${title} (${unit}) · ${legend}</div>
          <div class="chart-wrap" data-chart-idx="${idx}">
            <svg viewBox="0 0 ${W} ${Hh}" preserveAspectRatio="none">${svg}</svg>
            <div class="chart-tip"></div>
          </div></div>`;
}

// Hover crosshair + tooltip for one rendered chart (wired after innerHTML).
function wireChartHover(wrap) {
  const st = chartState[Number(wrap.dataset.chartIdx)];
  if (!st) return;
  const svg = wrap.querySelector('svg'), tip = wrap.querySelector('.chart-tip');
  const cross = svg.querySelector('.cross');
  const dots = svg.querySelectorAll('.hover-dot');
  svg.addEventListener('mousemove', ev => {
    const rect = svg.getBoundingClientRect();
    const mx = (ev.clientX - rect.left) / rect.width * st.W;              // viewBox coords
    const tHover = st.t0 + (mx - st.P.l) / (st.W - st.P.l - st.P.r) * (st.t1 - st.t0);
    let bestT = null, rows = [];
    st.visible.forEach(s => {
      let best = null;
      s.points.forEach(p => { if (p.v != null && Number.isFinite(p.t) && (!best || Math.abs(p.t - tHover) < Math.abs(best.t - tHover))) best = p; });
      if (best) {
        if (bestT === null) bestT = best.t;
        rows.push({s, p: best});
      }
    });
    if (!rows.length) return;
    cross.style.display = ''; cross.setAttribute('x1', st.X(bestT)); cross.setAttribute('x2', st.X(bestT));
    dots.forEach(d => d.style.display = 'none');
    rows.forEach(({s, p}) => {
      const dot = svg.querySelector(`.hover-dot[data-s="${s.i}"]`);
      if (dot) { dot.style.display = ''; dot.setAttribute('cx', st.X(p.t)); dot.setAttribute('cy', st.Y(p.v)); }
    });
    tip.innerHTML = `<b>${when(bestT)}</b><br>` + rows.map(({s, p}) =>
      `<span style="color:${s.color}">●</span> ${esc(s.name)}: <b>${fmt(p.v, 3)}</b> ${st.unit}`).join('<br>');
    tip.style.display = 'block';
    const tx = st.X(bestT) / st.W * rect.width;
    tip.style.left = Math.min(Math.max(tx + 10, 0), rect.width - 170) + 'px';
    tip.style.top = '8px';
  });
  svg.addEventListener('mouseleave', () => {
    cross.style.display = 'none';
    dots.forEach(d => d.style.display = 'none');
    tip.style.display = 'none';
  });
}

async function refreshSeries(key) {
  const s = await api(`/api/hives/${encodeURIComponent(key)}/series?limit=400`);
  const T = x => new Date(x.t).getTime();
  const sensors = s.sensors.map(x => ({t: T(x), v: x.w}));
  const alerts = s.verdicts.filter(v => v.fog_alert).map(v => T(v));
  chartState = [];
  $('charts').innerHTML =
    chart('Weight', 'kg', [{name: 'weight', color: 'var(--w)', points: sensors}], {markers: alerts}) +
    chart('Brood-nest temperature', '°C', [
      {name: 'centre', color: 'var(--t)', points: s.sensors.map(x => ({t: T(x), v: x.t_center}))},
      {name: 'outside', color: 'var(--to)', points: s.sensors.map(x => ({t: T(x), v: x.t_o}))}],
      {markers: alerts}) +
    chart('Humidity', '%', [{name: 'humidity', color: 'var(--h)', points: s.sensors.map(x => ({t: T(x), v: x.h}))}], {markers: alerts}) +
    chart('Fog score', 'P(swarm window)', [{name: 'score', color: 'var(--s)', points: s.verdicts.map(v => ({t: T(v), v: v.fog_score}))}],
      {range: [0, 1], dec: 2, markers: alerts, threshold});
  document.querySelectorAll('.chart-wrap').forEach(wireChartHover);
  document.querySelectorAll('.legend-btn').forEach(btn => {
    btn.onclick = () => {
      const title = btn.dataset.chart, i = Number(btn.dataset.series);
      hiddenSeries[title] = hiddenSeries[title] || new Set();
      hiddenSeries[title].has(i) ? hiddenSeries[title].delete(i) : hiddenSeries[title].add(i);
      if (currentHive) refreshSeries(currentHive);
    };
  });
}

async function refreshAlertsPreview() {
  const a = await api('/api/alerts?limit=10');
  $('alerts-note').textContent = a.alerts.length ? 'newest first' : '';
  $('alerts').innerHTML = renderAlerts(a.alerts);
}

// ---------------------------------------------------------------- loop
$('hive').onchange = () => { currentHive = $('hive').value; refreshSeries(currentHive); };
async function tick() {
  try {
    await refreshOverview(); await refreshAlertsPreview();
    setBanner(null);
  } catch (e) {
    console.error(e);
    setBanner(`Could not refresh data (${e.message}) — retrying every 5 s.`);
  }
}
initShell('/').then(() => { tick(); setInterval(tick, 5000); });
setInterval(() => { if (lastUpdate) $('upd') && ($('upd').textContent = Math.round((Date.now() - lastUpdate) / 1000) + ' s ago'); }, 1000);
