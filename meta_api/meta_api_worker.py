# Owner 29 Nov 2026: TEST of direct Meta AI calls (no browser for the answers) on ONE account, GitHub Actions only.
#   python meta_api_worker.py <R2 key of the test config>
#   config: {"name", "session": "s2work/meta_tunnel/session_9.json", "ua": "...", "out": "s2work/meta_api_test/<run>/",
#            "items": [{"name", "prompt_key" (R2) | "prompt", "thinking": true|false|null}], "gap": [20, 45],
#            "recon": true, "verify": true, "timeout_s": 600}
# Phases:
#   A recon  : headless Chromium (Playwright) opens meta.ai with the session, sends "Reply only: OK" and records ONLY metadata of the
#              page's own traffic (hosts/paths without query strings, GraphQL friendly names + doc_ids, websocket host/path, frame
#              counts/sizes, whether the websocket query parameters still match the metaai-go constants). -> <out>recon.json
#   B token  : plain HTTPS GET of https://www.meta.ai/ with the meta.ai cookies; challenge / login page = HARD STOP for the run.
#   C canary : one tiny prompt over the direct websocket client (apitest CLI built from metaai-go). No answer -> stop (no 10 prompts).
#   D prompts: the items one by one, each a NEW conversation, random `gap` seconds apart; any limit / checkpoint words -> stop.
#   E verify : the browser opens each API conversation (meta.ai/prompt/<id>) and reads the answer + Sources links shown there.
# Public log: only item names, states, seconds and character counts. Cookies, the token, prompts and answers live only in the
# private R2 bucket (and runner /tmp, deleted at the end). Every cookie value and the token are masked with ::add-mask::.
import json, os, re, sys, time, random, subprocess, urllib.request, urllib.error
import boto3
from botocore.config import Config
S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
B = "eduorbex-media"
CFG = json.loads(S3.get_object(Bucket=B, Key=sys.argv[1])["Body"].read())
OUT = CFG["out"]; CLI = os.environ.get("META_API_CLI", "/tmp/apitest"); T0 = time.time()
COOKIE_FILE = "/tmp/meta_api_cookies.json"
def put(k, body, ct="text/plain; charset=utf-8"): S3.put_object(Bucket=B, Key=OUT + k, Body=body if isinstance(body, bytes) else body.encode("utf-8"), ContentType=ct)
def putj(k, o): put(k, json.dumps(o, indent=1, ensure_ascii=False), "application/json")
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)
SECRETS = []
def mask(v):
    if v and len(v) >= 4: SECRETS.append(v); print("::add-mask::" + v, flush=True)
def scrub(s):
    s = str(s or "")
    for v in SECRETS: s = s.replace(v, "[redacted]")
    return re.sub(r"(?i)(ecto1:[A-Za-z0-9_-]+|Authorization=[^&\s\"]+)", "[redacted]", s)[:600]
# hard stops: never bypass (owner rule) - checkpoint, challenge, login wall, region block, "limit reached"
STOP_PAT = re.compile(r"executeChallenge|__rd_verify|checkpoint|confirm your identity|verify (that )?you('| a)re (a )?human|captcha|"
                      r"isn.t available yet in your country|AbraGeoBlocked|limit reached|reached (your|the) (daily )?limit|too many (messages|requests)|"
                      r"try again later|slow down|suspicious", re.I)
SUMMARY = {"name": CFG.get("name"), "account": CFG["session"].rsplit("/", 1)[-1], "started": time.strftime("%F %T"), "phases": {}, "stop": ""}
def save_summary(): SUMMARY["minutes"] = round((time.time() - T0) / 60, 1); putj("summary.json", SUMMARY)

# ---------- session: meta.ai cookies only (facebook.com cookies of the same name are NOT used) ----------
st = json.loads(S3.get_object(Bucket=B, Key=CFG["session"])["Body"].read())
for c in st.get("cookies", []): mask(c.get("value", ""))
META = {c["name"]: c["value"] for c in st.get("cookies", []) if c.get("domain", "").lstrip(".").endswith("meta.ai")}
open(COOKIE_FILE, "w").write(json.dumps(META)); os.chmod(COOKIE_FILE, 0o600)
open("/tmp/meta_api_state.json", "w").write(json.dumps(st)); os.chmod("/tmp/meta_api_state.json", 0o600)
UA = (CFG.get("ua") or "").replace("HeadlessChrome", "Chrome") or None
SUMMARY["cookie_names"] = sorted(META)   # names only
log("session loaded:", len(META), "meta.ai cookies; names:", ",".join(sorted(META)))

HERMES_WS = {"x-dgw-appid": "1522763855472543", "x-dgw-appversion": "1.0.0", "x-dgw-authtype": "15:0", "x-dgw-version": "5",
             "x-dgw-uuid": "0", "x-dgw-tier": "prod", "x-dgw-app-origin": "meta.ai"}
