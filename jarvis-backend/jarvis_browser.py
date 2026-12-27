"""Atlas in a web browser: an iPad, a tablet, any computer without the app.

The page a browser opens is the desktop's own HUD (`jarvis_hud.html`, with
`hud-web-bridge.js`). This module is what the PC has to do so that a browser can
actually get to it (all found by running it, 2026-12-26):

  1. SIGN IN. Two ways, neither of which types the key into a chat or a note:
     scanning (the PC's "Sign in a browser": `/sign-in` proves it knows the
     code on the PC's screen, and a card on the PC must be approved), or
     pasting a key made on the PC. The server answers `/` only to a request that already carries a
     key, so a new iPad saw a "401" text page and never reached the box for
     pasting its key. A browser on the owner's own private network that has no
     key now gets a small sign-in page (one box, nothing of the owner's on it);
     pasting the key calls `POST /api/devices/web-session` and reloads.
     `/?token=<device key>` also works: it is swapped for the cookie and the
     browser is sent to a clean `/`, so the key does not stay in the address bar.

  2. MESH NAMES. The server only accepted a browser request from its own
     numbered address, so `http://mypc.nord:4719` was refused. A name ending
     `.nord` or `.ts.net` is now accepted when the request's `Origin` is exactly
     the address it was sent to (`Host`), from this PC or the mesh. A key is
     still required for every request.

  3. HTTPS, only if the owner makes a certificate. A browser lets a page use
     the microphone only over https. `py -3 jarvis_browser.py
     --make-certificate mypc.nord 100.x.y.z` makes one; the server then also
     listens with https on the next port (4720). The plain http port the apps
     use is unchanged. Without a certificate nothing here listens.

     The certificate authority made for it is limited (name constraints) to
     exactly those names and addresses, and its private key is thrown away at
     once, so installing it on an iPad cannot be used to read any other site.
     The server's own key is encrypted; its passphrase is in Windows Credential
     Manager, never in a file.

Nothing here approves anything, adds a route that reads the owner's data, or
opens a public address. Without `jarvis_devices` this module does nothing.
"""
from __future__ import annotations

import datetime
import ipaddress
import json
import os
import secrets
import socket
import ssl
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

#: The mesh name endings (Meshnet, Tailscale). Nothing on the open internet ends
#: `.nord`, and a `.ts.net` name resolves only as its owner's tailnet says.
NAME_SUFFIXES = (".nord", ".ts.net")

#: Where the public certificate is downloaded from, for the iPad to install.
CERT_ROUTE = "/atlas-certificate.crt"

#: Credential Manager entry for the server key's passphrase.
PASSPHRASE_TARGET = "Atlas/browser-https-key"
PASSPHRASE_ENV = "JARVIS_BROWSER_TLS_PASSPHRASE"

#: The Home Screen's name and icons. A browser asks for them WITHOUT the sign-in,
#: and they are the same for everyone, so a device on the mesh may have them.
HOME_SCREEN_FILES = {
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/apple-touch-icon.png": ("jarvis-180.png", "image/png"),
    "/icons/jarvis-180.png": ("jarvis-180.png", "image/png"),
    "/icons/jarvis-192.png": ("jarvis-192.png", "image/png"),
    "/icons/jarvis-512.png": ("jarvis-512.png", "image/png"),
}

#: iOS refuses a certificate from a user-installed authority that lasts longer
#: than 825 days.
CERT_DAYS = 800

#: How many mesh names are remembered.
MAX_NAMES = 10

_NAMES_LOCK = threading.Lock()


# ---------------------------------------------------------------- where files go

def _config_dir() -> Path:
    fw = sys.modules.get("jarvis_framework")
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def tls_dir() -> Path:
    return _config_dir() / "browser-https"


def _names_file() -> Path:
    return tls_dir() / "names.json"


# ---------------------------------------------------------------- mesh origins

def _host_name(host_header: str) -> str:
    """`MyPC.nord:4719` -> `mypc.nord`. "" when it is not a plain name:port."""
    text = str(host_header or "").strip().lower()
    if not text or any(c in text for c in "/\\@?#%[] \t"):
        return ""
    name, sep, port = text.partition(":")
    if sep and not port.isdigit():
        return ""
    return name.rstrip(".")


