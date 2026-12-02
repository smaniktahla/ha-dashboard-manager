"""Sync the navbar-card nav overlay across every Lovelace dashboard.

navbar_card_snippet.yaml is meant to be "the exact same card pasted into every
dashboard" (see its own header comment), but HA Lovelace storage-mode
dashboards each hold a fully independent JSON config -- there's no live
shared reference, so a snippet change has always meant re-pasting it by hand
into every dashboard. This script does that re-pasting for you: it reads the
canonical card straight out of navbar_card_snippet.yaml, finds every
`type: custom:navbar-card` instance across every storage-mode dashboard (at
any nesting depth -- panel-view vertical-stacks, sections-view cards lists,
and anything buried deeper), and replaces each one wholesale with the
canonical card.

Talks to Home Assistant over its WebSocket API (no extra Python packages
beyond PyYAML, which HA's own environment already has). Run it wherever it
can reach that API -- typically on the HA host itself, authenticated with the
Supervisor token:

    ssh <ha-host>
    export SUPERVISOR_TOKEN=$(cat /run/s6/container_environment/SUPERVISOR_TOKEN)
    python3 tools/sync_navbar_card.py                 # dry run, lists what would change
    python3 tools/sync_navbar_card.py --apply          # writes the changes

Or against any reachable HA instance with a long-lived access token:

    python3 tools/sync_navbar_card.py --ha-url http://homeassistant.local:8123 \\
        --token <long-lived-access-token> --apply

Only touches dicts whose `type` is exactly `custom:navbar-card`; nothing else
in a dashboard's config is read or written.
"""
import argparse
import base64
import json
import os
import socket
import struct
import sys
from pathlib import Path
from urllib.parse import urlparse

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SNIPPET = REPO_ROOT / "dashboards" / "navbar_card_snippet.yaml"


def load_canonical_card(snippet_path: Path) -> dict:
    with open(snippet_path) as f:
        card = yaml.safe_load(f)
    if not isinstance(card, dict) or card.get("type") != "custom:navbar-card":
        raise ValueError(
            f"{snippet_path} does not parse to a single `type: custom:navbar-card` "
            "document -- has its structure changed?"
        )
    return card


class HAWebSocket:
    """Minimal RFC6455 WebSocket client -- enough to speak HA's WS API without
    any dependency beyond the standard library."""

    def __init__(self, ha_url: str, token: str):
        parsed = urlparse(ha_url)
        self.host = parsed.hostname
        self.port = parsed.port or (443 if parsed.scheme == "https" else 80)
        # The Supervisor's core proxy exposes the WebSocket API at /core/websocket
        # (distinct from its REST proxy path, /core/api/...); a normal HA base URL
        # exposes it at the usual /api/websocket.
        base_path = parsed.path.rstrip("/")
        self.path = f"{base_path}/websocket" if base_path else "/api/websocket"
        if parsed.scheme == "https":
            raise ValueError("wss:// not supported by this minimal client; use the plain http Supervisor proxy or an http:// HA URL")
        self.token = token
        self._buf = b""
        self._msg_id = 1
        self._connect()
        self._authenticate()

    def _connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET {self.path} HTTP/1.1\r\n"
            f"Host: {self.host}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        self.sock.sendall(req.encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("connection closed during WebSocket handshake")
            resp += chunk
        header, _, rest = resp.partition(b"\r\n\r\n")
        if b"101" not in header.split(b"\r\n")[0]:
            raise RuntimeError("WebSocket handshake failed: " + header.decode(errors="replace"))
        self._buf = rest

    def _send_frame(self, payload: bytes, opcode: int = 0x1):
        fin_opcode = 0x80 | opcode
        length = len(payload)
        mask_key = os.urandom(4)
        masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        if length < 126:
            header = struct.pack("!BB", fin_opcode, 0x80 | length)
        elif length < 65536:
            header = struct.pack("!BBH", fin_opcode, 0x80 | 126, length)
        else:
            header = struct.pack("!BBQ", fin_opcode, 0x80 | 127, length)
        self.sock.sendall(header + mask_key + masked)

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("connection closed")
            self._buf += chunk
        data, self._buf = self._buf[:n], self._buf[n:]
        return data

    def _recv_frame(self) -> bytes:
        hdr = self._recv_exact(2)
        b1 = hdr[1]
        masked = (b1 & 0x80) != 0
        length = b1 & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._recv_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._recv_exact(8))[0]
        mask_key = self._recv_exact(4) if masked else b""
        payload = self._recv_exact(length)
        if masked:
            payload = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        return payload

    def _authenticate(self):
        msg = json.loads(self._recv_frame())
        if msg["type"] != "auth_required":
            raise RuntimeError(f"unexpected first message: {msg}")
        self._send_frame(json.dumps({"type": "auth", "access_token": self.token}).encode())
        msg = json.loads(self._recv_frame())
        if msg["type"] != "auth_ok":
            raise RuntimeError(f"authentication failed: {msg}")

    def call(self, obj: dict) -> dict:
        obj = dict(obj)
        obj["id"] = self._msg_id
        mid = self._msg_id
        self._msg_id += 1
        self._send_frame(json.dumps(obj).encode())
        while True:
            resp = json.loads(self._recv_frame())
            if resp.get("id") == mid:
                return resp

    def close(self):
        self.sock.close()


