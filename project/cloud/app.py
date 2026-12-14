#!/usr/bin/env python3
"""
SwarmSense cloud platform (FastAPI) – spec 4.1 Cloud layer.

Core API (E5/E6):
  POST /api/measurements   – ingest from the Fog (REST, optional X-API-Key)
  GET  /api/model/latest   – model delivery to the Fog (pull, §4.3)
  GET  /api/stats          – global counts
  POST /api/drift          – register a newly trained model version (§4.3)

Per-apiary user interface + Telegram alerts (WP4 extension, 2026-12-14):
  GET  /ui                       – single-page UI (create apiary, manage hives)
  POST /api/apiaries             – create apiary -> {id, name, link_code}
  GET  /api/apiaries[/{id}]      – list/detail (hives, telegram links, stats)
  POST /api/apiaries/{id}/hives  – assign a hive_id (e.g. "hive-001") to apiary
  GET  /api/apiaries/{id}/telegram – linked Telegram chats for this apiary
  POST /api/apiaries/{id}/telegram/unlink {chat_id}
  GET  /api/telegram/status      – {configured, bot_username}

Telegram linking: the beekeeper messages the bot `/link <CODE>` (code shown in
the UI after creating an apiary). A background poller (getUpdates) binds the
chat to that apiary. Explicit alert measurements (class != normal, or an
edge/alerts payload) for a hive belonging to an apiary are then pushed to all
its linked chats. Bot token comes from TELEGRAM_BOT_TOKEN env, or from a
git-ignored telegram.env next to this file (local demo only).

Run:  uvicorn app:app --host 0.0.0.0 --port 8000
Security: set CLOUD_API_TOKEN to require the X-API-Key header on write (and
apiary) endpoints. TLS is terminated in front of uvicorn in a real deployment;
never expose plain HTTP with a token on an untrusted network.
"""
import json
import os
import secrets
import sqlite3
import threading
import time
import urllib.request
import urllib.error

from fastapi import FastAPI, Header
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

DB_PATH = os.environ.get("CLOUD_DB", "cloud.db")
MODEL_DIR = os.environ.get("MODEL_DIR", "models")
API_TOKEN = os.environ.get("CLOUD_API_TOKEN", "")
MAX_PAYLOAD_BYTES = 64 * 1024
ALERT_DEDUPE_S = float(os.environ.get("ALERT_DEDUPE_S", "120"))


def _load_bot_token() -> str:
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if tok:
        return tok
    env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram.env")
    try:
        for line in open(env_file):
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


BOT_TOKEN = _load_bot_token()
BOT_API_BASE = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
BOT_POLL_INTERVAL_S = float(os.environ.get("TELEGRAM_POLL_INTERVAL_S", "2"))
_bot_username = None
_last_alert_sent = {}  # (hive, cls) -> epoch s, in-memory dedupe


def _auth_ok(x_api_key: str | None) -> bool:
    return not API_TOKEN or x_api_key == API_TOKEN


def _unauthorized():
    return JSONResponse({"error": "unauthorized"}, status_code=401)


app = FastAPI(title="SwarmSense Cloud", version="0.2")
db = sqlite3.connect(DB_PATH, check_same_thread=False)
_db_lock = threading.Lock()
db.execute("""CREATE TABLE IF NOT EXISTS measurements(
    ts INTEGER, hive TEXT, payload TEXT)""")
db.execute("""CREATE TABLE IF NOT EXISTS model_versions(
    version TEXT, created INTEGER, path TEXT, metrics TEXT)""")
db.execute("""CREATE TABLE IF NOT EXISTS apiaries(
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, link_code TEXT UNIQUE,
    created INTEGER)""")
db.execute("""CREATE TABLE IF NOT EXISTS hives(
    hive_id TEXT PRIMARY KEY, apiary_id INTEGER)""")
db.execute("""CREATE TABLE IF NOT EXISTS telegram_links(
    apiary_id INTEGER, chat_id TEXT, username TEXT, created INTEGER,
    PRIMARY KEY(apiary_id, chat_id))""")
db.execute("""CREATE TABLE IF NOT EXISTS alert_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, apiary_id INTEGER,
    hive TEXT, cls TEXT, message TEXT, recipients INTEGER)""")
db.commit()
os.makedirs(MODEL_DIR, exist_ok=True)