def mesh_name_origin(origin: str, host_header: str, *, https: bool) -> str:
    """The origin to accept, or "". Only when `Origin` is exactly the scheme and
    address the request was sent to, and that address is a mesh name."""
    origin = str(origin or "").strip().rstrip("/").lower()
    host = str(host_header or "").strip().lower()
    name = _host_name(host)
    if not name.endswith(NAME_SUFFIXES):
        return ""
    want = ("https://" if https else "http://") + host
    return want if origin == want else ""


def _is_mesh_origin(origin: str) -> bool:
    try:
        return (urlsplit(origin).hostname or "").endswith(NAME_SUFFIXES)
    except ValueError:
        return False


def _add_origins(*origins: str) -> None:
    """Add to `JARVIS_HUD_ORIGINS`, which the server reads on every request.
    The mesh names learned here are capped at MAX_NAMES, newest kept, so the
    list cannot grow without end (2026-12-26 security review); origins set by
    hand that are not mesh names are always kept."""
    with _NAMES_LOCK:
        have = [o for o in os.environ.get("JARVIS_HUD_ORIGINS", "").split(",") if o.strip()]
        for origin in origins:
            if origin and origin not in have:
                have.append(origin)
        mesh = [o for o in have if _is_mesh_origin(o)]
        drop = set(mesh[:-MAX_NAMES]) if len(mesh) > MAX_NAMES else set()
        os.environ["JARVIS_HUD_ORIGINS"] = ",".join(o for o in have if o not in drop)


def _saved_origins() -> list:
    try:
        got = json.loads(_names_file().read_text(encoding="utf-8"))
        return [o for o in got if isinstance(o, str)
                and urlsplit(o).hostname and urlsplit(o).hostname.endswith(NAME_SUFFIXES)
                ][-MAX_NAMES:]
    except Exception:
        return []


def _remember_origin(origin: str) -> None:
    """Keep a mesh name across restarts, so a signed-in iPad's first tap after
    one is not refused."""
    if origin in os.environ.get("JARVIS_HUD_ORIGINS", "").split(","):
        return
    _add_origins(origin)
    try:
        with _NAMES_LOCK:
            saved = [o for o in _saved_origins() if o != origin] + [origin]
            tls_dir().mkdir(parents=True, exist_ok=True)
            _names_file().write_text(json.dumps(saved[-MAX_NAMES:]), encoding="utf-8")
    except OSError:
        pass                        # remembered for this run only


# ------------------------------------------------------------------ certificate

def _crypto():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    return x509, hashes, serialization, ec, NameOID, ExtendedKeyUsageOID


def check_hosts(hosts) -> tuple:
    """(names, addresses) from what the owner typed, or ValueError in words.
    Only mesh names and mesh addresses: this certificate is for no other use."""
    names, addresses = [], []
    for raw in hosts:
        text = str(raw or "").strip().lower().rstrip(".")
        if not text:
            continue
        try:
            ip = ipaddress.ip_address(text)
        except ValueError:
            if _host_name(text) == text and text.endswith(NAME_SUFFIXES):
                names.append(text)
                continue
            raise ValueError(f"'{raw}' is not a name ending .nord or .ts.net, "
                             "or a 100.x.y.z address. Leave off http:// and the port.")
        if ip.version == 4 and ip in ipaddress.ip_network("100.64.0.0/10"):
            addresses.append(ip)
            continue
        raise ValueError(f"{raw} is not a Meshnet or Tailscale address (they start 100.).")
    if not names and not addresses:
        raise ValueError("Give your PC's mesh name (ending .nord or .ts.net) "
                         "and its 100.x.y.z address.")
    return names, addresses


