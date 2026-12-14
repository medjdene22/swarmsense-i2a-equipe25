#!/usr/bin/env python3
"""
Telegram Bot integration for the SwarmSense Cloud (stdlib urllib only).

- Poller thread: long-polls getUpdates, handling /link <CODE>, /status,
  /unlink, /help against the apiaries/telegram_links tables.
- Alert dispatch: explicit alert measurements for a hive assigned to an
  apiary are pushed to all chats linked to that apiary (deduped per
  hive+class for ALERT_DEDUPE_S seconds).

Token: TELEGRAM_BOT_TOKEN env (pass it via cloud/.env in compose — git-ignored).
API base override TELEGRAM_API_BASE exists for the stub-bot E2E test.
"""
import json
import os
import threading
import time
import urllib.request

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
BOT_API_BASE = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
POLL_INTERVAL_S = float(os.environ.get("TELEGRAM_POLL_INTERVAL_S", "2"))
ALERT_DEDUPE_S = float(os.environ.get("ALERT_DEDUPE_S", "120"))

_bot_username: str | None = None
_last_alert_sent: dict[tuple[int, str], float] = {}
_dedupe_lock = threading.Lock()


def tg_api(method: str, payload: dict | None = None, timeout: float = 15):
    """Call the Telegram Bot API. Returns the `result` field or None on error."""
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


def bot_username() -> str | None:
    global _bot_username
    if _bot_username is None and BOT_TOKEN:
        _bot_username = (tg_api("getMe", timeout=10) or {}).get("username")
    return _bot_username


def _handle_command(db, chat_id: int, username: str, text: str) -> str:
    from models import Apiary, TelegramLink  # local: avoid import cycle at startup

    parts = text.strip().split()
    if not parts:
        return "Send /help to see commands."
    cmd = parts[0].split("@")[0].lower()
    if cmd == "/link" and len(parts) >= 2:
        apiary = db.query(Apiary).filter_by(link_code=parts[1].upper()).one_or_none()
        if apiary is None:
            return f"No apiary with code {parts[1].upper()}. Create one in the Cloud UI first."
        link = db.query(TelegramLink).filter_by(apiary_id=apiary.id, chat_id=chat_id).one_or_none()
        if link is None:
            db.add(TelegramLink(apiary_id=apiary.id, chat_id=chat_id, username=username))
            db.commit()
        return f"Linked to apiary '{apiary.name}'. SwarmSense alerts for its hives will arrive here."
    if cmd == "/unlink":
        db.query(TelegramLink).filter_by(chat_id=chat_id).delete()
        db.commit()
        return "Unlinked from all apiaries. Send /link <CODE> to link again."
    if cmd == "/status":
        names = [a.name for a in db.query(Apiary.name)
                 .join(TelegramLink, TelegramLink.apiary_id == Apiary.id)
                 .filter(TelegramLink.chat_id == chat_id).all()]
        return ("Linked apiaries: " + ", ".join(names)) if names else \
            "Not linked to any apiary. Send /link <CODE> (code from the Cloud UI)."
    if cmd in ("/start", "/help"):
        return ("SwarmSense alerts bot. Commands:\n"
                "/link <CODE> - link this chat to an apiary (code from Cloud UI)\n"
                "/status - show linked apiaries\n/unlink - unlink this chat")
    return "Unknown command. Send /help."


def poller_loop() -> None:
    from db import SessionLocal

    offset = None
    print("[cloud/telegram] poller started", flush=True)
    while True:
        payload = {"timeout": 5, "allowed_updates": ["message"]}
        if offset is not None:
            payload["offset"] = offset
        updates = tg_api("getUpdates", payload, timeout=15)
        if not updates:
            time.sleep(POLL_INTERVAL_S)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            msg = u.get("message") or {}
            text, chat = msg.get("text") or "", msg.get("chat") or {}
            if not text or "id" not in chat:
                continue
            db = SessionLocal()
            try:
                reply = _handle_command(db, int(chat["id"]),
                                        (msg.get("from") or {}).get("username", ""), text)
            finally:
                db.close()
            tg_api("sendMessage", {"chat_id": chat["id"], "text": reply})


def start_poller() -> None:
    if BOT_TOKEN:
        threading.Thread(target=poller_loop, daemon=True, name="telegram-poller").start()


def alert_text(fields: dict, fog_verdict: dict | None, topic: str | None) -> tuple[str, str] | None:
    """(cls, message) if this measurement is an explicit alert, else None."""
    cls = str(fields.get("class") or fields.get("cls") or "")
    is_alert_topic = str((fog_verdict or {}).get("topic") or topic or "").endswith("/alerts")
    if cls in ("", "0", "normal") and not is_alert_topic:
        return None
    lines = [f"Class: {cls or 'alert'}"]
    if str(fields.get("explain", "")).strip():
        lines.append(str(fields["explain"]).strip())
    if fog_verdict and fog_verdict.get("anomaly_score") is not None:
        lines.append(f"Fog anomaly score: {fog_verdict['anomaly_score']}")
    return cls, "\n".join(lines)


def dispatch_alert(db, hive, fields: dict, fog_verdict: dict | None, topic: str | None) -> int:
    """Send an alert for `hive` to its apiary's linked chats. Returns recipients sent."""
    from models import AlertLog

    got = alert_text(fields, fog_verdict, topic)
    if got is None:
        return 0
    cls, body = got
    now = time.time()
    with _dedupe_lock:
        if now - _last_alert_sent.get((hive.id, cls), 0) < ALERT_DEDUPE_S:
            return 0
        _last_alert_sent[(hive.id, cls)] = now
    apiary = hive.apiary
    if apiary is None:
        return 0
    text = (f"SwarmSense ALERT\nApiary: {apiary.name}\nHive: {hive.hive_key}\n{body}")
    sent = 0
    for link in apiary.telegram_links:
        if tg_api("sendMessage", {"chat_id": link.chat_id, "text": text}) is not None:
            sent += 1
    db.add(AlertLog(apiary_id=apiary.id, hive_id=hive.id, cls=cls,
                    message=text, recipients=sent))
    db.commit()
    print(f"[cloud/telegram] alert hive={hive.hive_key} cls={cls} -> {sent} chats", flush=True)
    return sent
