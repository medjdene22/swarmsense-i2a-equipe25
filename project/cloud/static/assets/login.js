// Login page: username/password session (the normal path), or the dev API
// token when the server runs without a configured admin password.
$('login-form').onsubmit = async ev => {
  ev.preventDefault();
  const username = $('username').value.trim(), password = $('password').value;
  const apiToken = $('api-token').value.trim();
  const msg = $('login-msg');
  try {
    if (username && password) {
      await api('/api/auth/login', {method: 'POST',
        body: JSON.stringify({username, password})});
    } else if (apiToken) {
      localStorage.setItem('swarm_token', apiToken);
    } else {
      msg.textContent = 'Enter the username and password, or an API token.';
      msg.className = 'msg error';
      return;
    }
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
