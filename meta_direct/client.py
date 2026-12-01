# meta_direct/client.py - owner 1 Dec 2026: NO-BROWSER Meta AI client (text answers, image, short video) for our own logged-in
# accounts. Runs on GitHub Actions only. Session = the saved Playwright storage state in private R2 (cookies) + its user agent.
# Hard rules built in: a login page, checkpoint, security/bot check, CAPTCHA or limit message -> MetaStop is raised and the caller
# stops. Nothing here solves, skips or hides from any check; no fingerprint tricks; one account per process; no passwords.
# Never prints cookies or the access token.
import json, os, re, sys, time, uuid, base64, random, hashlib, tempfile
import requests

STOP_PAT = re.compile(r"executeChallenge|__rd_verify|checkpoint|confirm your identity|verify (that )?you('| a)re (a )?human|captcha|"
                      r"isn.t available yet in your country|AbraGeoBlocked|limit reached|reached (your|the) (daily |usage )?limit|"
                      r"too many (messages|requests)|try again later|slow down|suspicious activity", re.I)
TOKEN_RE = re.compile(r'accessToken\\?"?:\\?"?(ecto1:[A-Za-z0-9_\-]+)')

class MetaStop(Exception):
    """Meta showed a login / checkpoint / challenge / limit -> stop the whole run (never bypass)."""

# ---------------- R2 helpers ----------------
def r2():
    import boto3
    from botocore.config import Config
    return boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                        aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
def load_cfg(key, bucket="eduorbex-media"):
    S3 = r2(); return json.loads(S3.get_object(Bucket=bucket, Key=key)["Body"].read()), S3, bucket
def r2_text(S3, B, key): return S3.get_object(Bucket=B, Key=key)["Body"].read().decode("utf-8")
def put(S3, B, key, body, ct="text/plain; charset=utf-8"):
    S3.put_object(Bucket=B, Key=key, Body=body if isinstance(body, bytes) else body.encode("utf-8"), ContentType=ct)
def putj(S3, B, key, obj): put(S3, B, key, json.dumps(obj, indent=1, ensure_ascii=False, default=str), "application/json")

def mask(v):   # GitHub log masking for any secret that could ever reach a log line
    if v and len(v) >= 6 and os.environ.get("GITHUB_ACTIONS"): print("::add-mask::" + v, flush=True)

# ---------------- session ----------------
class Session:
    def __init__(self, state, ua):
        self.state = state
        self.ua = (ua or "").strip()
        self.cookies = {c["name"]: c["value"] for c in state.get("cookies", []) if c.get("domain", "").lstrip(".").endswith("meta.ai")}
        for c in state.get("cookies", []): mask(c.get("value", ""))
        self.token = ""; self._sp = None
        self.http = requests.Session()
        self.http.headers.update({"User-Agent": self.ua, "Accept-Language": "en-IN,en;q=0.9"})
        for k, v in self.cookies.items(): self.http.cookies.set(k, v, domain=".meta.ai")

    @classmethod
    def from_r2(cls, S3, B, session_key, ua_key=None):
        st = json.loads(S3.get_object(Bucket=B, Key=session_key)["Body"].read())
        ua_key = ua_key or re.sub(r"session(_\d+)?\.json$", lambda m: "ua" + (m.group(1) or "") + ".json", session_key)
        ua = json.loads(S3.get_object(Bucket=B, Key=ua_key)["Body"].read()).get("ua", "")
        return cls(st, ua)

    def cookie_values(self): return [v for v in self.cookies.values() if v and len(v) >= 6]
    def cookie_header(self): return "; ".join(f"{k}={v}" for k, v in self.cookies.items())
    def storage_state_path(self):   # for the browser recon / fallback only
        if not self._sp:
            fd, self._sp = tempfile.mkstemp(suffix=".json"); os.write(fd, json.dumps(self.state).encode()); os.close(fd); os.chmod(self._sp, 0o600)
        return self._sp

    def page_check(self):
        """Plain HTTPS GET of the home page: token + login/challenge classification. Sets self.token. Never runs page JS."""
        t = time.time(); r = {}
        try:
            resp = self.http.get("https://www.meta.ai/", headers={"Accept": "text/html,application/xhtml+xml"}, timeout=60, allow_redirects=True)
            html = resp.text; r.update(http=resp.status_code, bytes=len(html), final_path=re.sub(r"\?.*", "", resp.url).replace("https://www.meta.ai", "")[:60])
        except Exception as e:
            return {"stop": "", "err": type(e).__name__, "seconds": round(time.time() - t, 1)}
        m = TOKEN_RE.search(html)
        r["seconds"] = round(time.time() - t, 2); r["token_found"] = bool(m)
        r["challenge"] = bool(re.search(r"executeChallenge|__rd_verify", html))
        r["login_wall"] = bool(re.search(r'"is_logged_in":false|/login/\?next|accounts/login', html)) or bool(re.search(r"login|checkpoint", r["final_path"], re.I))
        r["stop"] = ("challenge page" if r["challenge"] else "login wall" if r["login_wall"] else "")
        if m: self.token = m.group(1); mask(self.token); r["token"] = self.token
        elif not r["stop"] and resp.status_code >= 400: r["stop"] = f"http {resp.status_code} on home page"
        return r

