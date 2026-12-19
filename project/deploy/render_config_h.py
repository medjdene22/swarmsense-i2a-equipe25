#!/usr/bin/env python3
"""
Write the private edge/wokwi/config.h for a deployed broker (git-ignored).

Usage:
  MOSQUITTO_EDGE_PASSWORD=... python3 deploy/render_config_h.py \
      --host ssh.alpha.openscaler.net --port 9521 --ca deploy/secrets/ca.crt \
      --user edge25 [--out edge/wokwi/config.h]

The broker password comes from the environment (or --password-file), never
from the command line, where it would be visible in `ps`. The generated file
is the public template (edge/wokwi/config.example.h) with the TLS broker
active and its CA pinned. Annex F.2: this file must never be committed or
uploaded to the public Wokwi project.
"""
import argparse
import os
import re
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
TEMPLATE = PROJECT / "edge" / "wokwi" / "config.example.h"
DEFAULT_OUT = PROJECT / "edge" / "wokwi" / "config.h"


def c_string(pem):
    """PEM text as a C string literal."""
    return "".join(f"{line}\\n" for line in pem.strip().splitlines()) + '"'


def render(host, port, user, password, ca_pem, replay_mode=0):
    text = TEMPLATE.read_text()
    block = (
        f'#define MQTT_HOST      "{host}"\n'
        f'#define MQTT_PORT      {port}\n'
        f'#define MQTT_TLS       1\n'
        f'#define MQTT_USER      "{user}"\n'
        f'#define MQTT_PASSWORD  "{password}"\n'
        f'#define MQTT_CA        "{c_string(ca_pem)}'
    )
    # line-start anchors: the template's comment block also contains
    # "// #define MQTT_HOST ..." examples, which must not be spliced
    start = re.search(r"(?m)^#define MQTT_HOST\s", text).start()
    end = re.search(r"(?m)^#define MQTT_CLIENT_ID\s", text).start()
    text = text[:start] + block + "\n" + text[end:]
    return re.sub(r"#define REPLAY_MODE \d", f"#define REPLAY_MODE {replay_mode}", text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True, help="public MQTT host (must match the certificate)")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--ca", required=True, help="CA certificate PEM")
    ap.add_argument("--user", default="edge25")
    ap.add_argument("--password-file", default=None,
                    help="file holding the password; default: $MOSQUITTO_EDGE_PASSWORD")
    ap.add_argument("--replay-mode", type=int, default=0, help="0 = live, 1 = replay (default 0)")
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args()

    password = os.environ.get("MOSQUITTO_EDGE_PASSWORD", "")
    if args.password_file:
        password = Path(args.password_file).read_text().strip()
    if not password:
        raise SystemExit("no password: set MOSQUITTO_EDGE_PASSWORD or pass --password-file")
    out = Path(args.out)
    out.write_text(render(args.host, args.port, args.user, password,
                          Path(args.ca).read_text(), args.replay_mode))
    os.chmod(out, 0o600)
    print(f"wrote {out} (broker {args.host}:{args.port}, TLS, user {args.user}, "
          f"REPLAY_MODE {args.replay_mode})")


if __name__ == "__main__":
    main()
