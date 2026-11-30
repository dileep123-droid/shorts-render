# Owner 27 Nov 2026 ~15:50: AI lane LONG-LIVED WORKER. One GitHub run = one Meta text account (1-3, never 4), up to ~5 h.
# Keeps one logged-in browser and pulls jobs from a private R2 inbox every ~30 s, so there is no new run / install per batch.
#   python meta_worker.py <R2 key of the worker config>
#   config: {"name", "session", "ua", "tabs": 20, "dir": "s2work/ai_lane/workers/w<a>/", "max_min": 285, "hard_min": 305}
#   <dir>inbox/<item>.json : {"name", "prompt", "out", "max_min", "stable_s", "chat"?}   (lane.py writes; the worker claims by deleting)
#   SEND    : new items in groups of up to `tabs` tabs: open meta.ai, paste, send, save the chat link to <out>chat.json, CLOSE the tab.
#   COLLECT : every ~45-60 s each sent chat is reopened (groups of `tabs`); an answer is harvested the moment it is stable
#             (same length in two reads and two rounds, no Stop button) -> <out>answer.md, links.json, page_full.txt, result.json.
#   Exits after idle_min (20) with nothing to do. <dir>heartbeat.json every loop. <dir>STOP_ALL or <dir>STOP_<name> (R2) -> stop claiming, finish collecting, exit. Logged out / checkpoint / limit -> exit at once.
# This public log prints only item names, states and counts; prompts, chat links and answers live only in the private R2 bucket.
# PIPELINE items (owner 30 Nov 'director-style'): {"name", "out", "pipeline": [step, ...], "pipe_max_min"?, "mode"?, "method"?}
#   step = {"name", "fanout": [prompt, ...]}  (all sent at once in parallel tabs)
#       or {"name", "template": "...{PREV}...{PREV_ALL}...{STEP:<name>}..."}  (one prompt built here from earlier answers)
#   optional per step: max_min, retries (fanout 1 / template 2), min_ok (fanout min(3, n) / template 1), min_chars (50),
#       extract: "lines12" (keep only the Telugu script lines, numbering stripped; "marker": regex -> only the text after its last match)
#   template tokens: {PREV} {PREV_ALL} {STEP:<name>} {ANS:<name>:<i>} {ANS:<name>:<i>:<max chars>} (i = 1-based prompt index)
#   The steps run in order INSIDE this worker (no laptop round trip): each prompt is an ordinary child item (same send / nudge /
#   stable logic), failed children are retried here with the next send method, usable answers go to <out><step>/<i>.md and
#   <out>pipe.json; <out>result.json says DONE (final answer in <out>answer.md) only when the whole pipeline is done.
import json, os, re, sys, time, random
import boto3
from botocore.config import Config
S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
B = "eduorbex-media"
CFG = json.loads(S3.get_object(Bucket=B, Key=sys.argv[1])["Body"].read())
# owner 28 Nov: Meta 4 allowed for text too (was: assert "session_4" not in CFG["session"], "Meta 4 is never u)
T0 = time.time(); TABS = max(1, int(CFG.get("tabs") or 10)); DIR = CFG["dir"]; INBOX = DIR + "inbox/"
SOFT, HARD = 60 * CFG.get("max_min", 285), 60 * CFG.get("hard_min", 305)
ACCOUNT = CFG["session"].rsplit("/", 1)[-1]; BASE = "https://www.meta.ai"
def put(k, body, ct="text/plain; charset=utf-8"): S3.put_object(Bucket=B, Key=k, Body=body if isinstance(body, bytes) else body.encode("utf-8"), ContentType=ct)
def get(k):
    try: return S3.get_object(Bucket=B, Key=k)["Body"].read()
    except Exception: return None
def log(*a): print(time.strftime("%H:%M:%S"), *a, flush=True)
STATE = "/tmp/meta_state.json"; open(STATE, "wb").write(get(CFG["session"]))
from playwright.sync_api import sync_playwright
LIMIT_WORDS = ["limit", "try again later", "log in", "suspicious", "confirm your identity", "checkpoint", "too many", "slow down"]
JS_PAGE = "()=>(document.querySelector('main')||document.body).innerText"
JS_ANSWER = """(snip)=>{
 const norm=s=>s.replace(/\\s+/g,' ');
 const root=document.querySelector('main')||document.body; let best=null, bl=0;
 for (const e of root.querySelectorAll('div,article,section')) {
   const t=e.innerText||''; if (t.length<=bl) continue;
   if (norm(t).includes(snip)) continue;
   best=e; bl=t.length;
 }
 if (window.__links) window.__links=best?[...best.querySelectorAll('a[href]')].map(a=>a.href):[];
 return best?best.innerText:'';
}"""
JS_BUSY = """()=>[...document.querySelectorAll('button,[role=button]')].some(b=>/^(stop|stop generating|stop responding)$/i.test((b.getAttribute('aria-label')||b.innerText||'').trim()))"""
JS_MORE = """()=>{let n=0; for (const b of document.querySelectorAll('main button, main [role=button]')) {
  const t=(b.innerText||b.getAttribute('aria-label')||'').trim();
  if (/^(continue|continue generating|keep going|show more|read more|see more)$/i.test(t)) { b.click(); n++; } } return n;}"""