JS_SOURCES = """()=>{const out=[], seen=new Set(); for (const a of document.querySelectorAll('a[href^="http"]')) {
  const h=a.href; if (seen.has(h) || /meta[.]ai|facebook[.]com|instagram[.]com|whatsapp[.]com/.test(h)) continue; seen.add(h);
  let d=''; try { d=new URL(h).hostname.replace(/^www[.]/,''); } catch(e) {}
  out.push({domain:d, url:h, text:(a.innerText||'').trim().slice(0,120)}); } return out.slice(0,300);}"""
JS_PAGE = "()=>(document.querySelector('main')||document.body).innerText"
JS_MAIN_NO_NAV = """()=>{const r=(document.querySelector('main')||document.body).cloneNode(true);
  r.querySelectorAll('nav,aside,[role=navigation],[role=complementary]').forEach(e=>e.remove()); return r.innerText||'';}"""

def browser(fn):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
        ctx = br.new_context(storage_state="/tmp/meta_api_state.json", viewport={"width": 1280, "height": 900}, locale="en-IN",
                             timezone_id="Asia/Kolkata", user_agent=UA)
        ctx.route("**/*.{mp4,webm,m4s}", lambda r: r.abort())
        try: return fn(ctx)
        finally: br.close()

# ---------- A: recon of the real page's network calls (metadata only) ----------
def recon(ctx):
    from urllib.parse import urlsplit, parse_qs
    R = {"requests": {}, "graphql": {}, "ws": [], "ws_frames": {}}
    def on_req(rq):
        try:
            u = urlsplit(rq.url); h = u.netloc
            if not re.search(r"meta\.ai|facebook|fbcdn|meta\.com", h): return
            k = rq.method + " " + h + u.path; R["requests"][k] = R["requests"].get(k, 0) + 1
            if "graphql" in u.path and rq.method == "POST":
                pd = rq.post_data or ""; name = doc = ""
                if pd.lstrip().startswith("{"):
                    try: j = json.loads(pd); doc = str(j.get("doc_id", "")); name = str(j.get("fb_api_req_friendly_name", "") or j.get("operationName", ""))
                    except Exception: pass
                else:
                    q = parse_qs(pd); doc = (q.get("doc_id") or [""])[0]; name = (q.get("fb_api_req_friendly_name") or [""])[0]
                name = name or rq.headers.get("x-fb-friendly-name", "")
                key = f"{h}{u.path} {name or '?'} doc={doc or '?'}"; R["graphql"][key] = R["graphql"].get(key, 0) + 1
        except Exception: pass
    def on_ws(ws):
        try:
            u = urlsplit(ws.url); q = parse_qs(u.query)
            info = {"host_path": u.netloc + u.path, "query_keys": sorted(q),
                    "hermes_params_match": {k: ((q.get(k) or [""])[0] == v) for k, v in HERMES_WS.items()},
                    "has_authorization_param": "Authorization" in q}
            R["ws"].append(info); key = u.netloc + u.path
            fr = R["ws_frames"].setdefault(key, {"sent": 0, "recv": 0, "sent_bytes": 0, "recv_bytes": 0, "max_sent": 0})
            def sent(p):
                n = len(p) if p else 0; fr["sent"] += 1; fr["sent_bytes"] += n; fr["max_sent"] = max(fr["max_sent"], n)
            def recv(p):
                n = len(p) if p else 0; fr["recv"] += 1; fr["recv_bytes"] += n
            ws.on("framesent", sent); ws.on("framereceived", recv)
        except Exception: pass
    ctx.on("request", on_req)
    pg = ctx.new_page(); pg.on("websocket", on_ws)
    def words(where):   # stop words outside the chat-history sidebar (its titles come from our own prompts)
        try: txt = pg.evaluate(JS_MAIN_NO_NAV).replace("Reply only: OK", "")
        except Exception: return False
        m = STOP_PAT.search(txt)
        if m:
            R["stop"] = f"stop word '{m.group(0)}' {where}"
            put("recon_match.json", json.dumps({"where": where, "match": m.group(0), "context": txt[max(0, m.start() - 100):m.end() + 100]}, ensure_ascii=False))
        return bool(m)
    t = time.time(); pg.goto("https://www.meta.ai/", wait_until="domcontentloaded", timeout=120000)
    ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
    try: ed.wait_for(state="visible", timeout=60000)
    except Exception: R["stop"] = "no prompt box"
    R["url_after_load"] = re.sub(r"\?.*", "", pg.url); R["load_s"] = round(time.time() - t, 1)
    if re.search(r"login|checkpoint|two_step|recover", pg.url, re.I): R["stop"] = "login/checkpoint url"
    if R.get("stop") or words("on home page"): return R
    time.sleep(3); ed.click(); pg.keyboard.insert_text("Reply only: OK"); time.sleep(1.5); pg.keyboard.press("Enter"); ts = time.time()
    got = ""
    while time.time() - ts < 120:
        time.sleep(3); txt = pg.evaluate(JS_MAIN_NO_NAV)
        if re.search(r"\bOK\b", txt.replace("Reply only: OK", "")): got = "OK seen"; break
    R["recon_prompt"] = {"answer": got or "no OK within 120 s", "seconds": round(time.time() - ts, 1), "chat_path": urlsplit(pg.url).path[:8] + "..."}
    time.sleep(5); R["seconds"] = round(time.time() - t, 1)
    words("after recon prompt"); pg.close(); return R

