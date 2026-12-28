#!/usr/bin/env python3
"""
Read-only check against the Volvo Connected Vehicle API, using a refresh token
you already have (no browser login needed). It:
  1. refreshes an access token,
  2. lists your vehicles (VIN),
  3. for the vehicle, shows command-accessibility: which remote commands your
     specific car supports (lock, unlock, engine start, ...).

Nothing is changed on the car. No command is sent.

Usage:
    python3 -I volvo_check.py
"""

import getpass
import json
import urllib.parse
import urllib.request

TOKEN = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token"
BASE = "https://api.volvocars.com/connected-vehicle/v2"


def api_get(path: str, access: str, api_key: str):
    req = urllib.request.Request(BASE + path, method="GET")
    req.add_header("Authorization", "Bearer " + access)
    req.add_header("vcc-api-key", api_key)
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")


def main() -> None:
    print("== Volvo read-only check ==\n")
    client_id = input("Client ID: ").strip()
    client_secret = getpass.getpass("Client Secret (hidden): ").strip()
    api_key = input("VCC API key - Primary: ").strip()
    refresh = getpass.getpass("Refresh token (hidden): ").strip()

    import base64
    form = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": refresh,
        "client_id": client_id,
    }).encode()
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    req = urllib.request.Request(TOKEN, data=form, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("Authorization", "Basic " + basic)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            tok = json.load(r)
    except urllib.error.HTTPError as e:
        print("Token refresh FAILED:", e.code, e.read().decode(errors="replace"))
        return
    access = tok["access_token"]
    if tok.get("refresh_token"):
        print("Note: a new refresh token was issued. New value:\n", tok["refresh_token"], "\n")

    status, data = api_get("/vehicles", access, api_key)
    print("\nGET /vehicles ->", status)
    if status != 200:
        print(data)
        return
    vins = [v.get("vin") for v in data.get("data", [])]
    print("Vehicles:", vins or "(none)")
    if not vins:
        return

    for vin in vins:
        print(f"\n--- command-accessibility for {vin} ---")
        s, d = api_get(f"/vehicles/{vin}/command-accessibility", access, api_key)
        print("status:", s)
        print(json.dumps(d, indent=2) if isinstance(d, (dict, list)) else d)
        print(f"\n--- available commands for {vin} ---")
        s2, d2 = api_get(f"/vehicles/{vin}/commands", access, api_key)
        print("status:", s2)
        print(json.dumps(d2, indent=2) if isinstance(d2, (dict, list)) else d2)


if __name__ == "__main__":
    main()
