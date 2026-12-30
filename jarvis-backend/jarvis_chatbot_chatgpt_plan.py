"""jarvis_chatbot_chatgpt_plan.py - the chatbot driver talks to OpenAI's models
on the owner's own ChatGPT Plus or Pro plan, through OpenAI's official
"Sign in with ChatGPT" for open-source apps that run on the owner's machine.

NEW MODULE, shipped whole (2026-12-26, one of the "more official routes" the
owner chose). This is a route OpenAI offers, not a way around anything: no
browser is driven, no ChatGPT web page is read, and the plan's own limits
apply. NOT yet tried against the real service.

WHAT WAS READ, AND WHERE (developers.openai.com/siwc, 2026-12-26)
  * First sign-in registers this app: the authorization request names
    client_id=dynamic_agent_client, agent_name_hint and a stable random
    ext_agent_host_id; the callback hands back the client id to keep.
  * Authorize: https://auth.openai.com/api/accounts/authorize, PKCE (S256),
    state and nonce, a loopback redirect http://127.0.0.1:<port>/auth/callback.
  * Token and refresh: POST https://auth.openai.com/api/accounts/oauth/token,
    form-encoded, no client secret. Access tokens last an hour; every refresh
    returns a new refresh token, which must be kept.
  * Inference: POST https://api.openai.com/v1/responses with store=false and
    stream=true; models from GET https://api.openai.com/v1/models.
  * Plan usage gives no access to the owner's ChatGPT history or memory.

WHAT IS KEPT, AND WHERE (rule 3)
  One Windows Credential Manager entry: the client id, the refresh token, the
  account's opaque id and this PC's random host id. Access tokens live in
  memory only. Nothing is logged, and nothing is written to a file.

WHAT IS SENT
  Exactly the messages the driver hands to send() - each already passed
  jarvis_chatbot.last_check() - plus this conversation's earlier ones. No
  system message, no tools. Every request asks the egress gate first
  (Lockdown, offline mode and the cloud switch all stop it).

    py -3 jarvis_chatbot_chatgpt_plan.py sign-in     once, on the PC
    py -3 jarvis_chatbot_chatgpt_plan.py sign-out
    py -3 jarvis_chatbot_chatgpt_plan.py status

Standard library only. No I/O at import.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.server
import json
import os
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
from typing import Callable, Optional

import jarvis_chatbot as CB

ID = "chatgpt_plan"
NAME = "ChatGPT (your plan)"
HOST = "api.openai.com"
MODULE = "jarvis_chatbot_chatgpt_plan.py"
CALLER = "jarvis_chatbot_chatgpt_plan"

ISSUER = "https://auth.openai.com"
AUTHORIZE_URL = "https://auth.openai.com/api/accounts/authorize"
TOKEN_URL = "https://auth.openai.com/api/accounts/oauth/token"
DISCOVERY_URL = "https://auth.openai.com/.well-known/openid-configuration"
RESOURCE = "https://api.openai.com/v1"
MODELS_URL = RESOURCE + "/models"
RESPONSES_URL = RESOURCE + "/responses"
FIRST_CLIENT = "dynamic_agent_client"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
SCOPES = "openid profile email offline_access resource.invoke " + PLAN_SCOPE
CALLBACK_PATH = "/auth/callback"

TARGET = "Jarvis Backend/ChatGPT plan sign-in"
SIGN_IN_LINE = f"py -3 {MODULE} sign-in"
SIGN_IN_WAIT = 10 * 60.0
HTTP_TIMEOUT = 90.0
MAX_BODY = 2_000_000
MAX_HISTORY = 60
#: The [chatbot] line that picks a model; else the first the account lists.
MODEL_KEY = "chatgpt_plan_model"

HOW = ("through OpenAI's official Sign in with ChatGPT, using your own ChatGPT Plus or "
       "Pro plan")
CARD_NOTE = ("Each message goes to api.openai.com only and counts against your ChatGPT "
             "plan's usage. You can cap what Atlas may use each week in ChatGPT, under "
             "Settings, Usage; spending credits is off unless you turn it on there. It "
             "cannot see your ChatGPT chats or memory.")

NOT_SIGNED_IN = ("Atlas is not signed in to your ChatGPT plan yet. On the PC, run this one "
                 "line in PowerShell in Atlas's folder, and sign in when your browser "
                 "opens: " + SIGN_IN_LINE)
SIGN_IN_AGAIN = ("OpenAI no longer accepts Atlas's sign-in to your ChatGPT plan. Sign in "
                 "again on the PC: " + SIGN_IN_LINE)
NO_STORE = ("Atlas cannot read Windows Credential Manager on this computer, where the "
            "ChatGPT sign-in is kept.")
LIMIT_USED = ("Your ChatGPT plan's usage limit for this is used up, so nothing more was "
              "sent. ChatGPT's Settings, Usage page shows when it comes back.")


class PlanUnavailable(RuntimeError):
    def __init__(self, owner_words: str, reason: str = "plan"):
        super().__init__(owner_words)
        self.owner_words = owner_words
        self.reason = reason


class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise PlanUnavailable("OpenAI answered with a redirect, which Atlas never follows, "
                              "so your sign-in stays with OpenAI only.", "redirect")


#: Tests may replace this: (Request, timeout) -> (status, body bytes).
_HTTP = None


def _egress_refusal(url: str, payload) -> str:
    """The egress gate's sentence when this must not leave, else ""."""
    try:
        import jarvis_egress_gate as gate
        decision = gate.check_egress(CALLER, url, payload, "chatbot", plan_usage=CALLER)
    except Exception:
        return ("Nothing was sent: Atlas could not check whether this may leave this "
                "PC, so it kept it on this PC.")
    return "" if decision.allowed else decision.words


