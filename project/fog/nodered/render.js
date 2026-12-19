// SwarmSense Node-RED startup: render flows and settings from the environment
// (config-as-code: the broker password never lives in the repository).
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const mqttPw = process.env.NODERED_MQTT_PASSWORD || '';
for (const [src, dst] of [['/opt/swarmsense_flow.json', '/data/flows.json'],
                          ['/opt/flows_cred_template.json', '/data/flows_cred.json']]) {
  fs.writeFileSync(dst, fs.readFileSync(src, 'utf8').split('__NODERED_MQTT_PASSWORD__').join(mqttPw));
}

function hashPassword(pw) {
  const locations = ['/usr/local/lib/node_modules/node-red/node_modules/bcrypt', 'bcrypt', 'bcryptjs'];
  for (const name of locations) {
    try { return require(name).hashSync(pw, 10); } catch (_) { /* try the next location */ }
  }
  try {   // last resort: the CLI that ships with Node-RED
    return execFileSync('/usr/local/lib/node_modules/node-red/node_modules/.bin/node-red-admin',
                        ['hash-pw'], { input: pw + '\n' }).toString().trim();
  } catch (_) {
    return null;
  }
}

const settings = {
  credentialSecret: false,          // credentials are rendered from the env at each start
  flowFile: 'flows.json',
  ui: { path: 'ui' },
  editorTheme: { projects: { enabled: false } },
};
const hash = hashPassword(process.env.NODERED_ADMIN_PASSWORD || '');
if (hash) {
  settings.adminAuth = {
    type: 'credentials',
    users: [{ username: process.env.NODERED_ADMIN_USER || 'admin', password: hash }],
    default: { permissions: '*' },
  };
} else {
  settings.disableAdmin = true;     // no admin password -> no editor, dashboard only
}
fs.writeFileSync('/data/settings.js', 'module.exports = ' + JSON.stringify(settings, null, 2) + ';\n');

// the sqlite node does not create its table; do it here (idempotent)
try {
  const sqlite3 = require('/data/node_modules/sqlite3').verbose();
  const db = new sqlite3.Database('/data/fog.db');
  db.serialize(() => db.run(
    'CREATE TABLE IF NOT EXISTS measurements(ts INTEGER, hive TEXT, payload TEXT)',
    (e) => { if (e) console.warn('[nodered] sqlite table:', e.message); db.close(); }));
} catch (e) {
  console.warn('[nodered] sqlite store unavailable:', e.message);
}
console.log('[nodered] flows + settings rendered (broker user nodered25, editor ' +
            (hash ? 'password-protected' : 'disabled') + ')');