def make_certificate(hosts, *, store=None, now=None) -> Path:
    """Make the authority and the server certificate for `hosts`. Returns the
    public certificate the iPad installs. Raises in words; writes nothing
    unless the passphrase could be kept."""
    names, addresses = check_hosts(hosts)
    import jarvis_token_store
    x509, hashes, serialization, ec, NameOID, EKU = _crypto()
    passphrase = secrets.token_urlsafe(32)
    jarvis_token_store.store_secret(PASSPHRASE_TARGET, passphrase, store=store)

    now = now or datetime.datetime.now(datetime.timezone.utc)
    start, end = now - datetime.timedelta(days=1), now + datetime.timedelta(days=CERT_DAYS)
    shown = (names + [str(a) for a in addresses])[0]

    ca_key = ec.generate_private_key(ec.SECP256R1())      # never written anywhere
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"Atlas on {shown}"[:64])])
    # Both kinds of name are always listed: a kind with no entry is unlimited.
    allowed = [x509.DNSName(n) for n in names] + [x509.DNSName("localhost")]
    allowed += [x509.IPAddress(ipaddress.ip_network(f"{a}/32")) for a in addresses]
    allowed += [x509.IPAddress(ipaddress.ip_network("127.0.0.1/32")),
                x509.IPAddress(ipaddress.ip_network("::1/128"))]

    def usage(**on):
        base = dict(digital_signature=False, content_commitment=False,
                    key_encipherment=False, data_encipherment=False, key_agreement=False,
                    key_cert_sign=False, crl_sign=False, encipher_only=False,
                    decipher_only=False)
        base.update(on)
        return x509.KeyUsage(**base)

    ca = (x509.CertificateBuilder()
          .subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number())
          .not_valid_before(start).not_valid_after(end)
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(usage(key_cert_sign=True), critical=True)
          .add_extension(x509.NameConstraints(allowed, None), critical=True)
          .add_extension(x509.ExtendedKeyUsage([EKU.SERVER_AUTH]), critical=False)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()),
                         critical=False)
          .sign(ca_key, hashes.SHA256()))

    key = ec.generate_private_key(ec.SECP256R1())
    san = [x509.DNSName(n) for n in names] + [x509.IPAddress(a) for a in addresses]
    leaf = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, shown[:64])]))
            .issuer_name(ca_name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(start).not_valid_after(end)
            .add_extension(x509.SubjectAlternativeName(san), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(usage(digital_signature=True), critical=True)
            .add_extension(x509.ExtendedKeyUsage([EKU.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(
                ca_key.public_key()), critical=False)
            .sign(ca_key, hashes.SHA256()))

    folder = tls_dir()
    folder.mkdir(parents=True, exist_ok=True)
    pem = serialization.Encoding.PEM
    (folder / "ca.crt").write_bytes(ca.public_bytes(pem))
    (folder / "server.crt").write_bytes(leaf.public_bytes(pem) + ca.public_bytes(pem))
    (folder / "server.key").write_bytes(key.private_bytes(
        pem, serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(passphrase.encode())))
    try:
        os.chmod(folder / "server.key", 0o600)
    except OSError:
        pass
    for name in names:
        _remember_origin_for_next_start(name)
    return folder / "ca.crt"


def _remember_origin_for_next_start(name: str) -> None:
    port = _main_port()
    for origin in (f"http://{name}:{port}", f"https://{name}:{port + 1}"):
        _remember_origin(origin)


def _main_port() -> int:
    try:
        return int(os.environ.get("JARVIS_HUD_PORT", "4719"))
    except ValueError:
        return 4719


def remove_certificate() -> bool:
    gone = False
    for name in ("ca.crt", "server.crt", "server.key"):
        try:
            (tls_dir() / name).unlink()
            gone = True
        except FileNotFoundError:
            pass
    return gone


def have_certificate() -> bool:
    return all((tls_dir() / n).is_file() for n in ("ca.crt", "server.crt", "server.key"))


def _ssl_context(store=None) -> ssl.SSLContext:
    import jarvis_token_store
    passphrase = jarvis_token_store.resolve_secret(PASSPHRASE_ENV, PASSPHRASE_TARGET,
                                                   store=store)
    if not passphrase:
        raise RuntimeError("the certificate's passphrase is not in Credential Manager")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(tls_dir() / "server.crt", tls_dir() / "server.key",
                            password=passphrase)
    return context


class _HttpsServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, context):
        self._context = context
        super().__init__(address, handler)

    def get_request(self):
        sock, peer = self.socket.accept()
        # The handshake happens on the first read, in the request's own thread,
        # so one slow browser cannot stop the others from connecting.
        return self._context.wrap_socket(sock, server_side=True,
                                         do_handshake_on_connect=False), peer

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ssl.SSLError, ConnectionError, TimeoutError)):
            return                  # a browser that has not installed the certificate
        super().handle_error(request, client_address)


def _serve_https(handler_cls, bind: str, port: int, context) -> None:
    # Wait until the plain server is listening: by then every module has
    # installed its routes on `handler_cls`.
    for _ in range(600):
        try:
            socket.create_connection((bind, port), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.2)
    else:
        return
    try:
        server = _HttpsServer((bind, port + 1), handler_cls, context)
    except OSError as exc:
        print(f"  https      NOT ON - port {port + 1} could not be opened ({exc})")
        return
    server.serve_forever()