# ------------------------------------------------------------- Telegram bot
def tg_api(method: str, payload: dict | None = None, timeout: float = 15):
    """Call the Telegram Bot API with stdlib urllib. Returns parsed result or None."""
    if not BOT_TOKEN:
        return None
    data = json.dumps(payload or {}).encode()
    req = urllib.request.Request(f"{BOT_API_BASE}/bot{BOT_TOKEN}/{method}", data=data,
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()).get("result")
    except Exception as e:
        print(f"[cloud/telegram] {method} failed: {e}", flush=True)
        return None


def bot_username():
    global _bot_username
    if _bot_username is None and BOT_TOKEN:
        me = tg_api("getMe", timeout=10) or {}
        _bot_username = me.get("username")
    return _bot_username


def _tg_handle_message(chat_id: str, username: str, text: str) -> str:
    parts = text.strip().split()
    if not parts:
        return "Send /help to see commands."
    cmd = parts[0].split("@")[0].lower()
    if cmd == "/link" and len(parts) >= 2:
        code = parts[1].upper()
        with _db_lock:
            row = db.execute("SELECT id, name FROM apiaries WHERE link_code=?", (code,)).fetchone()
            if not row:
                return f"No apiary with code {code}. Create one in the Cloud UI first."
            db.execute("INSERT OR IGNORE INTO telegram_links VALUES (?, ?, ?, ?)",
                       (row[0], chat_id, username, int(time.time() * 1000)))
            db.commit()
        return f"Linked to apiary '{row[1]}'. SwarmSense alerts for its hives will arrive here."
    if cmd == "/unlink":
        with _db_lock:
            db.execute("DELETE FROM telegram_links WHERE chat_id=?", (chat_id,))
            db.commit()
        return "Unlinked from all apiaries. Send /link <CODE> to link again."
    if cmd == "/status":
        with _db_lock:
            rows = db.execute("""SELECT a.name FROM telegram_links t JOIN apiaries a
                                 ON a.id=t.apiary_id WHERE t.chat_id=?""", (chat_id,)).fetchall()
        if rows:
            return "Linked apiaries: " + ", ".join(r[0] for r in rows)
        return "Not linked to any apiary. Send /link <CODE> (code from the Cloud UI)."
    if cmd in ("/start", "/help"):
        return ("SwarmSense alerts bot. Commands:\n"
                "/link <CODE> - link this chat to an apiary (code from Cloud UI)\n"
                "/status - show linked apiaries\n/unlink - unlink this chat")
    return "Unknown command. Send /help."


def _telegram_poller():
    offset = None
    print("[cloud/telegram] poller started", flush=True)
    while True:
        payload = {"timeout": 5, "allowed_updates": ["message"]}
        if offset is not None:
            payload["offset"] = offset
        updates = tg_api("getUpdates", payload, timeout=15)
        if not updates:
            time.sleep(BOT_POLL_INTERVAL_S)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            text = msg.get("text") or ""
            chat = msg.get("chat") or {}
            if not text or "id" not in chat:
                continue
            reply = _tg_handle_message(str(chat["id"]), (msg.get("from") or {}).get("username", ""), text)
            tg_api("sendMessage", {"chat_id": chat["id"], "text": reply})


if BOT_TOKEN:
    threading.Thread(target=_telegram_poller, daemon=True, name="telegram-poller").start()


def _alert_text(m: dict, hive: str, cls: str) -> str | None:
    """Return an alert message if this measurement is an explicit alert, else None."""
    verdict = m.get("fog_verdict") or {}
    is_alert_topic = str(verdict.get("topic", "")).endswith("/alerts")
    if cls in ("", "0", "normal") and not is_alert_topic:
        return None
    explain = str(m.get("explain", "")).strip()
    lines = ["SwarmSense ALERT", f"Hive: {hive}", f"Class: {cls or 'alert'}"]
    if explain:
        lines.append(explain)
    if verdict.get("anomaly_score") is not None:
        lines.append(f"Fog anomaly score: {verdict['anomaly_score']}")
    return "\n".join(lines)