# mode switch (owner 27 Nov 16:35): items with "mode": "thinking" get Meta's Thinking mode; best effort, the mode seen is saved in result.json
JS_MODES = """()=>[...document.querySelectorAll('button,[role=button],[role=combobox]')].map(b=>(b.innerText||b.getAttribute('aria-label')||'').trim())
  .filter(t=>/^(thinking|think|instant|fast|auto|deep think|reasoning)\\b/i.test(t)).slice(0,6)"""
JS_CLICK_TEXT = """(rx)=>{const r=new RegExp(rx,'i'); for (const b of document.querySelectorAll('button,[role=button],[role=menuitem],[role=option],[role=menuitemradio],li,div[role]')) {
  const t=(b.innerText||b.getAttribute('aria-label')||'').trim(); if (r.test(t) && t.length<60) { b.click(); return t; } } return '';}"""
JS_BUTTONS = """()=>[...document.querySelectorAll('button,[role=button],[role=combobox],[aria-haspopup]')].filter(b=>b.offsetParent!==null)
  .map(b=>((b.innerText||'').trim()+' | '+(b.getAttribute('aria-label')||'')).slice(0,50)).filter(t=>t.length>3).slice(0,60)"""
JS_MENU = """()=>[...document.querySelectorAll('[role=menuitem],[role=option],[role=menuitemradio],[role=radio],[role=listbox] *')].filter(b=>b.offsetParent!==null)
  .map(b=>(b.innerText||b.getAttribute('aria-label')||'').trim().slice(0,50)).filter(t=>t).slice(0,30)"""
DEBUG = {"n": 0}
def ensure_mode(pg, it):
    """switch Meta's composer mode picker to `mode` (e.g. thinking). Saves what it saw; the first 3 items also save a screenshot
    to <dir>debug/ so the real picker can be inspected."""
    want = it.get("mode")
    if not want: return
    r = R[it["name"]]; dbg = DEBUG["n"] < 3; DEBUG["n"] += 1
    try:
        seen = pg.evaluate(JS_MODES)
        if not seen: time.sleep(5); seen = pg.evaluate(JS_MODES)
        r["mode_before"] = seen
        if dbg: r["buttons"] = pg.evaluate(JS_BUTTONS)
        if any(re.match(want, x, re.I) for x in seen): r["mode"] = want + " (already)"
        elif seen:
            # owner 29 Nov 06:40: a JS .click() did not open the picker on accounts 2,4-9 (2,018 of 2,528 jobs stayed Instant) -> real mouse clicks
            try:
                pg.locator("button,[role=button],[role=combobox]").filter(has_text=re.compile("^\\s*" + re.escape(seen[0]) + "\\s*$", re.I)).first.click(timeout=4000)
            except Exception:
                pg.evaluate(JS_CLICK_TEXT, "^(" + "|".join(re.escape(x) for x in seen[:1]) + ")$")
            time.sleep(1.5)
            r["menu"] = pg.evaluate(JS_MENU)
            if dbg:
                try: put(DIR + "debug/" + it["name"] + "_menu.png", pg.screenshot(full_page=False), "image/png")
                except Exception: pass
            got = ""
            try:
                loc = pg.locator("[role=menuitem],[role=option],[role=menuitemradio],[role=radio],button,li,div[role]").filter(has_text=re.compile("^\\s*" + want, re.I))
                for i in range(min(loc.count(), 10)):
                    e = loc.nth(i)
                    if e.is_visible():
                        got = (e.inner_text() or "")[:40]; e.click(timeout=3000); break
            except Exception: got = ""
            if not got: got = pg.evaluate(JS_CLICK_TEXT, "^" + want + "\\b")
            time.sleep(1.5); r["mode_clicked"] = got
            try: pg.keyboard.press("Escape")
            except Exception: pass
            after = pg.evaluate(JS_MODES); r["mode_after"] = after
            r["mode"] = want if any(re.match(want, x, re.I) for x in after) else ("clicked " + got[:30] if got else "not switched")
        else: r["mode"] = "no mode button"
        if dbg:
            try: put(DIR + "debug/" + it["name"] + "_after.png", pg.screenshot(full_page=False), "image/png")
            except Exception: pass
    except Exception as e: r["mode"] = "mode error " + type(e).__name__
    log(it["name"], "mode", r.get("mode"))
JS_SOURCES = """()=>{const out=[], seen=new Set(); for (const a of document.querySelectorAll('a[href^="http"]')) {
  const h=a.href; if (seen.has(h) || /meta[.]ai|facebook[.]com|instagram[.]com|whatsapp[.]com/.test(h)) continue; seen.add(h);
  let d=''; try { d=new URL(h).hostname.replace(/^www[.]/,''); } catch(e) {}
  out.push({domain:d, url:h, text:(a.innerText||'').trim().slice(0,120)}); } return out.slice(0,300);}"""
