#!/usr/bin/env python3
"""
Send ONE command to the car through the Volvo Connected Vehicle API, using a
refresh token you already have. It asks you to confirm before sending.

!!! engine-start really starts the engine. Only use it when the car is
    OUTDOORS / well ventilated - never in a closed garage (exhaust / CO). !!!

Usage:
    python3 -I volvo_command.py
"""

import base64
import getpass
import json
import urllib.parse
import urllib.request

TOKEN = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token"
BASE = "https://api.volvocars.com/connected-vehicle/v2"

VALID = {
    "lock", "unlock", "engine-start", "engine-stop",
    "honk", "flash", "honk-flash", "climatization-start", "climatization-stop",
}


def main() -> None:
    print("== Volvo command sender ==\n")
    client_id = input("Client ID: ").strip()
    client_secret = getpass.getpass("Client Secret (hidden): ").strip()
    api_key = input("VCC API key - Primary: ").strip()
    refresh = getpass.getpass("Refresh token (hidden): ").strip()
    vin = input("VIN: ").strip()
    command = (input("Command [engine-start]: ").strip() or "engine-start").lower()

    if command not in VALID:
        print("Unknown command. One of:", ", ".join(sorted(VALID)))
        return

    print(f"\nAbout to send '{command}' to {vin}.")
    if command == "engine-start":
        print("This REALLY STARTS THE ENGINE. Make sure the car is outdoors / ventilated.")
    if input('Type "YES" to send: ').strip() != "YES":
        print("Cancelled. Nothing sent.")
        return

    # refresh the access token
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
        print("\nNote: a new refresh token was issued (use this one next time):\n", tok["refresh_token"])

    # send the command (v2 commands carry no body)
    creq = urllib.request.Request(
        f"{BASE}/vehicles/{vin}/commands/{command}", data=b"", method="POST")
    creq.add_header("Authorization", "Bearer " + access)
    creq.add_header("vcc-api-key", api_key)
    creq.add_header("Content-Type", "application/json")
    creq.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(creq, timeout=60) as r:
            status, body = r.status, json.load(r)
    except urllib.error.HTTPError as e:
        status, body = e.code, e.read().decode(errors="replace")

    print(f"\n--- result (HTTP {status}) ---")
    print(json.dumps(body, indent=2) if isinstance(body, (dict, list)) else body)


if __name__ == "__main__":
    main()
