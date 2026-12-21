// SwarmSense Cloud UI — shared helpers + shell (header/nav/auth guard).
// Every page includes this first, then its own page script.
const $ = id => document.getElementById(id);
const token = () => localStorage.getItem('swarm_token') || '';   // dev-mode API token (optional)
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;',
                                                               '"': '&quot;', "'": '&#39;'}[c]));
const fmt = (v, d = 2) => v == null ? '–' : Number(v).toFixed(d);
const ago = t => { const s = (Date.now() - new Date(t).getTime()) / 1000;
                   return s < 60 ? Math.floor(s) + ' s ago' : s < 3600 ? Math.floor(s / 60) + ' min ago'
                       : Math.floor(s / 3600) + ' h ago'; };
const when = t => new Date(t).toLocaleString();

async function api(path, opts = {}) {
  const headers = {...(opts.headers || {})};
  if (token()) headers['X-API-Key'] = token();       // session cookie goes along automatically
  if (opts.body && !(opts.body instanceof FormData) && !headers['Content-Type'])
    headers['Content-Type'] = 'application/json';   // fetch defaults string bodies to text/plain
  const r = await fetch(path, {...opts, headers, credentials: 'same-origin'});
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail ? JSON.stringify(data.detail) : 'HTTP ' + r.status);
  return data;
}

const NAV = [['/', 'Overview'], ['/alerts', 'Alerts'], ['/apiaries', 'Apiaries'], ['/models', 'Models']];

// Fill the page header (brand, nav, status pills placeholder, user/logout) and
// enforce login: when the server requires it and there is no session, go to
// /login. Returns the /api/auth/me payload (auth_enabled false = open dev mode).
async function initShell(activePath) {
  let me = {auth_enabled: false, user: null};
  try { me = await api('/api/auth/me'); } catch (e) { /* server unreachable: render shell anyway */ }
  if (me.auth_enabled && !me.user && location.pathname !== '/login') {
    location.href = '/login';
    return me;
  }
  const links = NAV.map(([href, label]) =>
    `<a href="${href}" class="${href === activePath ? 'active' : ''}">${label}</a>`).join('');
  const userbox = me.user
    ? `<span class="muted">${esc(me.user)}</span><button class="ghost" id="logout">Log out</button>`
    : me.auth_enabled ? `<a href="/login">Log in</a>` : `<span class="muted">open dev mode</span>`;
  const header = $('app-header');
  if (header) header.innerHTML =
    `<a class="brand" href="/">🐝 SwarmSense <small>swarm-warning dashboard</small></a>
     <nav class="nav">${links}</nav>
     <div class="pills" id="pills"></div>
     <div class="userbox" id="userbox">${userbox}</div>`;
  const btn = $('logout');
  if (btn) btn.onclick = async () => {
    await api('/api/auth/logout', {method: 'POST'}).catch(() => {});
    location.href = '/login';
  };
  return me;
}

// Inline error banner (overview refresh failures etc.): inserted at the top
// of <main> on first use; setBanner(null) hides it again.
function setBanner(text) {
  let el = $('error-banner');
  if (!el) {
    const main = document.querySelector('main');
    if (!main) return;
    el = document.createElement('div');
    el.id = 'error-banner';
    main.prepend(el);
  }
  el.textContent = text || '';
  el.className = text ? 'show' : '';
}

// Alert list markup, shared by the overview preview and the Alerts page.
function renderAlerts(alerts) {
  return alerts.length ? alerts.map(x => `
    <li><span class="tag ${esc(x.cls)}">${esc(x.cls)}</span> <b>${esc(x.hive_key || '?')}</b>${x.apiary ? ' <span class="muted">· ' + esc(x.apiary) + '</span>' : ''}
        <div>${esc(x.message).replace(/\n/g, ' · ')}</div>
        <div class="when">${when(x.created_at)} · sent to ${Number(x.recipients) || 0} chat${x.recipients == 1 ? '' : 's'}</div></li>`).join('')
    : '<li class="muted">No alert so far.</li>';
}
