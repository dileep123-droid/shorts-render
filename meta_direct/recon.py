# meta_direct/recon.py - owner 1 Dec 2026: ONE-TIME look at how the meta.ai web app talks to its server (GitHub Actions only).
#   python meta_direct/recon.py <R2 key of the test config>
# It opens meta.ai ONCE in a normal headless Chromium with the saved session (no stealth flags), sends two prompts that only
# ask for "OK" (one tiny, one with ~70 KB of reference text so we can see how big frames are framed), opens the media page
# once (no generation), and records the page's own traffic to the PRIVATE R2 bucket:
#   recon/graphql.json : every /api/graphql call: friendly name, doc_id, variables, header names, first 30 KB of the response
#   recon/ws.json      : websocket host/path + query KEYS only (the Authorization value is never stored) and every frame
#                        (direction, ms, size, base64) for the two prompts
#   recon/page.json    : token present in the page / same token as the websocket uses (compared by hash only)
# The access token / cookies are replaced by placeholders before anything is written. Public log: counts and states only.
import json, os, re, sys, time, base64, hashlib
from urllib.parse import urlsplit, parse_qs
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as MD

CFG, S3, B = MD.load_cfg(sys.argv[1])
OUT = CFG["out"] + "recon/"
sess = MD.Session.from_r2(S3, B, CFG["session"], CFG.get("ua_key"))
T0 = time.time()
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)

# 1) plain HTTPS page load first (what a no-browser client gets)
pg_info = sess.page_check()
log("PLAIN GET:", json.dumps({k: v for k, v in pg_info.items() if k != "token"}))
if pg_info.get("stop"):
    MD.putj(S3, B, OUT + "page.json", {k: v for k, v in pg_info.items() if k != "token"}); log("STOP", pg_info["stop"]); sys.exit(0)
TOKEN = pg_info.get("token") or ""
def red(s):
    s = s if isinstance(s, str) else s.decode("utf-8", "replace")
    if TOKEN: s = s.replace(TOKEN, "__TOKEN__")
    s = re.sub(r"ecto1:[A-Za-z0-9_\-]+", "__ECTO1__", s)
    for v in sess.cookie_values(): s = s.replace(v, "__COOKIE__")
    return s
def redb(b):   # bytes frame -> bytes with the token swapped for the placeholder (same idea as red, binary safe)
    if TOKEN: b = b.replace(TOKEN.encode(), b"__TOKEN__")
    return b

from playwright.sync_api import sync_playwright
G, W = [], {"sockets": [], "frames": []}
mark = {"phase": "load"}
def on_req(rq):
    try:
        u = urlsplit(rq.url)
        if "graphql" not in u.path or rq.method != "POST" or not u.netloc.endswith("meta.ai"): return
        pd = rq.post_data or ""; j = {}
        if pd.lstrip().startswith("{"):
            try: j = json.loads(pd)
            except Exception: j = {}
        else:
            q = parse_qs(pd); j = {k: v[0] for k, v in q.items() if k in ("doc_id", "variables", "fb_api_req_friendly_name")}
            try: j["variables"] = json.loads(j.get("variables") or "{}")
            except Exception: pass
        hd = rq.headers
        rec = {"t": round(time.time() - T0, 2), "phase": mark["phase"], "host_path": u.netloc + u.path, "doc_id": str(j.get("doc_id", "")),
               "name": hd.get("x-fb-friendly-name") or j.get("fb_api_req_friendly_name") or j.get("operationName") or "",
               "body_keys": sorted(j), "variables": json.loads(red(json.dumps(j.get("variables", {}), ensure_ascii=False))),
               "header_names": sorted(hd), "auth_kind": (hd.get("authorization", "").split(" ")[0][:6] if hd.get("authorization") else ""),
               "content_type": hd.get("content-type", "")}
        rec["_rq"] = rq; G.append(rec)
    except Exception: pass