def find_navbar_cards(node, found: list):
    if isinstance(node, dict):
        if node.get("type") == "custom:navbar-card":
            found.append(node)
        for v in node.values():
            find_navbar_cards(v, found)
    elif isinstance(node, list):
        for item in node:
            find_navbar_cards(item, found)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--ha-url", default="http://supervisor/core",
        help="HA base URL, e.g. http://homeassistant.local:8123. Defaults to the "
             "Supervisor's core proxy (only reachable from inside the HA host/container).",
    )
    parser.add_argument(
        "--token",
        help="HA access token. Defaults to $SUPERVISOR_TOKEN (the Supervisor proxy "
             "token, read from the usual container env file if the env var isn't set) "
             "when --ha-url is left at its default; otherwise required.",
    )
    parser.add_argument(
        "--snippet", type=Path, default=DEFAULT_SNIPPET,
        help=f"Path to the canonical card YAML (default: {DEFAULT_SNIPPET})",
    )
    parser.add_argument("--apply", action="store_true", help="Write changes (default: dry run only)")
    args = parser.parse_args()

    token = args.token or os.environ.get("SUPERVISOR_TOKEN")
    if not token and args.ha_url == "http://supervisor/core":
        token_file = Path("/run/s6/container_environment/SUPERVISOR_TOKEN")
        if token_file.exists():
            token = token_file.read_text().strip()
    if not token:
        sys.exit("No token available. Pass --token, set $SUPERVISOR_TOKEN, or run on the HA host.")

    canonical = load_canonical_card(args.snippet)
    print(f"Canonical card loaded from {args.snippet}\n")

    ws = HAWebSocket(args.ha_url, token)

    dashboards = ws.call({"type": "lovelace/dashboards/list"})["result"]
    targets = [{"url_path": None, "title": "<default>"}] + [
        {"url_path": d["url_path"], "title": d.get("title")}
        for d in dashboards if d.get("mode", "storage") == "storage"
    ]

    print(f"Mode: {'DRY RUN (pass --apply to write)' if not args.apply else 'APPLYING CHANGES'}")
    print(f"Scanning {len(targets)} storage-mode dashboards...\n")

    touched = []
    errors = []

    for t in targets:
        url_path = t["url_path"]
        resp = ws.call({"type": "lovelace/config", "url_path": url_path})
        if not resp.get("success"):
            err = resp.get("error", {})
            if err.get("code") == "config_not_found":
                continue
            errors.append((t["title"], err))
            continue

        config = resp["result"]
        found = []
        find_navbar_cards(config.get("views", []), found)
        if not found:
            continue

        changed = False
        for card in found:
            if card != canonical:
                changed = True
                if args.apply:
                    card.clear()
                    card.update(canonical)

        label = url_path or "<default>"
        print(f"- {label} ({t['title']}): {len(found)} navbar-card instance(s), "
              f"{'needs update' if changed else 'already current'}")

        if changed:
            touched.append(label)
            if args.apply:
                save = ws.call({"type": "lovelace/config/save", "url_path": url_path, "config": config})
                if not save.get("success"):
                    errors.append((label, save.get("error")))
                    print(f"    FAILED TO SAVE: {save.get('error')}")
                else:
                    print("    saved.")

    verb = "Would touch" if not args.apply else "Touched"
    print(f"\n{verb} {len(touched)} dashboard(s): {touched}")
    if errors:
        print(f"Errors: {errors}")
        sys.exit(1)

    ws.close()


if __name__ == "__main__":
    main()