def _dispatch_alert(m: dict, hive: str, cls: str):
    text = _alert_text(m, hive, cls)
    if not text:
        return
    key = (hive, cls)
    now = time.time()
    if now - _last_alert_sent.get(key, 0) < ALERT_DEDUPE_S:
        return
    with _db_lock:
        row = db.execute("SELECT apiary_id FROM hives WHERE hive_id=?", (hive,)).fetchone()
        if not row:
            return
        apiary_id = row[0]
        name = db.execute("SELECT name FROM apiaries WHERE id=?", (apiary_id,)).fetchone()
        chats = [r[0] for r in db.execute(
            "SELECT chat_id FROM telegram_links WHERE apiary_id=?", (apiary_id,)).fetchall()]
    if not chats:
        return
    full = f"{text}\nApiary: {name[0] if name else apiary_id}"
    sent = 0
    for chat_id in chats:
        cid = int(chat_id) if str(chat_id).lstrip("-").isdigit() else chat_id
        if tg_api("sendMessage", {"chat_id": cid, "text": full}) is not None:
            sent += 1
    _last_alert_sent[key] = now
    with _db_lock:
        db.execute("INSERT INTO alert_log(ts, apiary_id, hive, cls, message, recipients) VALUES (?,?,?,?,?,?)",
                   (int(now * 1000), apiary_id, hive, cls, full, sent))
        db.commit()
    print(f"[cloud/telegram] alert hive={hive} cls={cls} -> {sent}/{len(chats)} chats", flush=True)


# ------------------------------------------------------------------- core API
@app.post("/api/measurements")
def receive(m: dict, x_api_key: str | None = Header(default=None)):
    if not _auth_ok(x_api_key):
        return _unauthorized()
    raw = json.dumps(m)
    if len(raw) > MAX_PAYLOAD_BYTES:
        return JSONResponse({"error": "payload too large"}, status_code=413)
    try:
        ts = int(m.get("ts", time.time() * 1000))
    except (TypeError, ValueError):
        ts = int(time.time() * 1000)
    hive = str(m.get("key") or m.get("hive") or m.get("team") or "?")
    with _db_lock:
        db.execute("INSERT INTO measurements VALUES (?, ?, ?)", (ts, hive, raw))
        db.commit()
    if BOT_TOKEN:
        _dispatch_alert(m, hive, str(m.get("class") or m.get("cls") or ""))
    return {"ok": True}


@app.get("/api/model/latest")
def latest_model():
    row = db.execute("SELECT path FROM model_versions ORDER BY created DESC LIMIT 1").fetchone()
    if not row:
        return JSONResponse({"error": "no model published yet"}, status_code=404)
    base, path = os.path.abspath(MODEL_DIR), os.path.abspath(row[0])
    if os.path.commonpath([base, path]) != base or not os.path.exists(path):
        return JSONResponse({"error": "no model published yet"}, status_code=404)
    return FileResponse(path, filename=os.path.basename(path))


@app.get("/api/stats")
def stats():
    n = db.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
    hives = [r[0] for r in db.execute("SELECT DISTINCT hive FROM measurements")]
    return {"measurements": n, "hives": hives}


@app.post("/api/drift")
def drift(report: dict, x_api_key: str | None = Header(default=None)):
    """Register a newly trained model artifact (training itself is ia/)."""
    if not _auth_ok(x_api_key):
        return _unauthorized()
    fname = os.path.basename(str(report.get("file", "model_fog_latest.joblib")))
    path = os.path.join(MODEL_DIR, fname)
    if not os.path.exists(path):
        return JSONResponse({"error": f"model file not found: {fname}"}, status_code=400)
    db.execute("INSERT INTO model_versions VALUES (?, ?, ?, ?)",
               (str(report.get("version", f"v{int(time.time())}")), int(time.time() * 1000),
                path, json.dumps(report.get("metrics", {}))))
    db.commit()
    return {"ok": True, "registered": fname}


# ------------------------------------------------------------- apiary API + UI
@app.get("/api/telegram/status")
def telegram_status():
    return {"configured": bool(BOT_TOKEN), "bot_username": bot_username()}


@app.post("/api/apiaries")
def create_apiary(body: dict, x_api_key: str | None = Header(default=None)):
    if not _auth_ok(x_api_key):
        return _unauthorized()
    name = str(body.get("name", "")).strip()
    if not name:
        return JSONResponse({"error": "name required"}, status_code=400)
    code = secrets.token_hex(4).upper()
    with _db_lock:
        cur = db.execute("INSERT INTO apiaries(name, link_code, created) VALUES (?, ?, ?)",
                         (name, code, int(time.time() * 1000)))
        db.commit()
    return {"id": cur.lastrowid, "name": name, "link_code": code}


