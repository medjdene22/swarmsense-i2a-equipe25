"""SQLite store-and-forward: every message is persisted before any network I/O.

A row lives in the spool until the Cloud has accepted it. The table is bounded
(MAX_ROWS oldest rows are dropped first) so an outage cannot fill the disk.
"""
import logging
import sqlite3
import threading

log = logging.getLogger("fog")

MAX_ROWS = 20000


class Spool:
    def __init__(self, path, max_rows=MAX_ROWS):
        self.max_rows = max_rows
        self.dropped = 0
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""CREATE TABLE IF NOT EXISTS spool(
            id INTEGER PRIMARY KEY, ts INTEGER, topic TEXT, payload TEXT, attempts INTEGER DEFAULT 0)""")
        self._db.commit()

    def add(self, ts, topic, payload):
        with self._lock:
            self._db.execute("INSERT INTO spool(ts, topic, payload) VALUES (?, ?, ?)",
                             (ts, topic, payload))
            over = self._db.execute("SELECT COUNT(*) FROM spool").fetchone()[0] - self.max_rows
            if over > 0:
                self._db.execute("DELETE FROM spool WHERE id IN "
                                 "(SELECT id FROM spool ORDER BY id LIMIT ?)", (over,))
                self.dropped += over
                log.warning("spool full: dropped %d oldest message(s)", over)
            self._db.commit()

    def due(self, limit=200):
        """Oldest unforwarded rows as (id, topic, payload, attempts)."""
        with self._lock:
            return self._db.execute(
                "SELECT id, topic, payload, attempts FROM spool ORDER BY id LIMIT ?",
                (limit,)).fetchall()

    def remove(self, ids):
        if not ids:
            return
        with self._lock:
            self._db.executemany("DELETE FROM spool WHERE id = ?", [(i,) for i in ids])
            self._db.commit()

    def bump(self, ids):
        with self._lock:
            self._db.executemany("UPDATE spool SET attempts = attempts + 1 WHERE id = ?",
                                 [(i,) for i in ids])
            self._db.commit()

    def pending(self):
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM spool").fetchone()[0]

    def close(self):
        with self._lock:
            self._db.close()
