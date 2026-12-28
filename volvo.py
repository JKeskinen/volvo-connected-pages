#!/usr/bin/env python3
"""
volvo.py - a small local tool for the Volvo Connected Vehicle API.

Enter your keys ONCE. They are saved next to this script in volvo_config.json,
and the refresh token is updated automatically on every run (so it never goes
stale from rotation).

Setup (once):
    python -I volvo.py login
        -> asks for Client ID, Client Secret, VCC API key (only the first time),
           opens a Volvo ID login, saves the refresh token and your VIN.

Then just:
    python volvo.py vehicles         # list your car(s)
    python volvo.py check            # which commands your car allows
    python volvo.py unlock           # send a command
    python volvo.py lock
    python volvo.py engine-start     # asks you to confirm first
    python volvo.py engine-stop
    python volvo.py login            # only if the token expired (re-login)

KEEP volvo_config.json PRIVATE. It holds your secrets. Do NOT upload or commit it.
"""

import base64
import getpass
import hashlib
import json
import os
import secrets
import sys
import urllib.parse
import urllib.request

AUTH = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/auth"
TOKEN = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token"
BASE = "https://api.volvocars.com/connected-vehicle/v2"
REDIRECT = "https://jkeskinen.github.io/volvo-connected-pages/volvo-callback/"
SCOPES = (
    "openid conve:commands conve:command_accessibility "
    "conve:lock conve:unlock conve:engine_start_stop "
    "conve:lock_status conve:engine_status conve:fuel_status "
    "conve:vehicle_relation conve:connectivity_status"
)
COMMANDS = {
    "lock", "unlock", "engine-start", "engine-stop",
    "honk", "flash", "honk-flash", "climatization-start", "climatization-stop",
}
CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "volvo_config.json")


def load_cfg() -> dict:
    if os.path.exists(CONFIG):
        with open(CONFIG, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_cfg(cfg: dict) -> None:
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    try:
        os.chmod(CONFIG, 0o600)
    except OSError:
        pass


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def post_token(form: dict, client_id: str, client_secret: str) -> dict:
    data = urllib.parse.urlencode(form).encode()
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    req = urllib.request.Request(TOKEN, data=data, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("Authorization", "Basic " + basic)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def api(method: str, path: str, access: str, api_key: str):
    # Volvo's API rejects a JSON POST with no body (HTTP 415), so send "{}".
    body = b"{}" if method == "POST" else None
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Authorization", "Bearer " + access)
    req.add_header("vcc-api-key", api_key)
    req.add_header("Accept", "application/json")
    if method == "POST":
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, e.read().decode(errors="replace")


def ensure_keys(cfg: dict) -> None:
    """Ask for the long-lived keys only if they are not saved yet."""
    if not cfg.get("client_id"):
        cfg["client_id"] = input("Client ID: ").strip()
    if not cfg.get("client_secret"):
        cfg["client_secret"] = getpass.getpass("Client Secret (hidden): ").strip()
    if not cfg.get("vcc_api_key"):
        cfg["vcc_api_key"] = input("VCC API key - Primary: ").strip()


def access_token(cfg: dict) -> str:
    """Refresh and return an access token; save the rotated refresh token."""
    if not cfg.get("refresh_token"):
        raise SystemExit("No refresh token saved. Run:  python volvo.py login")
    try:
        tok = post_token({
            "grant_type": "refresh_token",
            "refresh_token": cfg["refresh_token"],
            "client_id": cfg["client_id"],
        }, cfg["client_id"], cfg["client_secret"])
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")
        if e.code in (400, 401):
            raise SystemExit(
                f"Token refresh failed ({e.code}): {msg}\n"
                "The saved login expired. Run again:  python volvo.py login")
        raise
    if tok.get("refresh_token"):
        cfg["refresh_token"] = tok["refresh_token"]
        save_cfg(cfg)
    return tok["access_token"]


def do_login(cfg: dict) -> None:
    ensure_keys(cfg)
    verifier = b64url(secrets.token_bytes(64))
    challenge = b64url(hashlib.sha256(verifier.encode()).digest())
    params = {
        "client_id": cfg["client_id"],
        "response_type": "code",
        "redirect_uri": REDIRECT,
        "scope": SCOPES,
        "state": secrets.token_urlsafe(16),
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    print("\n1) Open this URL, sign in and approve:\n")
    print(AUTH + "?" + urllib.parse.urlencode(params))
    print("\n2) Copy the `code` shown on the callback page.\n")
    code = input("Paste the code here: ").strip()
    if "code=" in code:
        code = urllib.parse.parse_qs(urllib.parse.urlparse(code).query).get("code", [code])[0]
    tok = post_token({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT,
        "code_verifier": verifier,
    }, cfg["client_id"], cfg["client_secret"])
    cfg["refresh_token"] = tok["refresh_token"]
    save_cfg(cfg)
    print("\nLogin OK, refresh token saved.")
    # save the VIN too, for convenience
    access = tok["access_token"]
    s, d = api("GET", "/vehicles", access, cfg["vcc_api_key"])
    if s == 200:
        vins = [v.get("vin") for v in d.get("data", [])]
        print("Vehicles:", vins)
        if len(vins) == 1:
            cfg["vin"] = vins[0]
            save_cfg(cfg)
    else:
        print("GET /vehicles:", s, d)


def need_vin(cfg: dict) -> str:
    vin = cfg.get("vin") or input("VIN: ").strip()
    cfg["vin"] = vin
    save_cfg(cfg)
    return vin


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    cmd = args[0].lower()
    cfg = load_cfg()

    if cmd == "login":
        do_login(cfg)
        return

    ensure_keys(cfg)
    save_cfg(cfg)
    access = access_token(cfg)

    if cmd == "vehicles":
        print(json.dumps(api("GET", "/vehicles", access, cfg["vcc_api_key"])[1], indent=2))
        return
    if cmd == "check":
        vin = need_vin(cfg)
        for p in (f"/vehicles/{vin}/command-accessibility", f"/vehicles/{vin}/commands"):
            s, d = api("GET", p, access, cfg["vcc_api_key"])
            print(f"\n{p} -> {s}")
            print(json.dumps(d, indent=2) if isinstance(d, (dict, list)) else d)
        return
    if cmd in COMMANDS:
        vin = need_vin(cfg)
        if cmd == "engine-start":
            print("engine-start REALLY STARTS THE ENGINE. Car must be outdoors / ventilated.")
            if input('Type "YES" to send: ').strip() != "YES":
                print("Cancelled.")
                return
        s, d = api("POST", f"/vehicles/{vin}/commands/{cmd}", access, cfg["vcc_api_key"])
        print(f"\n{cmd} -> HTTP {s}")
        print(json.dumps(d, indent=2) if isinstance(d, (dict, list)) else d)
        return

    print("Unknown command:", cmd)
    print("Use one of: login, vehicles, check,", ", ".join(sorted(COMMANDS)))


if __name__ == "__main__":
    main()