def _apiary_row(apiary_id: int):
    return db.execute(
        """SELECT a.id, a.name, a.link_code,
                  (SELECT COUNT(*) FROM hives h WHERE h.apiary_id=a.id),
                  (SELECT COUNT(*) FROM telegram_links t WHERE t.apiary_id=a.id)
           FROM apiaries a WHERE a.id=?""", (apiary_id,)).fetchone()


@app.get("/api/apiaries")
def list_apiaries(x_api_key: str | None = Header(default=None)):
    if not _auth_ok(x_api_key):
        return _unauthorized()
    rows = db.execute(
        """SELECT a.id, a.name, a.link_code,
                  (SELECT COUNT(*) FROM hives h WHERE h.apiary_id=a.id),
                  (SELECT COUNT(*) FROM telegram_links t WHERE t.apiary_id=a.id)
           FROM apiaries a ORDER BY a.id""").fetchall()
    return {"apiaries": [{"id": r[0], "name": r[1], "link_code": r[2],
                          "hives": r[3], "telegram_links": r[4]} for r in rows]}


@app.get("/api/apiaries/{apiary_id}")
def get_apiary(apiary_id: int, x_api_key: str | None = Header(default=None)):
    if not _auth_ok(x_api_key):
        return _unauthorized()
    row = _apiary_row(apiary_id)
    if not row:
        return JSONResponse({"error": "apiary not found"}, status_code=404)
    with _db_lock:
        hives = [r[0] for r in db.execute(
            "SELECT hive_id FROM hives WHERE apiary_id=? ORDER BY hive_id", (apiary_id,)).fetchall()]
        links = db.execute(
            "SELECT chat_id, username, created FROM telegram_links WHERE apiary_id=?", (apiary_id,)).fetchall()
        recent = db.execute(
            """SELECT ts, hive, payload FROM measurements
               WHERE hive IN (SELECT hive_id FROM hives WHERE apiary_id=?)
               ORDER BY ts DESC LIMIT 10""", (apiary_id,)).fetchall()
    return {"id": row[0], "name": row[1], "link_code": row[2], "hives": hives,
            "telegram_links": [{"chat_id": c, "username": u, "created": t} for c, u, t in links],
            "recent_measurements": [{"ts": t, "hive": h, "payload": json.loads(p)} for t, h, p in recent]}


@app.post("/api/apiaries/{apiary_id}/hives")
def add_hive(apiary_id: int, body: dict, x_api_key: str | None = Header(default=None)):
    if not _auth_ok(x_api_key):
        return _unauthorized()
    hive_id = str(body.get("hive_id", "")).strip()
    if not hive_id:
        return JSONResponse({"error": "hive_id required"}, status_code=400)
    with _db_lock:
        if not _apiary_row(apiary_id):
            return JSONResponse({"error": "apiary not found"}, status_code=404)
        db.execute("INSERT OR REPLACE INTO hives VALUES (?, ?)", (hive_id, apiary_id))
        db.commit()
    return {"ok": True, "hive_id": hive_id, "apiary_id": apiary_id}


@app.get("/api/apiaries/{apiary_id}/telegram")
def apiary_telegram(apiary_id: int, x_api_key: str | None = Header(default=None)):
    if not _auth_ok(x_api_key):
        return _unauthorized()
    if not _apiary_row(apiary_id):
        return JSONResponse({"error": "apiary not found"}, status_code=404)
    rows = db.execute("SELECT chat_id, username, created FROM telegram_links WHERE apiary_id=?",
                      (apiary_id,)).fetchall()
    return {"links": [{"chat_id": c, "username": u, "created": t} for c, u, t in rows]}


@app.post("/api/apiaries/{apiary_id}/telegram/unlink")
def unlink_telegram(apiary_id: int, body: dict, x_api_key: str | None = Header(default=None)):
    if not _auth_ok(x_api_key):
        return _unauthorized()
    with _db_lock:
        cur = db.execute("DELETE FROM telegram_links WHERE apiary_id=? AND chat_id=?",
                         (apiary_id, str(body.get("chat_id", ""))))
        db.commit()
    return {"ok": True, "removed": cur.rowcount}