def _http(url: str, *, data: Optional[bytes] = None, headers: Optional[dict] = None,
          timeout: float = HTTP_TIMEOUT) -> tuple:
    """(status, body). Only OpenAI's two hosts, over https, after the gate."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or (parts.hostname or "") not in ("auth.openai.com", HOST):
        raise PlanUnavailable("Atlas only talks to OpenAI for your ChatGPT plan.", "pinned")
    why = _egress_refusal(url, data or b"")
    if why:
        raise PlanUnavailable(why, "egress_blocked")
    req = urllib.request.Request(url, data=data, headers=headers or {},
                                 method="POST" if data is not None else "GET")
    if _HTTP is not None:
        return _HTTP(req, timeout)
    import jarvis_local_http as LH

    def note(ok: bool) -> None:
        try:
            import jarvis_send_record as record
            record.record("ChatGPT plan", url,
                          "question" if (parts.hostname or "") == HOST else "sign_in",
                          len(data or b""), "plan", record.SENT if ok else record.FAILED)
        except Exception:
            pass

    try:
        with LH.opener_for(url, _RefuseRedirect).open(req, timeout=timeout) as resp:
            note(True)
            return resp.status, resp.read(MAX_BODY + 1)
    except urllib.error.HTTPError as exc:
        note(False)
        try:
            return exc.code, exc.read(MAX_BODY + 1)
        except OSError:
            return exc.code, b""
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        note(False)
        raise PlanUnavailable("Atlas could not reach OpenAI "
                              f"({type(exc).__name__}). Nothing more was sent.",
                              "connection") from None


def _json(body: bytes) -> dict:
    try:
        got = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


# ============================================================================
#   The kept sign-in
# ============================================================================

def _store():
    import jarvis_token_store as T
    return T.default_store(TARGET)


def read_record() -> Optional[dict]:
    """The kept sign-in, {} when there is none, None when it cannot be read."""
    import jarvis_token_store as T
    st = _store()
    if isinstance(st, T.StoreError):
        return None
    try:
        raw = st.read()
    except T.StoreError:
        return None
    if not raw:
        return {}
    got = _json(raw.encode("utf-8"))
    if not (got.get("client_id") and got.get("refresh_token") and got.get("host_id")):
        return {}
    return got


def _write_record(record: dict) -> None:
    import jarvis_token_store as T
    st = _store()
    if isinstance(st, T.StoreError):
        raise PlanUnavailable(NO_STORE, "store")
    try:
        st.write(json.dumps(record, separators=(",", ":")))
    except T.StoreError as exc:
        raise PlanUnavailable(f"The ChatGPT sign-in could not be saved: {exc}.",
                              "store") from None


def _scrub(value: str) -> None:
    try:
        import jarvis_scrub
        jarvis_scrub.register_secret(value)
    except Exception:
        pass


#: One refresh at a time: the refresh token changes on every use.
_REFRESH_LOCK = threading.Lock()
_ACCESS = {"token": "", "until": 0.0}


def _form(fields: dict) -> bytes:
    return urllib.parse.urlencode(fields).encode("ascii")


_FORM_HEADERS = {"Content-Type": "application/x-www-form-urlencoded",
                 "Accept": "application/json"}


def access_token(*, clock: Callable[[], float] = time.time) -> str:
    """A current access token, refreshed when the old one is about to end."""
    with _REFRESH_LOCK:
        if _ACCESS["token"] and clock() < _ACCESS["until"] - 60:
            return _ACCESS["token"]
        record = read_record()
        if record is None:
            raise PlanUnavailable(NO_STORE, "store")
        if not record:
            raise PlanUnavailable(NOT_SIGNED_IN, "no_sign_in")
        status, body = _http(TOKEN_URL, data=_form({
            "grant_type": "refresh_token", "client_id": record["client_id"],
            "refresh_token": record["refresh_token"], "resource": RESOURCE}),
            headers=_FORM_HEADERS)
        got = _json(body)
        token = str(got.get("access_token") or "")
        if status != 200 or not token:
            if status in (400, 401):
                raise PlanUnavailable(SIGN_IN_AGAIN, "sign_in_again")
            raise PlanUnavailable(f"OpenAI could not renew the sign-in (error {status}).",
                                  "refresh")
        _scrub(token)
        # The new refresh token is kept BEFORE the access token is used: the
        # old one is spent.
        if got.get("refresh_token"):
            _scrub(str(got["refresh_token"]))
            _write_record(dict(record, refresh_token=str(got["refresh_token"])))
        _ACCESS.update(token=token, until=clock() + float(got.get("expires_in") or 3600))
        return token


# ============================================================================
#   Signing in (on the PC, by the owner)
# ============================================================================

def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(str(text) + "=" * (-len(str(text)) % 4))


#: The DER prefix of a SHA-256 digest inside an RSA signature (PKCS#1 v1.5).
_SHA256_DER = bytes.fromhex("3031300d060960864801650304020105000420")


def rs256_ok(signed: bytes, signature: bytes, n: int, e: int) -> bool:
    """Is `signature` the RSA (RS256) signature of `signed` under (n, e)?"""
    size = (n.bit_length() + 7) // 8
    if len(signature) != size or e < 3:
        return False
    number = int.from_bytes(signature, "big")
    if number >= n:
        return False
    tail = _SHA256_DER + hashlib.sha256(signed).digest()
    want = b"\x00\x01" + b"\xff" * (size - len(tail) - 3) + b"\x00" + tail
    return hmac.compare_digest(pow(number, e, n).to_bytes(size, "big"), want)


def check_id_token(token: str, *, client_id: str, nonce: str, keys: list,
                   now: float) -> dict:
    """The ID token's claims, only when its signature, issuer, audience, expiry
    and nonce all hold. Raises PlanUnavailable otherwise."""
    bad = PlanUnavailable("OpenAI's answer did not check out, so nothing was saved.",
                          "id_token")
    try:
        head_b, body_b, sig_b = str(token).split(".")
        head = json.loads(_unb64(head_b))
        claims = json.loads(_unb64(body_b))
        signature = _unb64(sig_b)
        if head.get("alg") != "RS256":
            raise bad
        key = next(k for k in keys if k.get("kid") == head.get("kid") and k.get("kty") == "RSA")
        n = int.from_bytes(_unb64(key["n"]), "big")
        e = int.from_bytes(_unb64(key["e"]), "big")
        aud = claims.get("aud")
        if not rs256_ok(f"{head_b}.{body_b}".encode("ascii"), signature, n, e):
            raise bad
        if claims.get("iss") != ISSUER or client_id not in (aud if isinstance(aud, list)
                                                             else [aud]):
            raise bad
        if float(claims.get("exp", 0)) < now - 60 or claims.get("nonce") != nonce:
            raise bad
        if not claims.get("sub"):
            raise bad
    except PlanUnavailable:
        raise
    except Exception:
        raise bad from None
    return claims


def _signing_keys() -> list:
    status, body = _http(DISCOVERY_URL)
    uri = str(_json(body).get("jwks_uri") or "") if status == 200 else ""
    if not uri:
        raise PlanUnavailable("OpenAI's sign-in keys could not be read.", "keys")
    status, body = _http(uri)
    keys = _json(body).get("keys") if status == 200 else None
    if not isinstance(keys, list):
        raise PlanUnavailable("OpenAI's sign-in keys could not be read.", "keys")
    return keys


class _Callback(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        parts = urllib.parse.urlsplit(self.path)
        if parts.path != CALLBACK_PATH:
            self.send_response(404)
            self.end_headers()
            return
        got = dict(urllib.parse.parse_qsl(parts.query))
        if got.get("state") == self.server.state and self.server.answer is None:
            self.server.answer = got
            words = "You can close this tab and go back to Atlas."
        else:
            words = "That was not the sign-in Atlas started."
        raw = words.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):       # the address carries a code: never logged
        return


def sign_in(*, out: Callable = print, open_browser: Callable = webbrowser.open,
            wait: float = SIGN_IN_WAIT, clock: Callable[[], float] = time.time) -> int:
    """The owner's sign-in, in his own browser. Atlas never sees his password."""
    record = read_record()
    if record is None:
        out(NO_STORE)
        return 1
    host_id = record.get("host_id") or f"urn:uuid:{uuid.uuid4()}"
    client = record.get("client_id") or FIRST_CLIENT
    state, nonce, verifier = (secrets.token_urlsafe(24), secrets.token_urlsafe(24),
                              secrets.token_urlsafe(48))
    server = http.server.HTTPServer(("127.0.0.1", 0), _Callback)
    server.state, server.answer, server.timeout = state, None, 1.0
    try:
        redirect = f"http://127.0.0.1:{server.server_address[1]}{CALLBACK_PATH}"
        query = {"client_id": client, "ext_agent_host_id": host_id, "response_type": "code",
                 "redirect_uri": redirect, "scope": SCOPES, "resource": RESOURCE,
                 "state": state, "nonce": nonce, "code_challenge_method": "S256",
                 "code_challenge": _b64(hashlib.sha256(verifier.encode("ascii")).digest())}
        if client == FIRST_CLIENT:
            query["agent_name_hint"] = "Atlas"
        url = AUTHORIZE_URL + "?" + urllib.parse.urlencode(query)
        out("Your browser will open OpenAI's sign-in page. Sign in there and allow Atlas to "
            "use your plan. If nothing opens, open this address yourself:\n" + url)
        try:
            open_browser(url)
        except Exception:
            pass
        end = time.monotonic() + wait
        while server.answer is None and time.monotonic() < end:
            server.handle_request()
        answer = server.answer
    finally:
        server.server_close()
    if answer is None:
        out("No answer came back in time, so nothing was saved.")
        return 1
    if answer.get("error") or not answer.get("code"):
        out("The sign-in was not allowed, so nothing was saved.")
        return 1
    issued = str(answer.get("client_id") or "")
    if client == FIRST_CLIENT:
        if not issued:
            out("OpenAI did not finish registering Atlas, so nothing was saved.")
            return 1
        client = issued
    elif issued and issued != client:
        out("OpenAI answered for a different sign-in, so nothing was saved.")
        return 1
    try:
        status, body = _http(TOKEN_URL, data=_form({
            "grant_type": "authorization_code", "client_id": client, "code": answer["code"],
            "code_verifier": verifier, "redirect_uri": redirect, "resource": RESOURCE}),
            headers=_FORM_HEADERS)
        got = _json(body)
        if status != 200 or not got.get("refresh_token") or not got.get("access_token"):
            out(f"OpenAI did not finish the sign-in (error {status}). Run this again.")
            return 1
        if PLAN_SCOPE not in str(got.get("scope") or "").split():
            out("You signed in, but did not allow Atlas to use your ChatGPT plan, so "
                "nothing was saved. Run this again and allow it. It needs Plus or Pro.")
            return 1
        claims = check_id_token(str(got.get("id_token") or ""), client_id=client,
                                nonce=nonce, keys=_signing_keys(), now=clock())
        _scrub(str(got["refresh_token"]))
        _scrub(str(got["access_token"]))
        _write_record({"client_id": client, "host_id": host_id, "sub": str(claims["sub"]),
                       "refresh_token": str(got["refresh_token"])})
    except PlanUnavailable as exc:
        out(exc.owner_words)
        return 1
    _ACCESS.update(token=str(got["access_token"]),
                   until=clock() + float(got.get("expires_in") or 3600))
    out("Signed in. \"ChatGPT (your plan)\" is now in the chatbot list.")
    return 0