# ---------- B: token page over plain HTTPS ----------
def token_check():
    hdr = {"User-Agent": UA or "Mozilla/5.0", "Accept": "text/html,application/xhtml+xml", "Accept-Language": "en-IN,en;q=0.9",
           "Cookie": "; ".join(f"{k}={v}" for k, v in META.items())}
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request("https://www.meta.ai/", headers=hdr), timeout=60) as f:
            code, html, final = f.status, f.read().decode("utf-8", "replace"), f.geturl()
    except urllib.error.HTTPError as e:   # a 403 still carries a page (e.g. Meta's JS challenge) - classify it
        try: html = e.read().decode("utf-8", "replace")
        except Exception: html = ""
        code, final = e.code, ""
    except Exception as e: return {"ok": False, "err": scrub(type(e).__name__ + " " + str(e))}
    m = re.search(r'accessToken\\?"?:\\?"?(ecto1:[A-Za-z0-9_-]+)', html)
    r = {"http": code, "bytes": len(html), "seconds": round(time.time() - t, 2), "token_found": bool(m),
         "challenge": bool(re.search(r"executeChallenge|__rd_verify", html)), "login_wall": bool(re.search(r'"is_logged_in":false|/login/\?next', html)),
         "final_path": re.sub(r"\?.*", "", final)[:60], "title": (re.search(r"<title[^>]*>([^<]{0,80})", html) or [None, ""])[1],
         "has_executeChallenge": "executeChallenge" in html, "has_rd_verify": "__rd_verify" in html, "has_lexical_or_next": "_next/static" in html}
    if m: mask(m.group(1)); r["token"] = m.group(1)
    r["ok"] = code == 200 and bool(m) and not r["challenge"]
    return r

# ---------- C/D: one prompt through the direct client ----------
def ask(text, thinking, timeout_s):
    env = dict(os.environ, META_API_COOKIES=COOKIE_FILE, META_AI_ACCESS_TOKEN=TOKEN, META_API_UA=UA or "")
    for k in ("CF_R2_ACCESS_KEY_ID", "CF_R2_SECRET_ACCESS_KEY", "CF_R2_ENDPOINT", "META_AI_DEBUG"): env.pop(k, None)
    t = time.time()
    try:
        p = subprocess.run([CLI], input=json.dumps({"text": text, "thinking": thinking, "timeout_s": timeout_s}).encode(),
                           capture_output=True, timeout=timeout_s + 60, env=env)
        line = (p.stdout.decode("utf-8", "replace").strip().splitlines() or ["{}"])[-1]
        r = json.loads(line) if line.startswith("{") else {"ok": False, "err": "no json from cli (exit %s)" % p.returncode}
        if p.stderr: r["stderr_tail"] = scrub(p.stderr.decode("utf-8", "replace")[-400:])
    except subprocess.TimeoutExpired: r = {"ok": False, "err": "cli timeout"}
    r["err"] = scrub(r.get("err", "")); r["wall_s"] = round(time.time() - t, 1)
    return r

def item_text(it):
    return it["prompt"] if it.get("prompt") else S3.get_object(Bucket=B, Key=it["prompt_key"])["Body"].read().decode("utf-8")

def telugu_share(s):
    L = [ch for ch in s if ch.isalpha()]
    return round(sum(1 for ch in L if "ఀ" <= ch <= "౿") / max(1, len(L)), 2)

