#!/usr/bin/env python3
"""
One-time helper to get a Volvo ID refresh token for the Connected Vehicle API.

Run this ONCE on your own computer. It never sends your secret anywhere except
to Volvo's own token endpoint. Nothing is stored unless you save the output.

What it does:
  1. builds the Volvo ID login URL (with PKCE) and prints it,
  2. you open it, sign in, approve; Volvo redirects to your callback page,
     which shows a `code`,
  3. you paste that code here,
  4. it exchanges the code for a refresh token (and tests GET /vehicles).

Usage:
    python3 -I volvo_get_token.py

Needs only the Python standard library. No pip installs.
"""

import base64
import getpass
import hashlib
import json
import os
import secrets
import urllib.parse
import urllib.request

AUTH = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/auth"
TOKEN = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token"
API = "https://api.volvocars.com/connected-vehicle/v2/vehicles"

REDIRECT = "https://jkeskinen.github.io/volvo-connected-pages/volvo-callback/"
SCOPES = (
    "openid offline_access "
    "conve:commands conve:command_accessibility "
    "conve:lock conve:unlock conve:engine_start_stop "
    "conve:lock_status conve:engine_status conve:fuel_status "
    "conve:vehicle_relation conve:connectivity_status"
)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def main() -> None:
    print("== Volvo refresh-token helper ==\n")
    client_id = input("Client ID: ").strip()
    client_secret = getpass.getpass("Client Secret (hidden): ").strip()
    api_key = input("VCC API key (primary, for the test call): ").strip()
    redirect = input(f"Redirect URI [{REDIRECT}]: ").strip() or REDIRECT

    # PKCE
    verifier = b64url(secrets.token_bytes(64))
    challenge = b64url(hashlib.sha256(verifier.encode()).digest())
    state = secrets.token_urlsafe(16)

    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": redirect,
        "scope": SCOPES,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    url = AUTH + "?" + urllib.parse.urlencode(params)
    print("\n1) Open this URL in your browser, sign in and approve:\n")
    print(url)
    print(
        "\n2) You are redirected to your callback page, which shows a `code`."
        "\n   (or copy the whole redirected URL and take the code= value)\n"
    )
    code = input("Paste the authorization code here: ").strip()
    # tolerate a pasted full URL
    if "code=" in code:
        code = urllib.parse.parse_qs(urllib.parse.urlparse(code).query).get("code", [code])[0]

    form = urllib.parse.urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect,
        "code_verifier": verifier,
    }).encode()
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    req = urllib.request.Request(TOKEN, data=form, method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    req.add_header("Authorization", "Basic " + basic)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            tok = json.load(r)
    except urllib.error.HTTPError as e:
        print("\nToken exchange FAILED:", e.code, e.read().decode(errors="replace"))
        return

    refresh = tok.get("refresh_token", "")
    access = tok.get("access_token", "")
    print("\n=== SUCCESS ===")
    print("Refresh token (save this as VOC_REFRESH_TOKEN):\n")
    print(refresh)
    print("\nAccess token expires in:", tok.get("expires_in"), "seconds")

    # read-only test: list vehicles
    if access and api_key:
        print("\nTesting GET /vehicles (read-only)...")
        tr = urllib.request.Request(API, method="GET")
        tr.add_header("Authorization", "Bearer " + access)
        tr.add_header("vcc-api-key", api_key)
        tr.add_header("Accept", "application/json")
        try:
            with urllib.request.urlopen(tr, timeout=30) as r:
                data = json.load(r)
            vins = [v.get("vin") for v in data.get("data", [])]
            print("Vehicles on the account:", vins or "(none returned)")
        except urllib.error.HTTPError as e:
            print("GET /vehicles returned:", e.code, e.read().decode(errors="replace"))

    print("\nDone. Put the refresh token, client id/secret and VCC key into your")
    print(".env (VOC_CLIENT_ID, VOC_CLIENT_SECRET, VOC_VCC_API_KEY, VOC_REFRESH_TOKEN).")


if __name__ == "__main__":
    main()