UI_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>SwarmSense Cloud</title>
<style>body{font-family:system-ui,sans-serif;max-width:900px;margin:2em auto;padding:0 1em}
.card{border:1px solid #ccc;border-radius:8px;padding:1em;margin:1em 0}code{background:#eee;padding:.1em .3em}
button{cursor:pointer} .muted{color:#666} li{margin:.3em 0}</style></head>
<body>
<h1>SwarmSense — per-apiary console</h1>
<p id="botstatus" class="muted">Checking Telegram bot…</p>
<div class="card"><label>API token (if configured): <input id="token" type="password"></label>
<button id="savetoken">save</button> <span id="tokenstate" class="muted"></span></div>
<div class="card"><h2>Create apiary</h2>
<input id="newname" placeholder="Apiary name (e.g. Apiary Nord)"> <button id="create">Create</button>
<p id="created"></p></div>
<div class="card"><h2>Apiaries</h2><ul id="list"></ul><div id="detail"></div></div>
<script>
const tok=()=>localStorage.getItem('swarm_token')||'';
const H=()=>({'Content-Type':'application/json','X-API-Key':tok()});
const $=id=>document.getElementById(id);
$('savetoken').onclick=()=>{localStorage.setItem('swarm_token',$('token').value);$('tokenstate').textContent='saved';refresh();};
async function refresh(){
  const st=await (await fetch('/api/telegram/status')).json();
  $('botstatus').textContent = st.configured ? ('Telegram bot: @'+st.bot_username+' — send it /link <CODE> after creating an apiary') : 'Telegram bot not configured on this Cloud (set TELEGRAM_BOT_TOKEN).';
  const r=await fetch('/api/apiaries',{headers:H()}); const ul=$('list'); ul.innerHTML='';
  if(!r.ok){ul.textContent='API error '+r.status+' (check token)';return;}
  const d=await r.json();
  for(const a of d.apiaries){const li=document.createElement('li');
    const b=document.createElement('button'); b.textContent=a.name+' ('+a.hives+' hives, '+a.telegram_links+' telegram links)';
    b.onclick=()=>detail(a.id); li.appendChild(b); ul.appendChild(li);}
}
async function detail(id){
  const r=await fetch('/api/apiaries/'+id,{headers:H()}); const a=await r.json(); const box=$('detail'); box.innerHTML='';
  const h=document.createElement('h3'); h.textContent=a.name+' — link code: '; const c=document.createElement('code'); c.textContent=a.link_code; h.appendChild(c); box.appendChild(h);
  const p=document.createElement('p'); p.textContent='In Telegram, message the bot:  /link '+a.link_code; box.appendChild(p);
  const inp=document.createElement('input'); inp.placeholder='hive_id e.g. hive-001';
  const add=document.createElement('button'); add.textContent='Add hive';
  add.onclick=async()=>{await fetch('/api/apiaries/'+id+'/hives',{method:'POST',headers:H(),body:JSON.stringify({hive_id:inp.value})});detail(id);};
  box.append(inp,add);
  const hl=document.createElement('p'); hl.textContent='Hives: '+(a.hives.join(', ')||'(none)'); box.appendChild(hl);
  const tl=document.createElement('p'); tl.textContent='Telegram chats: '+(a.telegram_links.map(l=>(l.username?('@'+l.username+' '):'')+l.chat_id).join(', ')||'(none linked)'); box.appendChild(tl);
  const rm=document.createElement('p'); rm.textContent='Recent measurements: '+a.recent_measurements.length; box.appendChild(rm);
}
$('create').onclick=async()=>{
  const r=await fetch('/api/apiaries',{method:'POST',headers:H(),body:JSON.stringify({name:$('newname').value})});
  const d=await r.json();
  $('created').textContent = r.ok ? ('Created "'+d.name+'" — Telegram link code: '+d.link_code) : ('Error '+r.status);
  refresh();};
$('token').value=tok(); refresh();
</script></body></html>"""


@app.get("/ui", response_class=HTMLResponse)
def ui():
    return HTMLResponse(UI_HTML)


@app.get("/")
def root():
    return HTMLResponse(UI_HTML)
