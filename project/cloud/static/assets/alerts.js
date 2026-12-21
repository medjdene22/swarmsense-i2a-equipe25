// Alerts page: the full alert log, newest first, with a text filter.
let allAlerts = [];

function renderFiltered() {
  const q = ($('alert-filter')?.value || '').trim().toLowerCase();
  const shown = q ? allAlerts.filter(a =>
    `${a.cls} ${a.hive_key || ''} ${a.apiary || ''} ${a.message}`.toLowerCase().includes(q)) : allAlerts;
  $('alerts-note').textContent = shown.length ? `${shown.length} alert(s), newest first` : '';
  $('alerts').innerHTML = shown.length ? renderAlerts(shown) : '<li class="muted">No alert matches the filter.</li>';
}

async function refreshAlertsPage() {
  try {
    allAlerts = (await api('/api/alerts?limit=200')).alerts;
    renderFiltered();
  } catch (e) {
    $('alerts').innerHTML = `<li class="muted">${esc(e.message)}</li>`;
  }
}

$('alert-filter').oninput = renderFiltered;
initShell('/alerts').then(() => { refreshAlertsPage(); setInterval(refreshAlertsPage, 15000); });