def sign_out(*, out: Callable = print) -> int:
    record = read_record()
    if not record:
        out("Atlas was not signed in." if record == {} else NO_STORE)
        return 0 if record == {} else 1
    revoked = False
    try:
        status, body = _http(DISCOVERY_URL)
        endpoint = str(_json(body).get("revocation_endpoint") or "") if status == 200 else ""
        if endpoint:
            status, _ = _http(endpoint, data=_form({
                "token": record["refresh_token"], "token_type_hint": "refresh_token",
                "client_id": record["client_id"]}), headers=_FORM_HEADERS)
            revoked = status == 200
    except PlanUnavailable:
        pass
    import jarvis_token_store as T
    try:
        _store().delete()
    except (T.StoreError, AttributeError):
        out(NO_STORE)
        return 1
    _ACCESS.update(token="", until=0.0)
    out("Signed out." if revoked else
        "Removed from this PC. OpenAI could not be told, so also disconnect Atlas in "
        "ChatGPT's settings.")
    return 0


# ============================================================================
#   The adapter
# ============================================================================

def _error_words(code: str, status: int) -> str:
    if code.startswith("subscription_sharing_usage") or status == 429:
        return LIMIT_USED
    if status in (401, 403):
        return SIGN_IN_AGAIN
    return (f"OpenAI could not answer ({code or f'error {status}'}). Nothing more was sent.")


