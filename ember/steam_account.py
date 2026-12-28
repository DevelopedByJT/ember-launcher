"""Optional Steam sign-in, so Ember can also list games you haven't installed.

You sign in on Steam's own website in your browser. Ember never sees your
password: Steam only confirms which account number is yours.
"""

import json
import re
import secrets
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qsl, urlencode, urlsplit

from ember import net

LOGIN = "https://steamcommunity.com/openid/login"
OPENID = "http://specs.openid.net/auth/2.0"
SIGNED_FIELDS = {"op_endpoint", "return_to", "response_nonce", "assoc_handle", "claimed_id", "identity"}


class SteamError(Exception):
    """A problem worth showing to the user, in plain words."""


class _Reply(BaseHTTPRequestHandler):
    """Receives Steam's answer on this computer only."""

    timeout = 5

    def do_GET(self):
        address = urlsplit(self.path)
        # The path holds a one-time secret, so other pages can't fake a reply.
        if not secrets.compare_digest(address.path.encode(), self.server.secret_path.encode()):
            return self.send_error(404)
        self.server.answer = parse_qsl(address.query)
        page = b"<!doctype html><title>Ember</title><h2>Done. You can go back to Ember.</h2>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, *_):
        """Keep sign-in details out of the logs."""


def sign_in(open_browser, cancelled, wait=180):
    """Return your Steam account number once Steam confirms it."""
    with HTTPServer(("127.0.0.1", 0), _Reply) as server:
        server.timeout = 0.5
        server.answer = None
        server.secret_path = f"/steam/{secrets.token_urlsafe(32)}"
        home = f"http://127.0.0.1:{server.server_port}"
        return_to = home + server.secret_path
        anyone = f"{OPENID}/identifier_select"
        open_browser(LOGIN + "?" + urlencode({
            "openid.ns": OPENID, "openid.mode": "checkid_setup",
            "openid.return_to": return_to, "openid.realm": home + "/",
            "openid.identity": anyone, "openid.claimed_id": anyone,
        }))
        deadline = time.monotonic() + wait
        while server.answer is None:
            if cancelled.is_set() or time.monotonic() > deadline:
                raise SteamError("Steam sign-in was cancelled or timed out.")
            server.handle_request()
    return verify(server.answer, return_to)


def verify(answer, return_to):
    """Check with Steam that the reply is genuine and meant for us."""
    reply = dict(answer)
    signed = set(reply.get("openid.signed", "").split(","))
    account = re.fullmatch(r"https://steamcommunity\.com/openid/id/(\d{17})",
                           reply.get("openid.claimed_id", ""))
    genuine = (
        len(reply) == len(answer)  # no repeated fields
        and account
        and reply.get("openid.identity") == reply["openid.claimed_id"]
        and reply.get("openid.mode") == "id_res"
        and reply.get("openid.op_endpoint") == LOGIN
        and reply.get("openid.return_to") == return_to
        and signed >= SIGNED_FIELDS
    )
    if genuine:
        body = urlencode({**reply, "openid.mode": "check_authentication"}).encode()
        genuine = b"is_valid:true" in net.fetch(LOGIN, body=body, limit=4096).splitlines()
    if not genuine:
        raise SteamError("Steam didn't confirm the sign-in. Please try again.")
    return account[1]


def owned_games(steam_id, api_key):
    """Every game on the account, with total playtime."""
    if not re.fullmatch(r"[0-9a-fA-F]{32}", api_key):
        raise SteamError("Add your Steam Web API key first. It should be 32 letters and numbers.")
    query = {"steamid": steam_id, "include_appinfo": True, "include_played_free_games": True}
    reply = net.fetch_json(
        "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/",
        params={"input_json": json.dumps(query)},
        headers={"x-webapi-key": api_key},  # a header, so the key never appears in an address
        limit=20 * net.MB,
    )
    games = reply.get("response", {}).get("games")
    if not games:
        raise SteamError("Steam sent no games. In Steam's privacy settings, set Game details to Public.")
    wanted = ("appid", "name", "playtime_forever", "rtime_last_played")
    return [{name: game.get(name) for name in wanted} for game in games]