try:
    # B first: a single plain GET before any browser touches meta.ai, so the result shows what a non-browser client really gets
    tk = token_check(); TOKEN = tk.pop("token", ""); SUMMARY["phases"]["token"] = tk; save_summary()
    log("TOKEN page: http", tk.get("http"), "bytes", tk.get("bytes"), "token found", tk.get("token_found"), "challenge", tk.get("challenge"),
        "login wall", tk.get("login_wall"), tk.get("err", ""))
    if CFG.get("recon", True):
        rc = browser(recon); putj("recon.json", rc)
        SUMMARY["phases"]["recon"] = {"stop": rc.get("stop", ""), "ws": [w["host_path"] for w in rc.get("ws", [])],
                                      "ws_params_match": [all(w["hermes_params_match"].values()) for w in rc.get("ws", []) if "clippy" in w["host_path"]],
                                      "graphql_ops": len(rc.get("graphql", {})), "recon_prompt": rc.get("recon_prompt")}
        log("RECON ws:", ", ".join(sorted(set(w["host_path"] for w in rc.get("ws", [])))) or "none",
            "| clippy params match metaai-go:", SUMMARY["phases"]["recon"]["ws_params_match"], "| graphql ops:", len(rc.get("graphql", {})),
            "| recon prompt:", (rc.get("recon_prompt") or {}).get("answer"), "| stop:", rc.get("stop", "-"))
    if not tk.get("ok"): SUMMARY["stop"] = "token page not usable (see summary.phases.token) - not bypassing"; raise SystemExit
    if CFG.get("recon", True) and rc.get("stop"): SUMMARY["stop"] = "recon: " + rc["stop"]; raise SystemExit
    cn = ask("Reply with exactly one word: OK", None, 180); SUMMARY["phases"]["canary"] = {k: v for k, v in cn.items() if k != "text"}
    SUMMARY["phases"]["canary"]["answer"] = (cn.get("text") or "")[:80]
    log("CANARY ok", cn.get("ok"), "first", cn.get("t_first"), "s total", cn.get("t_total"), "s chars", len(cn.get("text") or ""), "err", cn.get("err") or "-")
    if not cn.get("ok"): SUMMARY["stop"] = "canary got no answer over the direct client - template/protocol likely stale"; raise SystemExit
    if STOP_PAT.search(cn.get("text") or ""): SUMMARY["stop"] = "canary answer has limit/checkpoint words"; raise SystemExit
    convs = [("canary", cn.get("conv_id"))]; SUMMARY["items"] = []
    for i, it in enumerate(CFG.get("items", [])):
        if i: g = random.uniform(*CFG.get("gap", [20, 45])); time.sleep(g)
        text = item_text(it); r = ask(text, it.get("thinking"), CFG.get("timeout_s", 600)); ans = r.pop("text", "") or ""
        r.update({"name": it["name"], "prompt_chars": len(text), "prompt_bytes": len(text.encode("utf-8")), "chars": len(ans),
                  "telugu_share": telugu_share(ans), "urls_in_text": len(re.findall(r"https?://", ans)), "thinking_req": it.get("thinking")})
        put(it["name"] + "/answer_api.md", ans); putj(it["name"] + "/result.json", r); SUMMARY["items"].append(r); convs.append((it["name"], r.get("conv_id")))
        log("ITEM", it["name"], "ok", r.get("ok"), "prompt", r["prompt_chars"], "ch | first", r.get("t_first"), "s total", r.get("t_total"),
            "s |", r["chars"], "chars | mode", r.get("mode_set", "-"), "| err", r.get("err") or "-")
        save_summary()
        if STOP_PAT.search(ans[-1500:] if len(ans) < 600 else "") or re.search(r"checkpoint|challenge|region", r.get("err", ""), re.I):
            SUMMARY["stop"] = f"stop words / block after {it['name']}"; break
    if CFG.get("verify", True):
        def verify(ctx):
            V = {}
            for name, cid in convs:
                if not cid: continue
                pg = ctx.new_page()
                try:
                    pg.goto("https://www.meta.ai/prompt/" + cid, wait_until="domcontentloaded", timeout=120000); time.sleep(10)
                    full = pg.evaluate(JS_PAGE); src = pg.evaluate(JS_SOURCES)
                    m = re.search(r"Answered with (\d+) sub-?agents", full or "", re.I)
                    V[name] = {"url_ok": "/prompt/" in pg.url, "page_chars": len(full or ""), "sources": len(src),
                               "source_domains": sorted({s["domain"] for s in src})[:30], "subagents": int(m.group(1)) if m else 0,
                               "thinking_shown": bool(re.search(r"Show thinking|Thought for", full or "")),
                               "stop_words": bool(STOP_PAT.search((full or "")[-1500:]))}
                    put(name + "/page_full_ui.txt", full or ""); putj(name + "/sources_ui.json", src)
                except Exception as e: V[name] = {"err": type(e).__name__}
                finally: pg.close()
                log("VERIFY", name, json.dumps({k: v for k, v in V[name].items() if k != "source_domains"}))
            return V
        SUMMARY["phases"]["verify"] = browser(verify)
except SystemExit: pass
except Exception as e:
    SUMMARY["stop"] = SUMMARY["stop"] or "worker error " + scrub(type(e).__name__ + ": " + str(e)); log("ERROR", SUMMARY["stop"])
finally:
    for f in (COOKIE_FILE, "/tmp/meta_api_state.json"):
        try: os.remove(f)
        except Exception: pass
    save_summary(); log("END stop:", SUMMARY["stop"] or "-", "minutes", SUMMARY["minutes"])