JS_SEND = """()=>{for (const b of document.querySelectorAll('button,[role=button]')) {
  const l=(b.getAttribute('aria-label')||'').trim(); if (/^send( message)?$/i.test(l) && !b.disabled) { b.click(); return 1; } } return 0;}"""
def split_parts(text, size=4000):   # paragraph-boundary chunks of about `size` characters
    paras = text.split("\n\n"); out = [""]
    for p_ in paras:
        if out[-1] and len(out[-1]) + len(p_) > size: out.append("")
        out[-1] += ("\n\n" if out[-1] else "") + p_
    return [x for x in out if x.strip()]
INLINE_MAX = 60000   # characters pasted straight into the message (bigger jobs still attach a file)
STOP = {"v": ""}; R = {}; ITEMS = {}; CNT = {"claimed": 0, "sent": 0, "done": 0, "failed": 0}
def snip(it): return re.sub(r"\s+", " ", it["prompt"])[:60]
def save_item(it):
    r = R[it["name"]]; r["minutes"] = round((time.time() - it["claimed_t"]) / 60, 1)
    put(it["out"] + "result.json", json.dumps(r, indent=1, ensure_ascii=False), "application/json")
def evidence(pg, it):
    try: put(it["out"] + "fail.png", pg.screenshot(full_page=False), "image/png")
    except Exception: pass
    try: put(it["out"] + "page_full.txt", pg.evaluate(JS_PAGE))
    except Exception: pass
def set_state(it, st, pg=None):
    R[it["name"]]["state"] = st; log(it["name"], "STATE", st)
    if pg is not None and not st.startswith("DONE"): evidence(pg, it)
    if re.search(r"LOGGED OUT|CHECKPOINT|NO PROMPT BOX|limit", st, re.I): STOP["v"] = st
    if not st.startswith(("sent", "started")): it["finished"] = True; CNT["done" if st.startswith("DONE") else "failed"] += 1
    save_item(it)
def close(pg):
    try: pg and pg.close()
    except Exception: pass
def heartbeat(extra=None):
    hb = {"t": time.time(), "at": time.strftime("%F %T"), "minutes": round((time.time() - T0) / 60, 1), "account": ACCOUNT, "tabs": TABS,
          "open": sum(1 for it in ITEMS.values() if not it.get("finished")), **CNT, "account_stop": STOP["v"], "claiming": claiming()}
    hb["name"] = CFG.get("name"); hb["caps"] = ["pipeline"]   # lane feeds pipeline jobs only to workers that show this
    hb["pipes"] = sum(1 for P_ in PIPES.values() if not P_.get("finished"))
    if extra: hb.update(extra)
    put(DIR + "hb_" + CFG.get("name", "x") + ".json", json.dumps(hb), "application/json")   # one heartbeat file per worker run
def claiming(): return not STOP["v"] and time.time() - T0 < SOFT and get(DIR + "STOP_ALL") is None and get(DIR + "STOP_" + CFG.get("name", "")) is None

# ---------------- pipeline engine (owner 30 Nov 'director-style') ----------------
PIPES = {}; SENDQ = []   # pipeline parents by name; children waiting to be sent (sent even after STOP_<name>, so claimed pipelines finish)
UI_RX = re.compile(r"(?im)^[ \t]*(?:Answered with \d+ sub-?agents?|Show thinking|Hide thinking|Thought for [^\n]{0,40}|Thinking(?:\.{0,3}| for [^\n]{0,30}))[ \t]*$\n?")
HDR_RX = re.compile(r"\s*Answered with \d+ sub-?agents?[ \t]*\n((?:[ \t]*[^\n]{1,80}?(?:researcher|research|comparables|checker|agent|analyst|verifier|times|algorithm)[ \t]*\n)*)", re.I)
RETRY_METHODS = ["paste", "parts", "paste"]
def clean_ans(t):   # same clean-up the laptop applies before an answer is used (lane UI_LINES + chain.clean_ui)
    t = (t or "").strip(); m = HDR_RX.match(t)
    if m: t = t[m.end():]
    return UI_RX.sub("", t).strip()
def block(answers):   # one step's usable answers as text: a single answer as is; several numbered like the old merge prompt
    if len(answers) == 1: return answers[0][1].strip()
    return "\n\n".join(f"--- reviewer {n + 1} ---\n{a.strip()}" for n, (_, a) in enumerate(answers))
