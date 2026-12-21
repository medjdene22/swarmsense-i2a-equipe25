"""Store-and-forward: drain the SQLite spool to the Cloud (and InfluxDB).

Runs in its own thread. Every row is pushed until the Cloud accepts it
(at-least-once Fog -> Cloud); rows that keep failing back off exponentially
and are dropped after MAX_ATTEMPTS so one poison message cannot jam the queue.
InfluxDB writes are dashboard-only and never block forwarding.
"""
import json
import logging
import time

import requests

from protocol import influx_lines

log = logging.getLogger("fog")

MAX_ATTEMPTS = 20                 # per-row Cloud attempts before dropping
BATCH_SIZE = 200                  # rows per drain pass
INFLUX_TIMEOUT_S = 3
BACKOFF_CAP_S = 30.0              # retry delay cap: min(cap, 2 ** min(fails, 5))


class Forwarder:
    def __init__(self, cloud, spool, *, influx_url, influx_db, wake, stop):
        self._cloud = cloud
        self._spool = spool
        self._influx_url = influx_url
        self._influx_db = influx_db
        self._wake = wake         # set by Fog.handle() when the spool has work
        self._stop = stop
        self.retry_at = 0.0       # monotonic time of the next Cloud attempt
        self.fails = 0            # consecutive failed Cloud attempts
        self.influx_fail = False

    def forward_once(self):
        """Push every due row to the Cloud. Returns the number still waiting."""
        rows = self._spool.due(BATCH_SIZE)
        if not rows:
            return 0
        if self._influx_url:
            self._write_influx(rows)
        done, drop, failed = [], [], []
        for row_id, topic, raw, attempts in rows:
            try:
                payload = json.loads(raw)
            except ValueError:
                drop.append(row_id)
                continue
            state, detail = self._cloud.post_measurement(payload, topic)
            if state == "ok":
                done.append(row_id)
            elif state == "drop" or attempts + 1 >= MAX_ATTEMPTS:
                drop.append(row_id)
                log.error("message dropped after %d attempt(s): %s", attempts + 1, detail)
            else:
                failed.append((row_id, detail))
        self._spool.remove(done + drop)
        if failed:
            self._spool.bump([r for r, _ in failed])
            self.fails += 1
            self.retry_at = time.monotonic() + min(BACKOFF_CAP_S, 2.0 ** min(self.fails, 5))
            log.warning("cloud unreachable -> %d message(s) kept in spool (%s)",
                        len(failed), failed[0][1])
        else:
            self.fails = 0
        return self._spool.pending()

    def _write_influx(self, rows):
        lines = []
        for _, _, raw, _ in rows:
            try:
                lines += influx_lines(json.loads(raw))
            except ValueError:
                continue
        if not lines:
            return
        try:
            requests.post(f"{self._influx_url}/write", params={"db": self._influx_db},
                          data="\n".join(lines), timeout=INFLUX_TIMEOUT_S)
            self.influx_fail = False
        except requests.RequestException as e:
            if not self.influx_fail:
                log.warning("influx write failed (dashboard only): %s", e)
            self.influx_fail = True

    def loop(self):
        while not self._stop.is_set():
            self._wake.wait(timeout=1.0)
            self._wake.clear()
            pause = self.retry_at - time.monotonic()
            if pause > 0:
                self._stop.wait(pause)
                continue
            self.forward_once()
