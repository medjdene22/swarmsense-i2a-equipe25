#!/usr/bin/env python3
"""
SwarmSense – Python-emulated apiary (Annex F.4 option E).

Plays N hive nodes over MQTT for load, security and outage tests without
hardware. It complements (never replaces) the Wokwi node.

  python3 emu_apiary.py --broker broker.emqx.io --hives 20 --duration 60
  python3 emu_apiary.py --broker 127.0.0.1 --hives 20 --duration 60 --outage

Modes:
  default : each hive publishes telemetry (Senger-schema JSON) at --rate Hz,
            plus occasional alerts; counters printed every 10 s
  --outage: hives are disconnected for 10 s mid-run, then reconnect; the
            report counts lost/reconnected messages (robustness test, F.7)

The script also listens on .../fog/verdict to prove the Fog service is alive.
"""
import argparse
import json
import random
import threading
import time

import paho.mqtt.client as mqtt

RNG = random.Random(7)
lock = threading.Lock()
stats = {"sent": 0, "alerts": 0, "verdicts": 0, "reconnects": 0, "errors": 0}


def hive_payload(key, tick):
    t0 = 34.6 + 0.8 * RNG.random()
    return json.dumps({
        "ts": int(time.time() * 1000),
        "team": f"m2i2a/equipe{key:02d}",
        "key": key,
        "sample_ms": 1000,
        "t_i": [round(t0 - 1.1 + 0.2 * RNG.random(), 2),
                round(t0 - 0.5 + 0.2 * RNG.random(), 2),
                round(t0 + 0.2 * RNG.random(), 2),
                round(t0 - 0.5 + 0.2 * RNG.random(), 2),
                round(t0 - 1.1 + 0.2 * RNG.random(), 2)],
        "t_o": round(18 + 4 * RNG.random(), 2),
        "h": round(55 + 10 * RNG.random(), 1),
        "w": round(38 + 0.6 * RNG.random(), 3),
        "tick": tick,
    })


def hive(key, broker, rate, duration, outage, prefix, stop_evt, tls=False,
         ca_file=None, user=None, password=None):
    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                      client_id=f"emu-hive-{key:02d}")
    if user:
        cli.username_pw_set(user, password)
    if tls:
        import ssl
        cli.tls_set(ca_certs=ca_file or None, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    port = 8883 if tls else 1883
    topic = f"{prefix}/edge/sensors"
    try:
        cli.connect(broker, port, keepalive=60)
    except OSError:
        with lock:
            stats["errors"] += 1
        return
    cli.loop_start()

    t_end = time.time() + duration
    tick = 0
    outage_done = False
    while time.time() < t_end and not stop_evt.is_set():
        if outage and not outage_done and time.time() > t_end - duration / 2:
            outage_done = True
            cli.loop_stop(); cli.disconnect()
            time.sleep(10)                       # simulated broker/Wi-Fi outage
            try:
                cli.reinitialise(f"emu-hive-{key:02d}-r")
                if user:
                    cli.username_pw_set(user, password)
                if tls:
                    import ssl
                    cli.tls_set(ca_certs=ca_file or None,
                                tls_version=ssl.PROTOCOL_TLS_CLIENT)
                cli.connect(broker, port, keepalive=60)
                cli.loop_start()
                with lock:
                    stats["reconnects"] += 1
            except OSError:
                with lock:
                    stats["errors"] += 1
                return

        info = cli.publish(topic, hive_payload(key, tick))
        if info.rc == mqtt.MQTT_ERR_SUCCESS:
            with lock:
                stats["sent"] += 1
        else:
            with lock:
                stats["errors"] += 1
        if tick % 60 == 59:                      # ~1 alert/min/hive
            cli.publish(f"{prefix}/edge/alerts",
                        json.dumps({"ts": int(time.time() * 1000),
                                    "class": "imminent", "hive": key}), retain=True)
            with lock:
                stats["alerts"] += 1
        tick += 1
        time.sleep(1.0 / rate)

    cli.loop_stop()
    cli.disconnect()


def monitor(broker, prefix, duration, tls=False, ca_file=None, user=None,
            password=None):
    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="emu-monitor")
    if user:
        cli.username_pw_set(user, password)
    if tls:
        import ssl
        cli.tls_set(ca_certs=ca_file or None, tls_version=ssl.PROTOCOL_TLS_CLIENT)
    cli.on_message = lambda c, u, m: stats.__setitem__(
        "verdicts", stats["verdicts"] + 1)
    try:
        cli.connect(broker, 8883 if tls else 1883, keepalive=60)
    except OSError:
        return
    cli.subscribe(f"{prefix}/fog/verdict")
    cli.loop_start()
    time.sleep(duration + 5)
    cli.loop_stop()
    cli.disconnect()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default="broker.emqx.io")
    ap.add_argument("--hives", type=int, default=20)
    ap.add_argument("--rate", type=float, default=0.2, help="msgs/s per hive")
    ap.add_argument("--duration", type=int, default=60)
    ap.add_argument("--prefix", default="m2i2a/equipe07")
    ap.add_argument("--outage", action="store_true")
    ap.add_argument("--tls", action="store_true", help="MQTT over TLS (port 8883)")
    ap.add_argument("--ca", default=None, help="CA bundle PEM for TLS")
    ap.add_argument("--user", default=None)
    ap.add_argument("--password", default=None)
    args = ap.parse_args()

    stop_evt = threading.Event()
    threading.Thread(target=monitor,
                     args=(args.broker, args.prefix, args.duration, args.tls,
                           args.ca, args.user, args.password), daemon=True).start()
    threads = [threading.Thread(target=hive, daemon=True,
                                args=(k, args.broker, args.rate, args.duration,
                                      args.outage, args.prefix, stop_evt, args.tls,
                                      args.ca, args.user, args.password))
               for k in range(1, args.hives + 1)]
    t0 = time.time()
    for t in threads:
        t.start()

    while any(t.is_alive() for t in threads):
        time.sleep(10)
        with lock:
            el = time.time() - t0
            print(f"[emu] {el:5.0f}s  sent={stats['sent']}  alerts={stats['alerts']}  "
                  f"verdicts={stats['verdicts']}  reconnects={stats['reconnects']}  "
                  f"errors={stats['errors']}  "
                  f"({stats['sent'] / max(el, 1):.1f} msg/s, "
                  f"{stats['sent'] / max(el, 1) * 138 / 60:.0f} bytes/min avg payload)")
    print("[emu] done:", json.dumps(stats))


if __name__ == "__main__":
    main()
