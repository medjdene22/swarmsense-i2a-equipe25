#!/usr/bin/env python3
"""Telegram Bot integration for the SwarmSense Cloud (stdlib urllib only).

- Poller thread: long-polls getUpdates and answers /link <CODE>, /status,
  /unlink, /help against the apiaries / telegram_links tables. It survives
  network errors and bad commands (back-off, then retry).
- Alert worker: alerts are queued by the ingest endpoint and sent from a
  background thread, so an HTTP request never waits on Telegram. An alert is
  logged (alert_logs) even when nobody is linked; it is pushed to every chat
  linked to the hive's apiary, at most once per hive per ALERT_DEDUPE_S.

Token: TELEGRAM_BOT_TOKEN env (cloud/.env, git-ignored).
TELEGRAM_API_BASE overrides the API base for the stub-bot E2E test.
"""
import json
import os
import queue
import threading
import time
import urllib.request

from models import AlertLog

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
BOT_API_BASE = os.environ.get("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")
POLL_INTERVAL_S = float(os.environ.get("TELEGRAM_POLL_INTERVAL_S", "2"))
ALERT_DEDUPE_S = float(os.environ.get("ALERT_DEDUPE_S", "120"))

_bot_username: str | None = None
_bot_lock = threading.Lock()
_last_alert_sent: dict[int, float] = {}        # hive id -> time of the last alert
_alerts: queue.Queue = queue.Queue(maxsize=1000)


def tg_api(method, payload=None, timeout=15):
    """Call the Telegram Bot API. Returns the `result` field, or None on error."""
    if not BOT_TOKEN:
        return None
    req = urllib.request.Request(f"{BOT_API_BASE}/bot{BOT_TOKEN}/{method}",
                                 data=json.dumps(payload or {}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read()).get("result")
    except Exception as e:                     # noqa: BLE001 - any failure is "try again later"
        print(f"[cloud/telegram] {method} failed: {e}", flush=True)
        return None


def bot_username():
    global _bot_username
    with _bot_lock:
        if _bot_username is None and BOT_TOKEN:
            _bot_username = (tg_api("getMe", timeout=10) or {}).get("username")
        return _bot_username


def _handle_command(db, chat_id, username, text):
    from models import Apiary, TelegramLink   # local: avoid import cycle at startup

    parts = text.strip().split()
    if not parts:
        return "Send /help to see commands."
    cmd = parts[0].split("@")[0].lower()
    if cmd == "/link" and len(parts) >= 2:
        apiary = db.query(Apiary).filter_by(link_code=parts[1].upper()).one_or_none()
        if apiary is None:
            return f"No apiary with code {parts[1].upper()}. Create one in the Cloud UI first."
        if db.query(TelegramLink).filter_by(apiary_id=apiary.id, chat_id=chat_id).one_or_none() is None:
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


def poller_loop():
    from db import SessionLocal

    offset, backoff = None, 1.0
    print("[cloud/telegram] poller started", flush=True)
    while True:
        try:
            payload = {"timeout": 5, "allowed_updates": ["message"]}
            if offset is not None:
                payload["offset"] = offset
            updates = tg_api("getUpdates", payload, timeout=15)
            if updates is None:
                raise ConnectionError("getUpdates failed")
            backoff = 1.0
            for u in updates:
                offset = u["update_id"] + 1
                msg = u.get("message") or {}
                chat = msg.get("chat") or {}
                text = msg.get("text") or ""
                if not text or "id" not in chat:
                    continue
                db = SessionLocal()
                try:
                    reply = _handle_command(db, int(chat["id"]),
                                            (msg.get("from") or {}).get("username", ""), text)
                    db.commit()
                except Exception as e:         # noqa: BLE001 - one bad command must not stop the bot
                    db.rollback()
                    reply = f"Command failed: {e.__class__.__name__}. Try /help."
                    print(f"[cloud/telegram] command {text!r} failed: {e}", flush=True)
                finally:
                    db.close()
                tg_api("sendMessage", {"chat_id": chat["id"], "text": reply})
            if not updates:
                time.sleep(POLL_INTERVAL_S)
        except Exception as e:                 # noqa: BLE001
            print(f"[cloud/telegram] poller error ({e}), retrying in {backoff:.0f}s", flush=True)
            time.sleep(backoff)
            backoff = min(backoff * 2, 60.0)


def alert_loop():
    """Send queued alerts. Items: (hive_id, hive_key, cls, message)."""
    from db import SessionLocal
    from models import Hive

    while True:
        hive_id, hive_key, cls, message = _alerts.get()
        try:
            db = SessionLocal()
            try:
                now = time.time()
                if now - _last_alert_sent.get(hive_id, 0) < ALERT_DEDUPE_S:
                    continue
                _last_alert_sent[hive_id] = now
                hive = db.get(Hive, hive_id)
                apiary = hive.apiary if hive else None
                text = (f"SwarmSense ALERT\nApiary: {apiary.name}\nHive: {hive_key}\n{message}"
                        if apiary else f"SwarmSense ALERT\nHive: {hive_key}\n{message}")
                sent = 0
                for link in (apiary.telegram_links if apiary else []):
                    sent += tg_api("sendMessage", {"chat_id": link.chat_id, "text": text}) is not None
                db.add(AlertLog(apiary_id=apiary.id if apiary else None, hive_id=hive_id,
                                cls=cls, message=text, recipients=sent))
                db.commit()
                print(f"[cloud/telegram] alert hive={hive_key} cls={cls} -> {sent} chats", flush=True)
            finally:
                db.close()
        except Exception as e:                 # noqa: BLE001 - never let the worker die
            print(f"[cloud/telegram] alert worker error: {e}", flush=True)
            time.sleep(1)


def enqueue_alert(hive_id, hive_key, cls, message):
    """Called from the ingest request: returns immediately."""
    try:
        _alerts.put_nowait((hive_id, hive_key, cls, message))
    except queue.Full:
        print("[cloud/telegram] alert queue full, alert dropped", flush=True)


def start_workers():
    threading.Thread(target=alert_loop, name="alert-worker", daemon=True).start()
    if BOT_TOKEN:
        threading.Thread(target=poller_loop, daemon=True, name="telegram-poller").start()
    else:
        print("[cloud/telegram] no TELEGRAM_BOT_TOKEN: bot disabled", flush=True)