def read_stream(body: bytes) -> str:
    """The answer from a Responses stream. Only `response.completed` is success."""
    if len(body) > MAX_BODY:
        raise PlanUnavailable("The answer was larger than Atlas reads.", "too_big")
    words, done = [], False
    for line in body.decode("utf-8", "replace").splitlines():
        if not line.startswith("data:"):
            continue
        event = _json(line[5:].strip().encode("utf-8"))
        kind = event.get("type")
        if kind == "response.output_text.delta":
            words.append(str(event.get("delta") or ""))
        elif kind == "response.completed":
            done = True
        elif kind in ("response.failed", "response.incomplete", "error"):
            err = (event.get("response") or {}).get("error") or event.get("error") or event
            code = str(err.get("code") or "") if isinstance(err, dict) else ""
            raise PlanUnavailable(_error_words(code, 0), code or "failed")
    text = "".join(words)
    if not done or not text.strip():
        raise PlanUnavailable("The answer was not completed, so it was not used.",
                              "incomplete")
    return text


def pick_model(token: str) -> str:
    want = ""
    try:
        want = str(CB._cfg().get(MODEL_KEY) or "").strip()
    except Exception:
        pass
    if want:
        return want
    status, body = _http(MODELS_URL, headers={"Authorization": "Bearer " + token})
    got = _json(body)
    rows = got.get("models") if isinstance(got.get("models"), list) else []
    for row in rows:
        if isinstance(row, dict) and row.get("visibility") == "list" and row.get("slug"):
            return str(row["slug"])
    raise PlanUnavailable(_error_words("", status) if status != 200 else
                          "OpenAI listed no model for this plan.", "models")


