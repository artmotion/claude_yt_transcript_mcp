"""OAuth-Ablauf wie Claude ihn durchläuft, plus Negativtests. Nur Standardbibliothek.

Läuft in einem Container im frontend-Netz, also dort, wo sonst cloudflared steht.
Aufruf: oauth_flow.py <proxy-url> <external-url> <passwort>
"""

import base64
import hashlib
import json
import re
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request

PROXY, EXTERNAL, PASSWORD = sys.argv[1:4]
CALLBACK = "http://localhost:33418/callback"
cookies: dict[str, str] = {}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


opener = urllib.request.build_opener(NoRedirect)


def call(path, data=None, headers=None, form=False):
    headers = dict(headers or {})
    if cookies:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    body = None
    if data is not None:
        body = (urllib.parse.urlencode(data) if form else json.dumps(data)).encode()
        kind = "x-www-form-urlencoded" if form else "json"
        headers.setdefault("Content-Type", f"application/{kind}")
    url = path if path.startswith("http") else PROXY + path
    request = urllib.request.Request(url.replace(EXTERNAL, PROXY), data=body, headers=headers)
    try:
        response = opener.open(request, timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    for line in response.headers.get_all("Set-Cookie") or []:
        name, _, value = line.split(";")[0].partition("=")
        cookies[name] = value
    return response.status, response.headers, response.read().decode()


def check(name, condition, detail=""):
    print(("ok   " if condition else "FAIL ") + name, "" if condition else detail)
    if not condition:
        sys.exit(1)


def mcp(token, method, params=None):
    headers = {"Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return call("/mcp", message, headers)


status, headers, _ = mcp(None, "tools/list")
check("ohne Token 401", status == 401, status)
metadata = re.search(r'resource_metadata="([^"]+)"', headers["WWW-Authenticate"])[1]
resource = json.loads(call(metadata)[2])
check("Resource Metadata", resource["resource"] == f"{EXTERNAL}/mcp", resource)
server = json.loads(call("/.well-known/oauth-authorization-server")[2])
check("nur PKCE S256", server["code_challenge_methods_supported"] == ["S256"], server)

registration = {"client_name": "smoke", "token_endpoint_auth_method": "none"}
status, _, body = call(
    server["registration_endpoint"], {**registration, "redirect_uris": ["http://evil.example/cb"]}
)
check("fremde http-Callback-URL abgelehnt", status == 400, body)
registration["redirect_uris"] = [CALLBACK]
registration["grant_types"] = ["authorization_code", "refresh_token"]
client = json.loads(call(server["registration_endpoint"], registration)[2])["client_id"]

verifier = secrets.token_urlsafe(48)
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
query = {
    "response_type": "code",
    "client_id": client,
    "redirect_uri": CALLBACK,
    "state": secrets.token_urlsafe(16),
    "resource": f"{EXTERNAL}/mcp",
}
authorize = server["authorization_endpoint"]
_, headers, _ = call(f"{authorize}?{urllib.parse.urlencode(query)}")
check("ohne PKCE kein Code", "code=" not in (headers["Location"] or ""), headers["Location"])
query |= {"code_challenge": challenge.decode(), "code_challenge_method": "S256"}
target = f"{authorize}?{urllib.parse.urlencode(query)}"


def start():
    status, headers, body = call(target)
    check(
        "Freigabe gestartet", status == 302 and headers["Location"].startswith("/.idp/auth/"), body
    )
    return headers["Location"]


def approve(consent):
    location = call(consent, {}, form=True)[1]["Location"]
    check("Code nur an registrierte URL", location.startswith(CALLBACK), location)
    return urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)["code"][0]


def redeem(code, verifier):
    grant = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": CALLBACK,
        "client_id": client,
        "code_verifier": verifier,
    }
    return call(server["token_endpoint"], grant, form=True)


consent = start()
_, headers, _ = call(consent)
check("Freigabe verlangt Login", headers["Location"].startswith("/.auth/login"), consent)
status, _, _ = call("/.auth/login", {"password": "falsch"}, form=True)
check("falsches Passwort abgelehnt", status == 400, status)
_, headers, _ = call(consent, {}, form=True)
check("nach falschem Passwort weiter gesperrt", headers["Location"].startswith("/.auth/login"))
status, headers, _ = call("/.auth/login", {"password": PASSWORD, "rd": consent}, form=True)
check("Login", status == 302 and headers["Location"] == consent, headers["Location"])
check("Freigabeseite zeigt Ziel", CALLBACK in call(consent)[2])

status, _, body = redeem(approve(consent), "x" * 64)
check("falscher PKCE-Verifier abgelehnt", status >= 400, body)
code = approve(start())
status, _, body = redeem(code, verifier)
check("Token erhalten", status == 200, body)
tokens = json.loads(body)
token = tokens["access_token"]
cookies.clear()

status, _, body = mcp(token, "tools/list")
check("Tools über OAuth erreichbar", status == 200 and "get_transcript" in body, (status, body))
status, _, body = mcp(
    token, "tools/call", {"name": "get_transcript", "arguments": {"url": "http://10.0.0.1/"}}
)
check("fremde URL abgelehnt", "invalid_url" in body, body)
head, payload, signature = token.split(".")
flipped = ("A" if signature[0] != "A" else "B") + signature[1:]
check("manipuliertes Token 401", mcp(f"{head}.{payload}.{flipped}", "tools/list")[0] == 401)

renew = {
    "grant_type": "refresh_token",
    "refresh_token": tokens["refresh_token"],
    "client_id": client,
}
status, _, body = call(server["token_endpoint"], renew, form=True)
check("Token-Erneuerung", status == 200, body)
check("Refresh-Token rotiert", json.loads(body)["refresh_token"] != tokens["refresh_token"])
check("Code nur einmal gültig", redeem(code, verifier)[0] >= 400)
print("OAuth-Ablauf vollständig")