# ---------------- protobuf (wire format) helpers: generic, schema-free ----------------
def _varint(b, i):
    v = s = 0
    while True:
        x = b[i]; i += 1; v |= (x & 0x7F) << s
        if not x & 0x80: return v, i
        s += 7
        if s > 70: raise ValueError("varint")
def _enc_varint(v):
    out = bytearray()
    while v >= 0x80: out.append((v & 0x7F) | 0x80); v >>= 7
    out.append(v); return bytes(out)
def pb_fields(b):
    """bytes -> list of (field, wiretype, value). LEN values are raw bytes. Raises on malformed input."""
    i, out = 0, []
    while i < len(b):
        tag, i = _varint(b, i); f, wt = tag >> 3, tag & 7
        if f == 0: raise ValueError("field 0")
        if wt == 0: v, i = _varint(b, i)
        elif wt == 2:
            n, i = _varint(b, i)
            if i + n > len(b): raise ValueError("len")
            v = b[i:i + n]; i += n
        elif wt == 1: v = b[i:i + 8]; i += 8
        elif wt == 5: v = b[i:i + 4]; i += 4
        else: raise ValueError("wt")
        out.append((f, wt, v))
    return out
def pb_build(fields):
    out = bytearray()
    for f, wt, v in fields:
        out += _enc_varint(f << 3 | wt)
        if wt == 0: out += _enc_varint(v)
        elif wt == 2: out += _enc_varint(len(v)) + v
        else: out += v
    return bytes(out)
def pb_is_msg(b):
    if not b: return False
    try: return bool(pb_fields(b)) and pb_build(pb_fields(b)) == b
    except Exception: return False
def pb_replace(b, repl):
    """Replace byte strings inside a protobuf tree (leaf strings or substrings), re-encoding lengths on the path. repl: {old: new}."""
    fields = pb_fields(b); out = []
    for f, wt, v in fields:
        if wt == 2 and any(o in v for o in repl):
            if v in repl: v = repl[v]
            elif pb_is_msg(v): v = pb_replace(v, repl)
            else:
                for o, n in repl.items(): v = v.replace(o, n)
        out.append((f, wt, v))
    return pb_build(out)
def pb_dump(b, depth=0, maxd=8):
    """Readable tree for analysis (strings cut)."""
    res = []
    for f, wt, v in pb_fields(b):
        if wt == 2:
            if depth < maxd and pb_is_msg(v) and not _printable(v): res.append({"f": f, "msg": pb_dump(v, depth + 1, maxd)})
            else: res.append({"f": f, "s": v[:300].decode("utf-8", "replace"), "n": len(v)})
        else: res.append({"f": f, "wt": wt, "v": v if wt == 0 else v.hex()})
    return res
def _printable(v):
    try: s = v.decode("utf-8")
    except Exception: return False
    return len(s) > 0 and sum(c.isprintable() or c in "\n\r\t" for c in s) / len(s) > 0.97