TOK_RX = re.compile(r"\{(PREV|PREV_ALL|STEP:[A-Za-z0-9_-]+|ANS:[A-Za-z0-9_-]+:\d+(?::\d+)?)\}")
def fill_template(tpl, done):   # done = [(step name, [(index 0-based, answer), ...]), ...] in step order; one pass, only these tokens (prompts contain braces)
    D_ = dict(done)
    def sub(m):
        t = m.group(1)
        if t == "PREV": return block(done[-1][1]) if done else ""
        if t == "PREV_ALL": return "\n\n".join(f"=== {n} ===\n{block(a)}" for n, a in done)
        if t.startswith("STEP:"): return block(D_[t[5:]]) if D_.get(t[5:]) else ""
        _, n, i, *mx = t.split(":"); a = dict(D_.get(n, [])).get(int(i) - 1, "").strip()
        return a[:int(mx[0])] if mx else a
    return TOK_RX.sub(sub, tpl)
TE_RX = re.compile("[ఀ-౿]")
def lines12(text, marker=None):   # = meta_lab.lines12: the script lines of a reply (after the marker, numbering/markdown stripped, Telugu lines only)
    if marker and re.search(marker, text): text = re.split(marker, text)[-1]
    out = []
    for l in text.splitlines():
        l = re.sub("^\\s*(\\*\\*|#+|[-*•]|\\(?(?:L|Line|లైన్)?\\s*\\d{1,2}[.):|-]+)\\s*", "", l.strip()).replace("**", "").strip()
        l = re.sub(r"^(?:L|Line)\s*\d{1,2}\s*[:|.-]\s*", "", l)
        if TE_RX.search(l) and "|" not in l: out.append(l)
    return out
def extract(s, a):
    if s.get("extract") == "lines12": return "\n".join(lines12(a, s.get("marker")))
    return a
def step_cfg(s):
    fan = "fanout" in s; n = len(s["fanout"]) if fan else 1
    return {"fan": fan, "n": n, "retries": int(s.get("retries", 1 if fan else 2)), "min_ok": int(s.get("min_ok", min(3, n) if fan else 1)),
            "min_chars": int(s.get("min_chars", 50))}
def pipe_child(P, i, tr):
    """the i-th prompt (0-based) of the parent's current step, try tr (1-based) -> an ordinary item queued for sending."""
    par = P["it"]; s = P["steps"][P["si"]]; sn = re.sub(r"[^A-Za-z0-9_-]", "_", s["name"])[:20]
    ch = {"name": f"{par['name']}__{sn}_{i + 1}_t{tr}", "prompt": P["prompts"][i], "out": f"{par['out']}steps/{sn}/{i + 1}/t{tr}/",
          "max_min": s.get("max_min", par.get("max_min", 25)), "stable_s": par.get("stable_s", 60), "claimed_t": time.time(),
          "pipe": par["name"], "pi": i, "tr": tr,
          "method": (par.get("method") or "paste") if tr == 1 else RETRY_METHODS[min(tr - 1, len(RETRY_METHODS) - 1)]}
    if par.get("mode"): ch["mode"] = par["mode"]
    R[ch["name"]] = {"name": ch["name"], "account": ACCOUNT, "state": "started", "worker": CFG.get("name"), "pipe": par["name"]}
    ITEMS[ch["name"]] = ch; SENDQ.append(ch); P["kids"].setdefault(i, []).append(ch["name"])
def pipe_start_step(P):
    s = P["steps"][P["si"]]; c = step_cfg(s)
    P["prompts"] = list(s["fanout"]) if c["fan"] else [fill_template(s["template"], P["done"])]
    P["kids"] = {}; P["step_t"] = time.time()
    for i in range(c["n"]): pipe_child(P, i, 1)
    R[P["it"]["name"]]["state"] = f"started (pipeline {P['si'] + 1}/{len(P['steps'])} {s['name']})"; save_item(P["it"])
    log(P["it"]["name"], "PIPE STEP", P["si"] + 1, "/", len(P["steps"]), s["name"], c["n"], "prompt(s)")
def pipe_summary(P): put(P["it"]["out"] + "pipe.json", json.dumps({"steps": P["sum"], "state": R[P["it"]["name"]]["state"]}, ensure_ascii=False), "application/json")
def pipe_end(P, st):
    P["finished"] = True; R[P["it"]["name"]]["state"] = st; R[P["it"]["name"]]["pipeline"] = P["sum"]
    pipe_summary(P); save_item(P["it"]); CNT["done" if st.startswith("DONE") else "failed"] += 1; log(P["it"]["name"], "STATE", st)
def pipe_claim(it):
    P = {"it": it, "steps": it["pipeline"], "si": 0, "done": [], "sum": [], "kids": {}, "t0": time.time()}
    R[it["name"]]["pipeline_steps"] = [s["name"] for s in P["steps"]]
    PIPES[it["name"]] = P; pipe_start_step(P)
def pipe_tick():
    """advance every pipeline: retry failed prompts, move to the next step, finish. Runs every loop pass, laptop not involved."""
    for P in list(PIPES.values()):
        if P.get("finished"): continue
        try: pipe_tick1(P)
        except Exception as e:
            log(P["it"]["name"], "pipe error", type(e).__name__, str(e)[:100])
            try: pipe_end(P, "PIPELINE FAILED (worker error " + type(e).__name__ + ")")
            except Exception: P["finished"] = True
