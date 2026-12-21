// Login page: username/password -> session cookie (see routes_auth.py).
$('login-form').onsubmit = async ev => {
  ev.preventDefault();
  const username = $('username').value.trim(), password = $('password').value;
  const msg = $('login-msg');
  if (!username || !password) {
    msg.textContent = 'Enter the username and password.';
    msg.className = 'msg error';
    return;
  }
  try {
    await api('/api/auth/login', {method: 'POST',
      body: JSON.stringify({username, password})});
    location.href = '/';
  } catch (e) {
    msg.textContent = e.message;
    msg.className = 'msg error';
  }
};

// When the server has no login configured (open dev mode), say so up front.
api('/api/auth/me').then(me => {
  if (!me.auth_enabled) $('login-note').textContent =
    'This server has no login configured (open dev mode) — you can go straight to the dashboard.';
}).catch(() => {});