class PlanChatbot(CB.Adapter):
    """One conversation. send() works on a thread of its own, so Stop lands
    while a slow answer is on its way."""
    id = ID
    name = NAME
    host = HOST

    def __init__(self):
        self.model = ""
        self._history: list = []
        self._done = threading.Event()
        self._reply: Optional[str] = None
        self._error: Optional[PlanUnavailable] = None
        self._busy = False
        self._closed = False

    def open(self) -> None:
        self.model = pick_model(access_token())

    def send(self, text: str) -> None:
        if self._closed or self._busy or not self.model:
            raise PlanUnavailable("That conversation is not open.", "closed")
        self._history = (self._history + [{"role": "user", "content": str(text)}])[-MAX_HISTORY:]
        self._busy, self._reply, self._error = True, None, None
        self._done.clear()
        threading.Thread(target=self._work, args=([dict(m) for m in self._history],),
                         name="jarvis-chatgpt-plan", daemon=True).start()

    def _work(self, messages: list) -> None:
        try:
            payload = json.dumps({"model": self.model, "input": messages, "store": False,
                                  "stream": True}, ensure_ascii=False).encode("utf-8")
            status, body = _http(RESPONSES_URL, data=payload, headers={
                "Authorization": "Bearer " + access_token(),
                "Content-Type": "application/json", "Accept": "text/event-stream"})
            if status != 200:
                err = _json(body).get("error")
                code = str(err.get("code") or "") if isinstance(err, dict) else ""
                raise PlanUnavailable(_error_words(code, status), code or f"http_{status}")
            self._reply = read_stream(body)
        except PlanUnavailable as exc:
            self._error = exc
        except Exception as exc:
            self._error = PlanUnavailable(f"Talking to OpenAI failed ({type(exc).__name__}).",
                                          "failed")
        self._done.set()

    def read_reply(self, timeout: float) -> Optional[str]:
        if not self._done.wait(max(0.0, float(timeout))) or not self._busy:
            return None
        self._busy = False
        if self._error is not None:
            raise self._error
        self._history.append({"role": "assistant", "content": self._reply})
        return self._reply

    def status(self) -> CB.Status:
        return CB.Status("gone", "closed") if self._closed else CB.OK

    def close(self) -> None:
        self._closed = True
        self._history = []


def ready() -> str:
    record = read_record()
    if record is None:
        return NO_STORE
    return "" if record else NOT_SIGNED_IN


CB.register_adapter(CB.AdapterInfo(ID, NAME, HOST, PlanChatbot, built=True, kind="api",
                                   how=HOW, card_note=CARD_NOTE, ready=ready))


def main(argv: list, *, out: Callable = print) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "sign-in":
        return sign_in(out=out)
    if cmd == "sign-out":
        return sign_out(out=out)
    if cmd == "status":
        out(ready() or "Signed in to your ChatGPT plan.")
        return 0
    out(f"Your ChatGPT plan for Atlas's chatbot conversations. In Atlas's folder:\n"
        f"  py -3 {MODULE} sign-in | sign-out | status")
    return 2


if __name__ == "__main__":
    import jarvis_chatbot_chatgpt_plan as _self
    sys.exit(_self.main(sys.argv))