# ------------------------------------------------------------------ sign-in page

# What the sign-in page says for each reason the server gives for refusing a key.
_REFUSALS = {
    "device_removed": "That key was removed on your PC. Make a new one there.",
    "shared_retired": "The old shared key was retired on your PC. Make this device its own key.",
    "shared_first_pair_only": "Your PC only accepts this device's own key, not the old shared one.",
    "off_network": "Open this page over NordVPN Meshnet or Tailscale.",
}


def signin_page(nonce: str, *, cert_offered: bool) -> str:
    cert = ""
    if cert_offered:
        cert = (f'<p class="s">To talk to Atlas with your voice, first install '
                f'<a href="{CERT_ROUTE}">the certificate</a>, then open the https address.</p>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in to Atlas</title>
<style nonce="{nonce}">
body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
background:#04070c;color:#e6edf5;font:16px/1.5 system-ui,sans-serif;padding:16px;box-sizing:border-box}}
main{{width:100%;max-width:520px;background:#0c141e;border:1px solid #3a5264;border-radius:12px;padding:20px}}
h1{{margin:0 0 8px;font-size:20px}} p{{margin:0 0 12px;color:#b9c6d4}} .s{{font-size:13px;color:#8ea1b4}}
input,button{{box-sizing:border-box;width:100%;font:inherit;border-radius:8px;padding:12px;margin:0 0 12px}}
input{{background:#04070c;color:#e6edf5;border:1px solid #3a5264}}
button{{background:#12323c;color:#e6edf5;border:1px solid #2ee6e6}}
#e{{color:#ffb38a;min-height:1.5em}} a{{color:#2ee6e6}}
</style></head><body><main>
<h1>Sign in to Atlas</h1>
<p>Paste this device's key. It is asked for once; after that the browser keeps a sign-in for 30 days.</p>
<input id="k" type="password" autocomplete="off" autocapitalize="off" spellcheck="false"
 aria-label="This device's key" placeholder="jdk1.…">
<button id="go" type="button">Sign in</button>
<p id="e" role="alert"></p>
<p class="s">Rather not type a key? <a href="{SIGNIN_PATH}">Sign in by scanning a code</a>.</p>
<p class="s">No key yet? On your PC: Settings, Devices, Make a key (choose tablet for an iPad).
Never send a key in a chat or a note.</p>
<p class="s">On an iPad, add this page to the Home Screen first (Share, Add to Home Screen) and
sign in there.</p>
{cert}
</main><script nonce="{nonce}">
(function(){{
var k=document.getElementById("k"),e=document.getElementById("e"),go=document.getElementById("go");
var words={json.dumps(_REFUSALS)};
function submit(){{
  var key=k.value.trim(); if(!key){{e.textContent="Paste the key first.";return;}}
  go.disabled=true; e.textContent="";
  fetch("/api/devices/web-session",{{method:"POST",credentials:"same-origin",cache:"no-store",
    headers:{{"X-Jarvis-Client":"hud","X-Jarvis-Token":key}}}}).then(function(r){{
    return r.json().catch(function(){{return {{}};}}).then(function(b){{
      if(r.ok){{k.value="";location.replace("/");return;}}
      go.disabled=false;
      e.textContent=words[b.reason||b.key]||"Your PC did not accept that key. Check you pasted all of it.";
    }});
  }}).catch(function(){{go.disabled=false;e.textContent="Could not reach your PC. Is Meshnet on?";}});
}}
go.addEventListener("click",submit);
k.addEventListener("keydown",function(ev){{if(ev.key==="Enter")submit();}});
}})();
</script></body></html>"""


# ----------------------------------------------------------- sign in by scanning

#: The page "Sign in a browser"'s QR code opens (jarvis_devices.BROWSER_PATH).
SIGNIN_PATH = "/sign-in"

#: The page's own style, the same look as the key sign-in page.
_STYLE = """
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
background:#04070c;color:#e6edf5;font:16px/1.5 system-ui,sans-serif;padding:16px;box-sizing:border-box}
main{width:100%;max-width:520px;background:#0c141e;border:1px solid #3a5264;border-radius:12px;padding:20px}
h1{margin:0 0 8px;font-size:20px} p{margin:0 0 12px;color:#b9c6d4} .s{font-size:13px;color:#8ea1b4}
input,button{box-sizing:border-box;width:100%;font:inherit;border-radius:8px;padding:12px;margin:0 0 12px}
input{background:#04070c;color:#e6edf5;border:1px solid #3a5264}
button{background:#12323c;color:#e6edf5;border:1px solid #2ee6e6}
#w{font-size:22px;color:#e6edf5;text-align:center} #e{color:#ffb38a;min-height:1.5em} a{color:#2ee6e6}
[hidden]{display:none}
"""

#: The sums, in the page's own script. A browser only lends its built-in ones
#: (crypto.subtle) to an https page, and this one must work before any
#: certificate is made, so it carries SHA-256 itself. test_browser_signin.py
#: runs it against Python's.
SHA256_JS = """
var K=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
function sha256(data){
  var h=[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
  var len=data.length, total=((len+8>>6)+1)<<6, m=new Uint8Array(total), w=new Array(64), i, o;
  m.set(data); m[len]=0x80;
  var bits=len*8;
  for(i=0;i<8;i++){m[total-1-i]=Math.floor(bits/Math.pow(2,8*i))&255;}
  function r(x,n){return (x>>>n)|(x<<(32-n));}
  for(o=0;o<total;o+=64){
    for(i=0;i<16;i++){w[i]=((m[o+4*i]<<24)|(m[o+4*i+1]<<16)|(m[o+4*i+2]<<8)|m[o+4*i+3])|0;}
    for(i=16;i<64;i++){
      var s0=r(w[i-15],7)^r(w[i-15],18)^(w[i-15]>>>3), s1=r(w[i-2],17)^r(w[i-2],19)^(w[i-2]>>>10);
      w[i]=(w[i-16]+s0+w[i-7]+s1)|0;
    }
    var a=h[0],b=h[1],c=h[2],d=h[3],e=h[4],f=h[5],g=h[6],z=h[7];
    for(i=0;i<64;i++){
      var t1=(z+(r(e,6)^r(e,11)^r(e,25))+((e&f)^(~e&g))+K[i]+w[i])|0;
      var t2=((r(a,2)^r(a,13)^r(a,22))+((a&b)^(a&c)^(b&c)))|0;
      z=g;g=f;f=e;e=(d+t1)|0;d=c;c=b;b=a;a=(t1+t2)|0;
    }
    h=[(h[0]+a)|0,(h[1]+b)|0,(h[2]+c)|0,(h[3]+d)|0,(h[4]+e)|0,(h[5]+f)|0,(h[6]+g)|0,(h[7]+z)|0];
  }
  var out=new Uint8Array(32);
  for(i=0;i<8;i++){out[4*i]=h[i]>>>24;out[4*i+1]=(h[i]>>>16)&255;out[4*i+2]=(h[i]>>>8)&255;out[4*i+3]=h[i]&255;}
  return out;
}
function hmac(key,msg){
  if(key.length>64){key=sha256(key);}
  var i, inner=new Uint8Array(64+msg.length), outer=new Uint8Array(96);
  for(i=0;i<64;i++){inner[i]=(key[i]||0)^0x36;outer[i]=(key[i]||0)^0x5c;}
  inner.set(msg,64); outer.set(sha256(inner),64);
  return sha256(outer);
}
function utf8(s){return new TextEncoder().encode(s);}
function join(parts){
  var bytes=parts.map(function(p){return typeof p==="string"?utf8(p):p;});
  var n=bytes.length-1; bytes.forEach(function(b){n+=b.length;});
  var out=new Uint8Array(n), at=0;
  bytes.forEach(function(b,i){out.set(b,at);at+=b.length;if(i<bytes.length-1){out[at++]=0;}});
  return out;
}
function b64u(b){
  var s="",i; for(i=0;i<b.length;i++){s+=String.fromCharCode(b[i]);}
  return btoa(s).replace(/\\+/g,"-").replace(/\\//g,"_").replace(/=+$/,"");
}
function unb64u(t){
  var s=atob(t.replace(/-/g,"+").replace(/_/g,"/")), out=new Uint8Array(s.length), i;
  for(i=0;i<s.length;i++){out[i]=s.charCodeAt(i);}
  return out;
}
function normaliseCode(text){
  var t=String(text).toUpperCase().replace(/[ -]/g,"").replace(/O/g,"0").replace(/[IL]/g,"1");
  return /^[0-9A-HJKMNP-TV-Z]{8}$/.test(t)?t:null;
}
function codeKey(code){return sha256(join(["jarvis-pair-code-v1",code]));}
function transcript(method,ref,nonce,name){return join(["jarvis-pair-v1",method,ref,nonce,name]);}
function claimProof(k,t){return b64u(hmac(k,join(["claim",t])));}
function pcProof(k,t,pcNonce){return b64u(hmac(k,join(["pc",t,pcNonce])));}
function wordNumbers(k,t,pcNonce){
  var d=hmac(k,join(["words",t,pcNonce])), out=[], i;
  for(i=0;i<4;i++){out.push((d[2*i]*256+d[2*i+1])%1296);}
  return out;
}
function collectProof(k,pairId,nonce){return b64u(hmac(k,join(["collect",pairId,nonce])));}
"""

_SIGNIN_JS = """
var $=function(id){return document.getElementById(id);};
var note=$("n"), err=$("e"), wordsBox=$("w"), form=$("f"), box=$("c"), go=$("go");
var link=/^#1\\.([0-9a-f]{16})\\.([A-Za-z0-9_-]{22})$/.exec(location.hash||"");
// The secret leaves the address bar (and history) at once.
if(location.hash){history.replaceState(null,"",location.pathname);}
function device(){
  var ua=navigator.userAgent, touch=(navigator.maxTouchPoints||0)>1;
  if(/iPad/.test(ua)||(/Macintosh/.test(ua)&&touch)){return ["iPad","tablet"];}
  if(/iPhone/.test(ua)){return ["iPhone","phone"];}
  if(/Android/.test(ua)){return ["Android browser",/Mobile/.test(ua)?"phone":"tablet"];}
  if(/Windows/.test(ua)){return ["Windows browser","laptop"];}
  if(/Macintosh/.test(ua)){return ["Mac browser","laptop"];}
  return ["Web browser","laptop"];
}
function deviceName(){
  var n=device()[0];
  return navigator.standalone?n+" home screen":n;
}
function stop(text){
  wordsBox.hidden=true; note.textContent=""; err.textContent=text; form.hidden=false; go.disabled=false;
}
function send(path,body){
  return fetch(path,{method:"POST",credentials:"same-origin",cache:"no-store",
    headers:{"X-Jarvis-Client":"hud","Content-Type":"application/json"},body:JSON.stringify(body)})
    .then(function(r){return r.json().catch(function(){return {};}).then(function(b){return [r.status,b];});});
}
var SAID={not_mesh:"Open this page over NordVPN Meshnet or Tailscale, from another device than the PC.",
  gone:"This code no longer works. On your PC, press Sign in a browser again.",
  card:"Your PC could not show the approval card. Try again.",
  wrong_proof:"That code is not right. Check it, or press Sign in a browser again on your PC.",
  claimed:"Another device already used this code. On your PC, deny the card, then start again."};
function wait(k,pairId,nonce,misses){
  setTimeout(function(){
    send("/api/pair/collect",{pair_id:pairId,proof:collectProof(k,pairId,nonce)}).then(function(a){
      var status=a[0], body=a[1];
      if(status===202){wait(k,pairId,nonce,0);return;}
      if(status===200){wordsBox.hidden=true;note.textContent="Signed in.";location.replace("/");return;}
      if(status===503&&body.state==="approved"){wait(k,pairId,nonce,misses+1);return;}
      stop(body.state==="denied"?"You said no on your PC. Nothing was signed in.":
        "The sign-in ran out of time or was cancelled. On your PC, press Sign in a browser again.");
    }).catch(function(){
      if(misses<30){wait(k,pairId,nonce,misses+1);}
      else{stop("Could not reach your PC. Is Meshnet on?");}
    });
  },2000);
}
function claim(method,k,pairId){
  var random=new Uint8Array(16); crypto.getRandomValues(random);
  var nonce=b64u(random), name=deviceName(), kind=device()[1];
  var t=transcript(method,method==="qr"?pairId:"-",nonce,name);
  var body={method:method,client:"browser",phone_nonce:nonce,name:name,kind:kind,proof:claimProof(k,t)};
  if(method==="qr"){body.pair_id=pairId;}
  form.hidden=true; err.textContent=""; note.textContent="Asking your PC\\u2026";
  send("/api/pair/claim",body).then(function(a){
    var status=a[0], got=a[1];
    if(status!==202){stop(SAID[got.claimed?"claimed":got.reason]||"Your PC did not accept that. Start again on the PC.");return;}
    if(got.pc_proof!==pcProof(k,t,got.pc_nonce)){stop("That did not come from your PC. Do not approve the card.");return;}
    var mine=wordNumbers(k,t,got.pc_nonce).map(function(i){return WORDS[i];});
    wordsBox.textContent=mine.join(" \\u00b7 "); wordsBox.hidden=false;
    note.textContent="On your PC, check the card shows these same four words, then approve it.";
    wait(k,got.pair_id,nonce,0);
  }).catch(function(){stop("Could not reach your PC. Is Meshnet on?");});
}
go.addEventListener("click",function(){
  var code=normaliseCode(box.value);
  if(!code){err.textContent="The code is 8 letters and numbers, like K7QM-4TXD.";return;}
  go.disabled=true; box.value=""; claim("code",codeKey(code),null);
});
box.addEventListener("keydown",function(ev){if(ev.key==="Enter"){go.click();}});
if(link){claim("qr",unb64u(link[2]),link[1]);}else{form.hidden=false;}
"""


def scan_page(nonce: str, words: str) -> str:
    """The page the QR code opens. `words` is the pairing word list, so the
    browser works the four words out itself, as the phone does."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in to Atlas</title>
<style nonce="{nonce}">{_STYLE}</style></head><body><main>
<h1>Sign in to Atlas</h1>
<p id="n" role="status" aria-live="polite"></p>
<p id="w" hidden></p>
<div id="f" hidden>
<p>On your PC: Settings, Devices, <b>Sign in a browser</b>. Scan the QR code with this device's
camera, or type the code shown under it here.</p>
<input id="c" type="text" autocomplete="off" autocapitalize="characters" spellcheck="false"
 aria-label="The code on your PC" placeholder="K7QM-4TXD">
<button id="go" type="button">Sign in</button>
<p class="s"><a href="/">Paste a device key instead</a></p>
</div>
<p id="e" role="alert"></p>
<noscript><p>This page needs JavaScript.</p></noscript>
</main><script nonce="{nonce}">
(function(){{
"use strict";
var WORDS={json.dumps(words.split())};
{SHA256_JS}
{_SIGNIN_JS}
}})();
</script></body></html>"""


# ---------------------------------------------------------------------- routes

def _page_headers(nonce: str) -> list:
    """A sign-in page may run only its own script and talk only to this PC."""
    return [("Referrer-Policy", "no-referrer"),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy",
             f"default-src 'none'; script-src 'nonce-{nonce}'; "
             f"style-src 'nonce-{nonce}'; connect-src 'self'; "
             "frame-ancestors 'none'; base-uri 'none'")]


def install(handler_cls, *, devices, token_ok, server=None) -> str:
    """Wrap `do_GET`/`do_POST`, and start https when there is a certificate.
    `devices` is jarvis_devices and `token_ok` its wrapped key check. `server`
    is jarvis_hud (the running program), for where it listens. Returns a banner
    line."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_browser", False):
        return ""
    server = server if server is not None else sys.modules.get("__main__")
    _add_origins(*_saved_origins())

    def _near(self) -> bool:
        peer, local = devices._peer_local(self)
        return devices.from_this_pc(peer, local) or devices.mesh_peer(peer, local) == "mesh"

    def _signed_in(self) -> bool:
        """True only when this request carries a real device key (header,
        cookie or the one-time query). A plain look at the key, with no
        side effects, so the server's own key check still counts each try
        once; a peer the key check has blocked learns nothing."""
        try:
            if devices._bucket_blocked(self):
                return False
            key = devices._presented_key(self)
            return (key.startswith(devices.KEY_PREFIX)
                    and devices.check_device_key(key)[0] is not None)
        except Exception:
            return False

    def _learn(self) -> None:
        """Remember the mesh name a browser used, so its origin is accepted.
        Only for a request that already holds a real device key (2026-12-26
        security review): before, any mesh peer could add a name with no key
        at all, and the list had no limit."""
        try:
            origin = mesh_name_origin(self.headers.get("Origin"), self.headers.get("Host"),
                                      https=devices._is_https(self))
            if origin and _near(self) and _signed_in(self):
                _remember_origin(origin)
        except Exception:
            pass                    # the origin check then answers as before

    def _browser_get(self) -> bool:
        """True when this module has answered the request."""
        parts = urlsplit(str(getattr(self, "path", "") or ""))
        path = parts.path
        if path == CERT_ROUTE:
            if not (_near(self) and have_certificate()):
                return False
            self._send(200, (tls_dir() / "ca.crt").read_text(encoding="ascii"),
                       "application/x-x509-ca-cert")
            return True
        if path in HOME_SCREEN_FILES and _near(self):
            name, ctype = HOME_SCREEN_FILES[path]
            found = Path(__file__).resolve().parent / name
            if not found.is_file():
                return False
            self._send(200, found.read_bytes(), ctype,
                       extra_headers=[("X-Content-Type-Options", "nosniff")])
            return True
        if path == SIGNIN_PATH and _near(self):
            nonce = secrets.token_urlsafe(16)
            self._send(200, scan_page(nonce, " ".join(devices.WORDS)),
                       "text/html; charset=utf-8", extra_headers=_page_headers(nonce))
            return True
        if path not in ("/", "/index.html") or not _near(self):
            return False
        if token_ok(self):
            key = (parse_qs(parts.query).get("token") or [""])[0].strip()
            if not key.startswith(devices.KEY_PREFIX) or devices.check_device_key(key)[0] is None:
                return False
            # Swap a key in the address bar for the cookie, then a clean "/".
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie",
                             devices.session_cookie(key, secure=devices._is_https(self)))
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            self._headers_sent = True
            return True
        nonce = secrets.token_urlsafe(16)
        self._send(401, signin_page(nonce, cert_offered=have_certificate()),
                   "text/html; charset=utf-8", extra_headers=_page_headers(nonce))
        return True

    def do_GET(self):
        _learn(self)
        try:
            if _browser_get(self):
                return None
        except (ConnectionError, ssl.SSLError):
            return None
        except Exception:
            pass                    # the server's own answer, as before
        return get0(self)

    def do_POST(self):
        _learn(self)
        return post0(self)

    do_GET._jarvis_browser = True
    do_GET._jarvis_devices = True
    do_POST._jarvis_browser = True
    do_POST._jarvis_devices = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST

    if not have_certificate():
        return ""
    try:
        bind = server._bind_address()
        port = int(server.HUD_PORT)
        context = _ssl_context()
    except Exception as exc:
        return (f"  https      NOT ON ({exc}). Make the certificate again: "
                "py -3 jarvis_browser.py --make-certificate <name> <address>")
    _add_origins(*(f"https://{h}:{port + 1}" for h in (bind, "localhost", "127.0.0.1")))
    threading.Thread(target=_serve_https, args=(handler_cls, bind, port, context),
                     name="hud-https", daemon=True).start()
    return f"  https      {bind}:{port + 1} - for a browser's microphone (your certificate)"


# ------------------------------------------------------------------ at the PC

USAGE = """Atlas over https, for a browser that wants to use its microphone.

  py -3 jarvis_browser.py --make-certificate mypc.nord 100.64.0.5
  py -3 jarvis_browser.py --remove-certificate

Use your PC's own mesh name and address (the NordVPN app shows both). Restart
Atlas afterwards."""


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--remove-certificate"]:
        print("Removed. Restart Atlas." if remove_certificate()
              else "There was no certificate.")
        return 0
    if args[:1] != ["--make-certificate"] or len(args) < 2:
        print(USAGE)
        return 2
    try:
        names, addresses = check_hosts(args[1:])
        make_certificate(args[1:])
    except ImportError:
        print("The cryptography package is not installed: py -3 -m pip install cryptography")
        return 1
    except Exception as exc:
        print(f"No certificate was made. {exc}")
        return 1
    port = _main_port()
    shown = (names + [str(a) for a in addresses])[0]
    print(f"Made. Restart Atlas, then on the iPad:\n"
          f"  1. Open http://{shown}:{port}{CERT_ROUTE} in Safari and allow the download.\n"
          f"  2. Settings, General, VPN & Device Management: install the profile.\n"
          f"  3. Settings, General, About, Certificate Trust Settings: turn it on.\n"
          f"  4. Open https://{shown}:{port + 1}\n"
          f"It lasts {CERT_DAYS} days. It can only be used for: "
          f"{', '.join(names + [str(a) for a in addresses])}.\n"
          "Windows may ask to allow the new port: allow it on private networks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
