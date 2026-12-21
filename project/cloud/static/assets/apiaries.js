// Apiaries page: create/delete apiaries, assign hives, Telegram links.
// Writes go through the login session (or the dev API token when set).

async function refreshApiaries() {
  try {
    const {apiaries} = await api('/api/apiaries');
    const full = await Promise.all(apiaries.map(a => api('/api/apiaries/' + a.id)));
    $('apiaries').innerHTML = full.length ? full.map(a => `
      <div class="apiary" data-id="${Number(a.id)}">
        <div class="row"><b>${esc(a.name)}</b> <span class="muted">Telegram link code</span> <code>${esc(a.link_code)}</code>
          <button class="danger" data-del="${Number(a.id)}">Delete apiary</button></div>
        <ul class="hive-list">${a.hives.map(h => `<li>${esc(h.label || h.hive_key)} <span class="muted">(${esc(h.hive_key)})</span>
            <button class="ghost" data-unassign="${Number(a.id)}|${esc(h.hive_key)}">unassign</button></li>`).join('') || '<li class="muted">no hive assigned</li>'}</ul>
        <div class="row"><input type="text" placeholder="hive key, e.g. hive-001" id="add-${Number(a.id)}">
          <button data-assign="${Number(a.id)}">Assign hive</button></div>
        <div class="row" style="margin-top:6px">${a.telegram_links.map(l => `
          <span class="pill">💬 ${esc(l.username ? '@' + l.username : l.chat_id)}
            <a href="#" data-unlink="${Number(a.id)}|${Number(l.chat_id)}" title="unlink" style="color:var(--bad);text-decoration:none">✕</a></span>`).join('') || '<span class="muted">no Telegram chat linked</span>'}</div>
      </div>`).join('') : '<p class="muted">No apiary yet. Create one, then send <code>/link CODE</code> to the bot.</p>';
  } catch (e) {
    $('apiaries').innerHTML = `<p class="muted">Not authorized (${esc(e.message)}). <a href="/login">Log in</a> to manage apiaries.</p>`;
  }
}

$('create-apiary').onclick = async () => {
  try {
    const a = await api('/api/apiaries', {method: 'POST', body: JSON.stringify({name: $('new-apiary').value})});
    $('apiary-msg').textContent = `Created "${a.name}" — link code ${a.link_code}`;
    $('new-apiary').value = ''; refreshApiaries();
  } catch (e) { $('apiary-msg').textContent = e.message; }
};

$('apiaries').onclick = async ev => {
  const b = ev.target; try {
    if (b.dataset.assign) {
      await api(`/api/apiaries/${b.dataset.assign}/hives`, {method: 'POST',
        body: JSON.stringify({hive_key: $('add-' + b.dataset.assign).value.trim()})});
    } else if (b.dataset.unassign) {
      const [id, key] = b.dataset.unassign.split('|');
      await api(`/api/apiaries/${id}/hives/${encodeURIComponent(key)}`, {method: 'DELETE'});
    } else if (b.dataset.unlink) {
      const [id, chat] = b.dataset.unlink.split('|');
      await api(`/api/apiaries/${id}/telegram/unlink`, {method: 'POST', body: JSON.stringify({chat_id: Number(chat)})});
    } else if (b.dataset.del) {
      if (confirm('Delete this apiary? Its hives stay registered.')) await api(`/api/apiaries/${b.dataset.del}`, {method: 'DELETE'});
    } else return;
    ev.preventDefault(); refreshApiaries();
  } catch (e) { $('apiary-msg').textContent = e.message; }
};

initShell('/apiaries').then(refreshApiaries);