def on_ws(ws):
    try:
        u = urlsplit(ws.url); q = parse_qs(u.query)
        info = {"host_path": u.netloc + u.path, "query": {k: (v[0] if k.lower() != "authorization" and "ecto" not in v[0] else "__TOKEN__") for k, v in q.items()},
                "auth_same_as_page_token": bool(TOKEN) and (q.get("Authorization") or [""])[0] == TOKEN, "t": round(time.time() - T0, 2)}
        W["sockets"].append(info); idx = len(W["sockets"]) - 1
        def fr(d, p):
            if mark["phase"] not in ("p1", "p2"): W["frames"].append({"s": idx, "d": d, "ph": mark["phase"], "t": round(time.time() - T0, 3), "n": len(p) if p else 0}); return
            raw = p if isinstance(p, bytes) else p.encode("utf-8")
            W["frames"].append({"s": idx, "d": d, "ph": mark["phase"], "t": round(time.time() - T0, 3), "n": len(raw), "text": isinstance(p, str),
                                "b64": base64.b64encode(redb(raw)).decode()})
        ws.on("framesent", lambda p: fr("out", p)); ws.on("framereceived", lambda p: fr("in", p))
        ws.on("close", lambda *_: W["frames"].append({"s": idx, "d": "close", "t": round(time.time() - T0, 3)}))
    except Exception: pass

STOP = ""
with sync_playwright() as p:
    br = p.chromium.launch(headless=True)
    ctx = br.new_context(storage_state=sess.storage_state_path(), viewport={"width": 1280, "height": 900}, locale="en-IN",
                         timezone_id="Asia/Kolkata", user_agent=sess.ua or None)
    ctx.route("**/*.{mp4,webm,m4s}", lambda r: r.abort())
    ctx.on("request", on_req)
    pg = ctx.new_page(); pg.on("websocket", on_ws)
    pg.goto("https://www.meta.ai/", wait_until="domcontentloaded", timeout=120000)
    ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
    try: ed.wait_for(state="visible", timeout=60000)
    except Exception: STOP = "no prompt box"
    if re.search(r"login|checkpoint|two_step|recover|challenge", pg.url, re.I): STOP = "login/checkpoint url"
    body = ""
    try: body = pg.evaluate("()=>document.body.innerText")
    except Exception: pass
    m = MD.STOP_PAT.search(body or "")
    if m and not STOP: STOP = "stop words on home page: " + m.group(0)
    log("browser home:", "ok" if not STOP else STOP, "| ws so far", len(W["sockets"]), "| graphql", len(G))
    def send(text, phase, wait_s):
        mark["phase"] = phase; t = time.time()
        ed.click(); pg.keyboard.insert_text(text); time.sleep(1.5); pg.keyboard.press("Enter")
        while time.time() - t < wait_s:
            time.sleep(2)
            try: txt = pg.evaluate("()=>(document.querySelector('main')||document.body).innerText")
            except Exception: continue
            if re.search(r"(^|\n)\s*OK\s*($|\n)", txt): break
        time.sleep(8); mark["phase"] = phase + "_after"
        return round(time.time() - t, 1), pg.url
    if not STOP:
        s1, url1 = send("Reply only: OK", "p1", 120)
        log("p1 tiny:", s1, "s; frames", sum(1 for f in W["frames"] if f.get("ph") == "p1"))
        time.sleep(25)
        pg.goto("https://www.meta.ai/", wait_until="domcontentloaded", timeout=120000); time.sleep(6)
        ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first; ed.wait_for(state="visible", timeout=60000)
        big = MD.r2_text(S3, B, CFG["recon_big_key"])
        s2, url2 = send("Reply only: OK. The text below is only reference material - do not act on it.\n\n" + big, "p2", 240)
        log("p2 big:", s2, "s; frames", sum(1 for f in W["frames"] if f.get("ph") == "p2"))
        time.sleep(20); mark["phase"] = "media_page"
        try: pg.goto("https://www.meta.ai/media", wait_until="domcontentloaded", timeout=60000); time.sleep(12)
        except Exception as e: log("media page", type(e).__name__)
        W["chat_paths"] = [urlsplit(url1).path, urlsplit(url2).path]
    for r in G:   # collect responses
        rq = r.pop("_rq", None)
        if rq is None: continue
        try:
            resp = rq.response()
            if resp: r["status"] = resp.status; r["resp_ct"] = resp.headers.get("content-type", ""); r["resp"] = red(resp.text()[:30000])
        except Exception as e: r["resp_err"] = type(e).__name__
    br.close()

MD.putj(S3, B, OUT + "graphql.json", G); MD.putj(S3, B, OUT + "ws.json", W)
MD.putj(S3, B, OUT + "page.json", {"plain_get": {k: v for k, v in pg_info.items() if k != "token"}, "stop": STOP, "seconds": round(time.time() - T0)})
log("RECON END stop:", STOP or "-", "| graphql", len(G), "| sockets", len(W["sockets"]), "| frames", len(W["frames"]))