def pipe_tick1(P):
    if True:
        par = P["it"]; s = P["steps"][P["si"]]; c = step_cfg(s)
        if time.time() - P["t0"] > 60 * par.get("pipe_max_min", 150):
            for ks in P["kids"].values():
                for k in ks: ITEMS[k]["finished"] = True   # stop collecting the rest
            pipe_end(P, f"PIPELINE FAILED (over {par.get('pipe_max_min', 150)} min at step {s['name']})"); return
        good, pending = {}, False
        for i in range(c["n"]):
            ch = ITEMS[P["kids"][i][-1]]
            if not ch.get("finished"): pending = True; continue
            a = extract(s, clean_ans(ch.get("answer", "")))
            if R[ch["name"]]["state"].startswith("DONE") and len(a) > c["min_chars"]: good[i] = (a, R[ch["name"]])
            elif ch["tr"] <= c["retries"] and not STOP["v"]:
                log(par["name"], "PIPE RETRY", s["name"], i + 1, "after", R[ch["name"]]["state"][:40]); pipe_child(P, i, ch["tr"] + 1); pending = True
        if pending: return
        ans = [(i, good[i][0]) for i in sorted(good)]
        P["sum"].append({"name": s["name"], "n": c["n"], "ok": [i + 1 for i in sorted(good)], "min": round((time.time() - P["step_t"]) / 60, 1),
                         "tries": {i + 1: len(P["kids"][i]) for i in range(c["n"])}})
        for i, a in ans: put(par["out"] + f"{s['name']}/{i + 1}.md", a + "\n")
        if s.get("extract"):   # the full reply too (e.g. the judge's scores), next to the extracted lines
            for i in good: put(par["out"] + f"{s['name']}/{i + 1}.raw.md", clean_ans(ITEMS[P["kids"][i][-1]].get("answer", "")) + "\n")
        if len(ans) < c["min_ok"]:
            pipe_end(P, f"PIPELINE FAILED (step {s['name']}: {len(ans)} of {c['n']} usable, need {c['min_ok']})"); return
        P["done"].append((s["name"], ans)); pipe_summary(P)
        if P["si"] + 1 < len(P["steps"]): P["si"] += 1; pipe_start_step(P); return
        final = block(ans); last = good[ans[-1][0]][1]; kid = ITEMS[P["kids"][ans[-1][0]][-1]]
        put(par["out"] + "answer.md", final + "\n")
        for f in ("links.json", "sources.json"):
            b = get(kid["out"] + f)
            if b: put(par["out"] + f, b, "application/json")
        r = R[par["name"]]
        for k in ("mode", "subagents", "sources", "anchor_links", "thinking_shown", "stable"):
            if k in last: r[k] = last[k]
        r.update({"chars": len(final), "answer_after_min": round((time.time() - P["t0"]) / 60, 1), "sent_after_min": 0})
        pipe_end(P, "DONE" if all(R[ITEMS[P["kids"][i][-1]]["name"]].get("stable", True) for i in good) else "DONE (hit max time, may be cut)")

