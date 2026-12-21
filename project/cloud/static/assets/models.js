// Models page: Fog model registry (publish + list) and the drift monitor status.

async function refreshModels() {
  try {
    const {versions} = await api('/api/model/versions');
    $('models').innerHTML = versions.length ? `<table><tr><th>Version</th><th>File</th><th>Published</th><th>Metrics</th></tr>` +
      versions.map(v => `<tr><td><b>${esc(v.version)}</b></td><td>${esc(v.file_name)}</td><td>${when(v.created_at)}</td>
        <td class="muted">${v.metrics?.accuracy ? `acc ${fmt(v.metrics.accuracy, 3)} · F1 ${fmt(v.metrics.f1_macro, 3)}` : esc(v.metrics?.source || 'uploaded')}</td></tr>`).join('') +
      '</table>' : '<p class="muted">Registry empty.</p>';
  } catch (e) { $('models').innerHTML = `<p class="muted">Not authorized (${esc(e.message)}). <a href="/login">Log in</a> to manage models.</p>`; }
}

async function refreshDrift() {
  try {
    const d = await api('/api/drift');
    if (!d.enabled) { $('drift').innerHTML = '<p class="muted">Drift monitor disabled (no reference_stats.json).</p>'; return; }
    const flagged = d.hives.filter(h => h.flagged);
    $('drift').innerHTML =
      `<p class="muted">A hive is flagged after ${d.window} consecutive windows with a feature
       more than ${d.z_limit}&nbsp;σ from its training distribution — retrain and publish a new model.</p>` +
      (flagged.length ? `<table><tr><th>Hive</th><th>Consecutive windows</th><th>Worst feature</th><th>Worst |z|</th></tr>` +
        flagged.map(h => `<tr><td><b>${esc(h.hive_key)}</b></td><td>${h.consecutive_windows}</td><td>${esc(h.worst_feature)}</td><td>${fmt(h.worst_z, 2)}</td></tr>`).join('') + '</table>'
        : '<p class="muted">No hive flagged.</p>');
  } catch (e) { $('drift').innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
}

$('upload-model').onclick = async () => {
  const file = $('model-file').files[0];
  if (!file) { $('model-msg').textContent = 'Choose a .joblib file first.'; return; }
  const fd = new FormData(); fd.append('file', file);
  if ($('model-version').value.trim()) fd.append('version', $('model-version').value.trim());
  try {
    const r = await api('/api/model', {method: 'POST', body: fd});
    $('model-msg').textContent = `Published ${r.version} (sha ${String(r.sha256).slice(0, 12)}…). The Fog reloads it within a minute.`;
    refreshModels();
  } catch (e) { $('model-msg').textContent = e.message; }
};

initShell('/models').then(() => { refreshModels(); refreshDrift(); });