with sync_playwright() as p:
    br = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
    ctx = br.new_context(storage_state=STATE, viewport={"width": 1280, "height": 900}, locale="en-IN", timezone_id="Asia/Kolkata",
                         user_agent=CFG.get("ua") or None)
    ctx.route("**/*.{mp4,webm,m4s}", lambda r: r.abort())

    def open_and_type(it):
        pg = None
        try:
            pg = ctx.new_page(); pg.set_default_timeout(90000)
            pg.goto(BASE + "/", wait_until="domcontentloaded", timeout=120000)
        except Exception as e: set_state(it, "LOAD FAILED " + type(e).__name__, pg); close(pg); return None
        time.sleep(4)
        if re.search(r"login|checkpoint|two_step|recover", pg.url, re.I): set_state(it, "LOGGED OUT / CHECKPOINT (url)", pg); close(pg); return None
        ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
        try: ed.wait_for(state="visible", timeout=60000)
        except Exception:
            try:   # owner 29 Nov 07:00: slow home page -> reload once before stopping the account
                pg.reload(wait_until="domcontentloaded", timeout=120000); time.sleep(6); ed.wait_for(state="visible", timeout=60000)
            except Exception: set_state(it, "NO PROMPT BOX (logged out or checkpoint?)", pg); close(pg); return None
        try: li = pg.evaluate("()=>[...document.querySelectorAll('a,button,[role=button]')].some(b=>/^(log in|login|sign in)$/i.test((b.innerText||'').trim()))")
        except Exception: li = False
        if li: set_state(it, "LOGGED OUT (log-in button on page)", pg); close(pg); return None
        ensure_mode(pg, it)
        if it.get("attach") and it.get("method") == "link" and not it.get("inline_done"):   # owner 28 Nov 20:50: laptop test - Meta opened a private 2-h link and answered in 40 s
            try:
                urls = [S3.generate_presigned_url("get_object", Params={"Bucket": B, "Key": a_["key"], "ResponseContentType": "text/plain; charset=utf-8"}, ExpiresIn=7200) for a_ in it["attach"]]
                it["prompt"] = ("TEXT ONLY. Do not create any image or video. Reply in plain text only.\nOpen and read " + ("this text file" if len(urls) == 1 else "these text files") +
                                " completely: " + " ".join(urls) + "\nIt contains your full task, its rules and the material. Follow it exactly and reply in the format it asks for.")
                it["attach"] = []; it["inline_done"] = True; R[it["name"]]["link"] = len(urls)
            except Exception as e: log(it["name"], "link failed", type(e).__name__)
        if it.get("attach") and not it.get("inline_done") and it.get("method") != "attach":   # owner 28 Nov 20:05 laptop test: attached file = NO answer, same text PASTED = answer in ~30 s
            texts = []
            for a_ in it["attach"]:
                b_ = get(a_["key"])
                if b_: texts.append(b_.decode("utf-8", "replace"))
            if texts and sum(len(x) for x in texts) <= INLINE_MAX:
                it["prompt"] = "\n\n".join(texts); it["attach"] = []; it["inline_done"] = True; R[it["name"]]["inline"] = len(it["prompt"])
        if it.get("method") == "parts" and not it.get("parts"):
            it["parts"] = split_parts(it["prompt"])
        if it.get("attach"):   # owner 27 Nov 20:10 test: bulk material as attached files, short typed instruction
            paths = []
            for a in it["attach"]:
                b = get(a["key"])
                if b:
                    fp = "/tmp/attach_" + re.sub(r"[^A-Za-z0-9_.-]", "_", a.get("name", "file.txt")); open(fp, "wb").write(b); paths.append(fp)
            try:
                pg.locator("input[type=file]").first.set_input_files(paths); time.sleep(6)
                R[it["name"]]["attached"] = [os.path.basename(x) for x in paths]
            except Exception as e:
                R[it["name"]]["attach_error"] = type(e).__name__; log(it["name"], "attach failed", type(e).__name__)
        if it.get("parts") and len(it["parts"]) > 1:   # owner 28 Nov 20:35: send in parts, Meta answers OK k/N, full answer after the last
            P = it["parts"]; n = len(P)
            for k, part in enumerate(P, 1):
                head = (f"I will send one task in {n} parts. After each part reply only: OK {k}/{n}. After part {n}, do the whole task.\n\n" if k == 1 else "")
                tail = (f"\n\nThat was part {n}/{n}, the last part. Now do the whole task exactly as instructed." if k == n else f"\n\n(part {k}/{n} - reply only OK {k}/{n})")
                time.sleep(1.5); ed.click(); pg.keyboard.insert_text(head + part + tail); time.sleep(2)
                try:
                    if not pg.evaluate(JS_SEND): pg.keyboard.press("Enter")
                except Exception: pg.keyboard.press("Enter")
                if k < n:
                    t0 = time.time()
                    while time.time() - t0 < 90:
                        time.sleep(4)
                        try:
                            if f"OK {k}/{n}" in pg.evaluate("()=>document.body.innerText"): break
                        except Exception: pass
                    ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
            it["prompt"] = P[-1]; R[it["name"]]["parts"] = n
            return pg
        time.sleep(1.5); ed.click(); pg.keyboard.insert_text(it["prompt"]); time.sleep(2.5); pg.keyboard.press("Enter")
        return pg

    def send_group(group):
        pages = []
        for it in group:
            if STOP["v"]: break
            pg = open_and_type(it)
            if pg: pages.append((it, pg))
            time.sleep(random.uniform(1, 2))
        t = time.time(); resend = 0
        while time.time() - t < 60:
            waiting = [(it, pg) for it, pg in pages if pg.url.rstrip("/") == BASE]
            if not waiting: break
            if time.time() - t > 12 * (resend + 1) and resend < 3:
                resend += 1
                for it, pg in waiting:
                    try:
                        if not pg.evaluate(JS_SEND): pg.keyboard.press("Enter")
                    except Exception: pass
            time.sleep(1)
        for it, pg in pages:
            url = pg.url if pg.url.rstrip("/") != BASE else None
            if url:
                it["chat"] = url; it["sent_t"] = time.time(); R[it["name"]].update({"state": "sent", "sent_after_min": round((time.time() - it["claimed_t"]) / 60, 1)})
                put(it["out"] + "chat.json", json.dumps({"chat": url, "account": ACCOUNT}), "application/json"); save_item(it); CNT["sent"] += 1; log(it["name"], "SENT")
            else:
                try: body = pg.evaluate(JS_PAGE).lower()[-600:]
                except Exception: body = ""
                set_state(it, "NOT SENT" + (" (limit/login/check words on page)" if any(k in body for k in LIMIT_WORDS) else ""), pg)
            close(pg)

    def finish(it, pg, stable, ans):
        r = R[it["name"]]; r["stable"] = stable
        if it.get("pipe"): it["answer"] = ans   # pipeline step answers stay in memory for the next step
        try: full = pg.evaluate(JS_PAGE)
        except Exception: full = ""
        try: links = pg.evaluate("(snip)=>{window.__links=[1]; (" + JS_ANSWER + ")(snip); return window.__links;}", snip(it))
        except Exception: links = []
        put(it["out"] + "page_full.txt", full); put(it["out"] + "answer.md", ans); put(it["out"] + "links.json", json.dumps(links, ensure_ascii=False), "application/json")
        m = re.search(r"Answered with (\d+) sub-?agents", full or "", re.I)
        try:   # every link on the page outside the answer text = the Steps / Sources panel; saved for fact-checking
            src = pg.evaluate(JS_SOURCES)
            put(it["out"] + "sources.json", json.dumps(src, ensure_ascii=False), "application/json"); r["sources"] = len(src)
        except Exception: pass
        r.update({"anchor_links": len(links), "chars": len(ans), "answer_after_min": round((time.time() - it["sent_t"]) / 60, 1),
                  "subagents": int(m.group(1)) if m else 0, "thinking_shown": bool(re.search(r"Show thinking|Thought for", full or ""))})
        if len(ans) < 300:
            # look for limit words OUTSIDE our own prompt text (27 Nov 18:25: the prompt itself contains "limit" / "log in" -> false account stops)
            page = (full or "").lower()
            for chunk in re.split(r"\n\s*\n", it["prompt"].lower()):
                if len(chunk) > 40: page = page.replace(chunk.strip(), " ")
            lim = any(k in page[-1500:] for k in LIMIT_WORDS)
            set_state(it, "SHORT/NO ANSWER" + (" (limit/login words)" if lim else " (no answer yet; prompt shown, nothing written)"), pg)
        else: set_state(it, "DONE" if stable else "DONE (hit max time, may be cut)")

    def collect_group(group):
        tabs = []
        for it in group:
            pg = None
            try:
                pg = ctx.new_page(); pg.set_default_timeout(90000); pg.goto(it["chat"], wait_until="commit", timeout=120000)   # 30 Nov owner 'faster': all tabs load in parallel
                tabs.append((it, pg))
            except Exception as e: log(it["name"], "collect retry", type(e).__name__); close(pg)
        ok = []
        for it, pg in tabs:
            try:
                pg.wait_for_load_state("domcontentloaded", timeout=120000)
                if re.search(r"login|checkpoint|two_step|recover", pg.url, re.I): set_state(it, "LOGGED OUT / CHECKPOINT (url)", pg); close(pg); continue
                ok.append((it, pg))
            except Exception as e: log(it["name"], "collect retry", type(e).__name__); close(pg)
        tabs = ok
        time.sleep(6)
        first = {}
        for it, pg in tabs:
            try: first[it["name"]] = (pg.evaluate(JS_ANSWER, snip(it)), pg.evaluate(JS_BUSY))
            except Exception: first[it["name"]] = ("", True)
        time.sleep(15)
        for it, pg in tabs:
            try: ans = pg.evaluate(JS_ANSWER, snip(it)); busy = pg.evaluate(JS_BUSY)
            except Exception: ans, busy = "", True
            a0, b0 = first[it["name"]]; n, prev = len(ans), it.get("prev_len", -1)
            stable = n > 200 and n == len(a0) and not busy and not b0   # owner 28 Nov 21:00 faster: two identical reads 15 s apart (was: also the previous pass)
            if stable:
                try: more = pg.evaluate(JS_MORE)
                except Exception: more = 0
                if more and it.get("clicks", 0) < 5: it["clicks"] = it.get("clicks", 0) + more; stable = False
            it["prev_len"] = n
            # owner 28 Nov 17:20: Meta sometimes shows only the spinning logo and never answers -> ask once more IN THE SAME CHAT before giving up
            if not stable and n < 50 and not it.get("nudged") and time.time() - it["sent_t"] > 3 * 60:   # owner 28 Nov 18:13: a short follow-up makes Meta answer at once (spinner counts as busy, so no busy check)
                try:
                    ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
                    ed.click(); time.sleep(0.8); pg.keyboard.insert_text("Could you please reply"); time.sleep(1.5)
                    sent = False
                    for _ in range(3):   # 28 Nov 19:20: Enter alone did not send -> click Meta's Send button, then check the text is in the chat
                        try:
                            if not pg.evaluate(JS_SEND): pg.keyboard.press("Enter")
                        except Exception: pg.keyboard.press("Enter")
                        time.sleep(4)
                        try: sent = pg.evaluate("()=>[...document.querySelectorAll('div,span,p')].some(e=>e.children.length==0 && (e.innerText||'').trim()==='Could you please reply')")
                        except Exception: sent = False
                        if sent: break
                    it["nudged"] = time.time(); R[it["name"]]["nudged"] = "sent" if sent else "typed, not confirmed"; log(it["name"], "NUDGED", "sent" if sent else "NOT CONFIRMED")
                except Exception as e: log(it["name"], "nudge failed", type(e).__name__)
            if it.get("nudged") and not stable and time.time() - it["nudged"] < 8 * 60 and time.time() - it["sent_t"] > 60 * it.get("max_min", 15):
                close(pg); continue   # give the re-asked chat up to 8 more minutes
            if stable: finish(it, pg, True, ans)
            elif time.time() - it["sent_t"] > 60 * it.get("max_min", 15): finish(it, pg, False, ans)
            if not it.get("finished"): it["next_check"] = time.time() + 45
            close(pg)

    def claim():
        new = []
        try: objs = S3.list_objects_v2(Bucket=B, Prefix=INBOX).get("Contents", [])
        except Exception: objs = []
        for o in sorted(objs, key=lambda o: o["Key"]):
            b = get(o["Key"])
            try: S3.delete_object(Bucket=B, Key=o["Key"])
            except Exception: continue
            if not b: continue
            it = json.loads(b); it["claimed_t"] = time.time()
            R[it["name"]] = {"name": it["name"], "account": ACCOUNT, "state": "started", "worker": CFG.get("name")}
            if it.get("pipeline"):   # director-style pipeline: never sent itself, its steps become child items
                try: pipe_claim(it); CNT["claimed"] += 1
                except Exception as e:
                    log(it["name"], "pipeline error", type(e).__name__); R[it["name"]]["state"] = "PIPELINE FAILED (bad item " + type(e).__name__ + ")"; save_item(it)
                continue
            if it.get("chat"): it["sent_t"] = time.time() - 120; R[it["name"]]["state"] = "sent"   # collect-only item
            ITEMS[it["name"]] = it; new.append(it); CNT["claimed"] += 1
        return new

    log("worker", CFG.get("name"), "account", ACCOUNT, "tabs", TABS); heartbeat({"phase": "start"})
    last_collect = 0; last_act = time.time(); IDLE = 60 * CFG.get("idle_min", 20)
    while True:
        if claiming():
            got = claim()
            if got: last_act = time.time()
            fresh = [it for it in got if not it.get("chat")]
            for i in range(0, len(fresh), TABS):
                if STOP["v"]: break
                send_group(fresh[i:i + TABS]); heartbeat({"phase": "sending"})
            for it in fresh:
                if not it.get("chat") and R[it["name"]]["state"] == "started": set_state(it, "NOT STARTED (account stop: " + STOP["v"] + ")")
        for _g in range(2):   # pipeline steps (2 tab groups per pass, then collect): sent whether or not this worker still claims new items
            if not SENDQ or STOP["v"]: break
            grp = SENDQ[:TABS]; del SENDQ[:TABS]; last_act = time.time()
            send_group(grp); heartbeat({"phase": "sending pipeline steps"})
        if STOP["v"]: break
        now_ = time.time()   # 30 Nov owner 'faster': Meta answers in ~2-3 min -> first look after 90 s, re-look every 45 s, oldest first, 2 groups per pass
        due = sorted([it for it in ITEMS.values() if it.get("chat") and not it.get("finished") and now_ - it["sent_t"] > 90 and it.get("next_check", 0) <= now_],
                     key=lambda x: x["sent_t"])
        if due and time.time() - last_collect > 10:
            last_collect = time.time()
            for i in range(0, min(len(due), 2 * TABS), TABS):
                collect_group(due[i:i + TABS])
                if STOP["v"]: break
        try: pipe_tick()
        except Exception as e: log("pipe_tick error", type(e).__name__, str(e)[:120])
        heartbeat()
        open_ = [it for it in ITEMS.values() if not it.get("finished")] + [P for P in PIPES.values() if not P.get("finished")]
        if open_: last_act = time.time()
        if not claiming() and not open_: break
        if not open_ and time.time() - last_act > IDLE: log("idle", CFG.get("idle_min", 20), "min: exit"); break
        if time.time() - T0 > HARD: break
        time.sleep(random.uniform(2, 4))
    for it in ITEMS.values():
        if not it.get("finished"):
            R[it["name"]]["state"] = "SENT, NOT COLLECTED" if it.get("chat") else "NOT STARTED (worker exit)"; save_item(it)
    for P in PIPES.values():   # an unfinished pipeline goes back to the lane as not started (requeued, no attempt used)
        if not P.get("finished"):
            R[P["it"]["name"]]["state"] = "NOT STARTED (worker exit, pipeline at step " + str(P["si"] + 1) + ")"; R[P["it"]["name"]]["pipeline"] = P["sum"]; save_item(P["it"])
    heartbeat({"exited": True})
    log("worker end", CNT, "minutes", round((time.time() - T0) / 60, 1), "stop", STOP["v"][:60])
    br.close()
