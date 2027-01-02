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
import json, os, re, sys, time, random
# 6 Dec 2026 owner: PUBLIC_LOG=1 (set by the night-runner PUBLIC repo workflow) -> the log shows COUNTS ONLY: no job names (= reel names),
# no account/session file, no worker/cfg name, no exception text (Playwright/boto messages can carry chat URLs or R2 keys).
# Without PUBLIC_LOG the log is exactly as before.
PUBLIC = os.environ.get("PUBLIC_LOG") == "1"
if PUBLIC: sys.excepthook = lambda t_, v_, tb_: print("worker error", t_.__name__, flush=True)

def short_ok(prompt, ans):   # 7 Dec 2026 owner: a short reply is a REAL answer when the prompt asked for a few KEY lines (1-line translation fixes were thrown away as "no answer")
    try:
        sec = prompt.split("LINES (KEY | EN | OLD):", 1)[1].split("CONTEXT", 1)[0] if "LINES (KEY | EN | OLD):" in prompt else ""
        keys = re.findall(r"^([A-Z][A-Z0-9_]*) \| EN:", sec, re.M)
        a = (ans or "").strip()
        if not keys or "| EN:" in a or not re.search(r"DONE[\s.!]*$", a): return False
        return all(re.search(r"^\s*" + k + r"\s*:", a, re.M) for k in keys)
    except Exception: return False

# 23 Dec 2026 owner: R2 is never used. Config, login and all job files come from Google Drive only.
exec(open("drive_only.py", encoding="utf-8").read()); B = "drive"
CFG = json.loads(boot_get(sys.argv[1])); S3 = LaneS3(None, CFG.get("folder")); CFG["race"] = False
# owner 5 Dec 13:40 RACE: the same worker cfg is started on GitHub + Kaggle accounts at once. The FIRST host to get here claims it
# (R2 write that only succeeds if nobody wrote it before) and runs; every other copy exits HERE - before the browser opens, so one
# Meta account is never logged in twice.
if CFG.get("race"):
    try:
        S3.head_object(Bucket=B, Key=CFG["dir"] + "STOP_" + CFG["name"]); print("race cancelled by lane", "" if PUBLIC else CFG["name"], flush=True); sys.exit(0)
    except SystemExit: raise
    except Exception: pass
    try: S3.put_object(Bucket=B, Key=CFG["dir"] + "race_" + CFG["name"] + ".claim", Body=os.environ.get("RACER", "github").encode(), IfNoneMatch="*")
    except Exception as e:
        if "PreconditionFailed" in str(e) or "412" in str(e): print("race lost - another host already runs", "" if PUBLIC else CFG["name"], flush=True); sys.exit(0)
        raise
# owner 5 Dec 16:05: a Kaggle winner uses the WHOLE Kaggle session (~11 h of the 12 h cap) and never quits for being idle
if os.environ.get("RACER", "").startswith("kaggle"): CFG.update(max_min=630, hard_min=650, idle_min=600)
# owner 28 Nov: Meta 4 allowed for text too (was: assert "session_4" not in CFG["session"], "Meta 4 is never u)
T0 = time.time(); TABS = max(1, int(CFG.get("tabs") or 10)); DIR = CFG["dir"]; INBOX = DIR + "inbox/"
SOFT, HARD = 60 * CFG.get("max_min", 285), 60 * CFG.get("hard_min", 305)
ACCOUNT = CFG["session"].rsplit("/", 1)[-1]; BASE = "https://www.meta.ai"
# owner 2 Dec 2026 "speed it up": FAST = parallel tab loading, claim only 2 groups at a time, quicker re-checks. Test on Meta 8 first.
# 28 Dec 10:20 "two hands": one browser did everything one after another (send, then look, then send), about 23 s for each answer. On the accounts in HANDS a second process of the SAME worker runs beside it:
# each takes its own half of the inbox (by name) with HALF of the tabs, so the account never has more than 20 tabs open. Hand 0 writes the heartbeat for both.
import zlib, subprocess
HANDS = True;   # 28 Dec 10:36: two browsers gave 5-6 answers a minute, one gave 3.1 -> everyone except the six timed ones (still being compared)
HAND = int(os.environ.get("HAND", "0")); KID = None; HF = "/tmp/hand1.json"; HE = "/tmp/hands_end"
# 2 Jan 2027 08:20 owner "60 workers x 20 tabs must be faster": measured 11 s to send + 5 s per look, one after another in each hand, idle 2% -> NH hands share the same 20 tabs (4 x 5)
NH = max(2, min(5, int(CFG.get("hands") or 4))); KIDS = {}
def kid(h): return subprocess.Popen([sys.executable, *sys.argv], env={**os.environ, "HAND": str(h)})
def hf(h): return "/tmp/hand%d.json" % h
if HANDS:
    TABS = max(1, TABS // NH)
    if HAND == 0: KIDS = {h: kid(h) for h in range(1, NH)}; KID = KIDS[1]
    else: time.sleep(25 * HAND)   # 2 Jan: four browsers starting together overloaded the computer and the first questions failed
def mine_(key):
    h = zlib.crc32(key.rsplit("/", 1)[-1].encode()) % NH
    return not HANDS or h == HAND or (HAND == 0 and KIDS[h].poll() is not None)   # the share of a dead hand goes to hand 0
def hand_notes():
    o = []
    for h in KIDS:
        try: o.append(json.load(open(hf(h))))
        except Exception: pass
    return o
QUICK = bool(CFG.get("quick"))   # 27 Dec: shorter waits while sending, 4 accounts first; without the flag nothing changes
FAST = CFG.get("fast", True)   # 2 Dec 06:40: Meta 8 test = 52 done vs 24 on Meta 9 (same 10 tabs), 0 failures -> all accounts
# 28 Dec 10:45 owner: come back when the answer can really be there (short questions early, long ones later) and fill the gap with new questions. TIMED accounts also save their files in the background:
# every answer means 4-5 small files on Drive, about 1 s each, and the browser stood still meanwhile. One writer, in order, with its own connection.
TIMED = False; PT = {"send": 0.0, "look": 0.0, "idle": 0.0, "looks": 0, "nudges": 0}
import queue, threading
WQ = queue.Queue()
def _writer():
    s3 = LaneS3(None, CFG.get("folder"))
    while True:
        kw = WQ.get()
        for t_ in range(5):
            try: s3.put_object(**kw); break
            except Exception as e:
                if t_ == 4: print(time.strftime("%H:%M:%S"), "background save failed", type(e).__name__, flush=True)
                time.sleep(3 * (t_ + 1))
        WQ.task_done()
if TIMED: threading.Thread(target=_writer, daemon=True).start()
def put(k, body, ct="text/plain; charset=utf-8"): (S3.put_object if not TIMED else lambda **kw: WQ.put(kw))(Bucket=B, Key=k, Body=body if isinstance(body, bytes) else body.encode("utf-8"), ContentType=ct)
def get(k):
    try: return S3.get_object(Bucket=B, Key=k)["Body"].read()
    except Exception: return None
_EV = {}; _EV_T = [time.time()]
def log(*a):
    if not PUBLIC: print(time.strftime("%H:%M:%S"), *a, flush=True); return
    if len(a) >= 2 and isinstance(a[0], str) and a[0] in R:   # per-item line (a[0] = job name): count it, print totals every 5 min
        ev = str(a[1]) + (" " + str(a[2]).split(" (")[0][:30] if str(a[1]) == "STATE" and len(a) > 2 else "")
        _EV[ev] = _EV.get(ev, 0) + 1
        if time.time() - _EV_T[0] >= 300: _ev_flush()
        return
    if a and a[0] == "worker": a = ("worker start", "tabs", TABS)
    if a and a[0] == "worker end": _ev_flush()
    print(time.strftime("%H:%M:%S"), *a, flush=True)
def _ev_flush():
    _EV_T[0] = time.time()
    if _EV: print(time.strftime("%H:%M:%S"), "events", json.dumps(_EV, sort_keys=True), "counts", json.dumps(CNT), flush=True); _EV.clear()
STATE = f"/tmp/meta_state{HAND}.json"; open(STATE, "wb").write(get(CFG["session"]))
from playwright.sync_api import sync_playwright
LIMIT_WORDS = ["reached your limit", "reached the limit", "message limit", "usage limit", "rate limit", "limit reached", "daily limit",
               "try again later", "log in", "suspicious", "confirm your identity", "checkpoint", "too many requests", "too many messages", "slow down"]   # 15 Dec: plain "too many" matched Meta's own answers
# 1 Dec 2026: "browsing is temporarily limited" = Meta web-search cooldown on this account, NOT a login/usage stop (it used to stop the whole worker)
BROWSE_LIMIT = re.compile(r"browsing (is|has been) (temporarily )?limited|web browsing is limited|browsing hit a temporary limit|could not open the (file )?link because browsing", re.I)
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
# ---- 10 Dec 2026 owner: FOLLOW-UP INTO A SAVED CHAT (item key "followup": <chat url>). Same conversation, tab closed between turns. ----
# In a long chat JS_ANSWER (largest block without the prompt) returns an older answer, and long prompts are collapsed behind
# "Expand message". So: take the text AFTER the LAST occurrence of this prompt's first words; if the prompt's last words are
# visible, start after them.
JS_AFTER = r"""([head, tail, plen])=>{
 const root=document.querySelector('main')||document.body; const raw=root.innerText||'';
 const rx=s=>new RegExp(s.trim().split(/\s+/).map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('\\s+'),'g');
 let m, last=null; const rh=rx(head); while((m=rh.exec(raw))!==null){ last=m; if(m.index===rh.lastIndex) rh.lastIndex++; }
 if(!last) return '';
 let seg=raw.slice(last.index+last[0].length);
 // 26 Dec: an answer that repeats the prompt's last words was cut down to 'DONE' -> take the FIRST match at the prompt's real end
 const nl=s=>s.replace(/\s+/g,'').length;
 let lt=null, hit=false; const rt=rx(tail); while((m=rt.exec(seg))!==null){ lt=m; if(plen && nl(seg.slice(0,m.index+m[0].length))>=plen*0.97){ hit=true; break; } if(m.index===rt.lastIndex) rt.lastIndex++; }
 if(plen && !hit && seg.slice(0,600).includes('Expand message')) lt=null;
 if(lt) seg=seg.slice(lt.index+lt[0].length);
 else { const i=seg.indexOf('Expand message'); if(i>=0 && i<600) seg=seg.slice(i+14); }
 return seg.replace(/\n\s*(Ask Meta AI|Ask anything)[^\n]*[\s\S]*$/,'').trim();
}"""
# how many times this prompt's first words are in the chat, not counting text still sitting in the composer (0 while it is unsent)
JS_FU_COUNT = r"""(head)=>{
 const ed=document.querySelector('[data-lexical-editor],[contenteditable="true"],textarea');
 const et=ed?((ed.innerText||ed.value||'')+''):''; if(et.trim().length>5) return -1;
 const raw=(document.querySelector('main')||document.body).innerText||'';
 const rx=new RegExp(head.trim().split(/\s+/).map(w=>w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('\\s+'),'g');
 let c=0, m; while((m=rx.exec(raw))!==null){ c++; if(m.index===rx.lastIndex) rx.lastIndex++; } return c;
}"""
ACC_FAST = re.sub(r"\D", "", ACCOUNT) in ("24", "25", "26")   # 10 Dec staged roll-out of the fast follow-up sender
def fu_head(it): return " ".join(it["prompt"].split()[:8])
def fu_tail(it): return " ".join(it["prompt"].split()[-8:])
def fu_len(it): return max(0, len("".join(it["prompt"].split())) - len("".join(it["prompt"].split()[:8])))
def read_ans(pg, it):
    if it.get("followup"): return pg.evaluate(JS_AFTER, [fu_head(it), fu_tail(it), fu_len(it)])
    return pg.evaluate(JS_ANSWER, snip(it))
NUDGE_RX = r"(?m)^\s*(?:Could you please reply|Hello, are you there\? Could you please reply to my previous message now\?[^\n]*)\s*$"
def whole_piece(t, tail):   # 28 Dec: "FAULT | NONE / FLOW | 9 / DONE" was a complete answer, but our own "Could you please reply" buried it under "Yes, I'm here" and it was thrown away. Look between our own pushes and take the first complete piece
    for g in re.split(NUDGE_RX, t or ""):
        g = re.sub(r"^\s*(Today\s*)*(Show thinking\s*)?", "", g).strip(); g = re.sub(r"(\n\s*Today)+\s*$", "", g).strip()
        if 4 <= len(g) <= 1200 and re.search(r"(?:^|\n)[\s*_#]*DONE[\s*_.!]*$", g) and tail not in " ".join(g.split()): return g
    return ""
def short_line(it, ans):   # 2 Jan 2027: "NO FIX ... exactly. DONE" in ONE line was a complete answer, but it held a tab 50 min and was thrown away. The block must carry Meta's own "Show thinking", so it can never be our order
    if it.get("need") != "DONE" or it.get("kind") == "clip" or it.get("followup") or len(ans or "") > 1200: return ""
    m = re.match(r"^\s*(?:Today\s*)*Show thinking\s*([\s\S]*?)\s*$", ans or "")
    g = m[1].strip() if m else ""
    return g if len(g) >= 4 and re.search(r"\bDONE[\s*_.!]*$", g) and "Could you please reply" not in g else ""
def short_done(pg, it, busy):   # 17 Dec: a short complete answer ("NOTHING / DONE", one corrected line) was held until max_min, or the chat title was saved instead of it
    if busy or it.get("need") != "DONE" or it.get("kind") == "clip": return ""
    try: return whole_piece(pg.evaluate(JS_AFTER, [fu_head(it), fu_tail(it), fu_len(it)]), fu_tail(it))
    except Exception: return ""
def fu_done(it, ans): return bool(it.get("followup") and it.get("need") and it["need"] in (ans or "")[-600:])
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
            # 1 Dec 2026: the old filter matched the WHOLE popup ("Instant / Answers right away / Thinking / ...") -> the click hit nothing and
            # 784 jobs on 1 Dec stayed in slow Thinking mode. Click the exact option text (smallest visible element), never the box.
            try:
                opt = pg.get_by_text(re.compile(r"^\s*" + want + r"\s*$", re.I))
                for i in range(min(opt.count(), 8)):
                    e = opt.nth(i)
                    if e.is_visible():
                        got = (e.inner_text() or "")[:40]; e.click(timeout=3000); break
            except Exception: got = ""
            if not got:
                try:
                    loc = pg.locator("[role=menuitem],[role=option],[role=menuitemradio],[role=radio],button,li,div[role]").filter(has_text=re.compile(r"^\s*" + want, re.I))
                    best = None
                    for i in range(min(loc.count(), 12)):
                        e = loc.nth(i)
                        if e.is_visible():
                            tx = e.inner_text() or ""
                            if not re.search("thinking|reasons", tx, re.I) and (best is None or len(tx) < best[0]): best = (len(tx), e, tx)
                    if best: got = best[2][:40]; best[1].click(timeout=3000)
                except Exception: got = ""
            if not got: got = pg.evaluate(JS_CLICK_TEXT, r"^" + want + r"\s*$")
            time.sleep(1.5); r["mode_clicked"] = got
            try: pg.keyboard.press("Escape")
            except Exception: pass
            after = pg.evaluate(JS_MODES)
            if after and not any(re.match(want, x, re.I) for x in after):   # 1 Dec: keyboard fallback (open picker, Home = first option = Instant, Enter)
                try:
                    pg.locator("button,[role=button],[role=combobox]").filter(has_text=re.compile(r"^\s*" + re.escape(after[0]) + r"\s*$", re.I)).first.click(timeout=4000)
                    time.sleep(1); pg.keyboard.press("Home"); pg.keyboard.press("Enter"); time.sleep(1.5); after = pg.evaluate(JS_MODES); r["mode_kbd"] = True
                except Exception: pass
            r["mode_after"] = after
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
INLINE_MAX = 60000   # characters pasted in one message; bigger texts are pasted in parts (1 Dec: never attach)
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
    if not STOP["v"] and re.search(r"LOGGED OUT|CHECKPOINT|NO PROMPT BOX|limit/login", st, re.I): STOP["v"] = st   # 17 Dec: keep the FIRST reason; it was overwritten by "NOT STARTED (account stop: ..." again and again, so the boss never saw the real reason and never switched the account back on (15 and 23 were off for a week)   # 1 Dec: was any "limit" (also matched "browsing limited")
    if not st.startswith(("sent", "started")): it["finished"] = True; CNT["done" if st.startswith("DONE") else "failed"] += 1
    save_item(it)
def close(pg):
    try: pg and pg.close()
    except Exception: pass
def heartbeat(extra=None):
    hb = {"t": time.time(), "at": time.strftime("%F %T"), "minutes": round((time.time() - T0) / 60, 1), "account": ACCOUNT, "tabs": TABS,
          "open": sum(1 for it in ITEMS.values() if not it.get("finished")), **CNT, "account_stop": STOP["v"], "claiming": claiming()}
    hb["name"] = CFG.get("name"); hb["fu"] = 2 if (CFG.get("fu_fast") or ACC_FAST) else 1
    if CLIPS_ON: hb.update(clips=1, clip_off=CLIP["off"])   # 6 Dec clips: lane feeds clip jobs ONLY to a worker that reports clips=1
    if extra: hb.update(extra)
    hb["pt"] = {k_: round(v_) for k_, v_ in PT.items()}; hb["timed"] = TIMED; hb["late"] = LATE; hb["wq"] = WQ.qsize()
    if HANDS and HAND:
        json.dump(hb, open(hf(HAND) + "t", "w")); os.replace(hf(HAND) + "t", hf(HAND)); return
    for h1 in hand_notes():
        for k_ in ("open", "claimed", "sent", "done", "failed"): hb[k_] = hb.get(k_, 0) + h1.get(k_, 0)
        hb.setdefault("by_hand", []).append(h1.get("done", 0)); hb["account_stop"] = hb["account_stop"] or h1.get("account_stop", "")
        if h1.get("account_stop") and not STOP["v"]: STOP["v"] = h1["account_stop"]
    if KIDS: hb["tabs"] = NH * TABS; hb["hands"] = NH
    if hb["account_stop"]: hb["claiming"] = False
    try: hb["load"] = os.getloadavg()[0]; hb["mem_free_mb"] = int(re.search(r"MemAvailable:\s+(\d+)", open("/proc/meminfo").read())[1]) // 1024
    except Exception: pass
    put(DIR + "hb_" + CFG.get("name", "x") + ".json", json.dumps(hb), "application/json")   # one heartbeat file per worker run
# 28 Dec 2026 owner: "send, close, come back after about 5 minutes". Measured on 7500 answers: normal answers need 5-8 min (short kinds 3-5), but every chat was reopened after 1 min and half of them got "Could you please reply" at 3 min.
CALM = False   # 28 Dec 09:30: coming back after about 5 minutes gave 2.4 to 2.8 answers a minute, coming back after 1 minute 3.0 (same 13 minutes, 37 workers)
QUICK = QUICK or re.sub(r"\D", "", ACCOUNT) in ("1", "2", "7", "10", "22", "23", "27", "30")   # 28 Dec 08:35: eight more with both
FIRST = {"le1": 165, "lj1": 165, "ct1": 200, "st4": 220, "ho2": 180, "le2": 200, "lj2": 260, "ch1": 300, "la1": 330, "la2": 360, "la3": 400, "fi2": 330, "sa1": 300, "sa2": 340, "sa3": 340, "sc1": 400, "sc2": 380, "sc3": 440}   # a little before the fastest answers of 3700 measured ones
LATE = int(re.sub(r"\D", "", ACCOUNT) or 0) % 2 == 1   # 28 Dec 18:50: long questions (whole film to read) never answered before 4.2 min and ALL of 80 got the reminder at 3 min, so the looks at 1 and 2 min found nothing. Odd accounts: first look at 3 min (reminder at once), next look 1 min later. Even accounts as before, to compare
def is_long(it): return bool(re.match(r"(la|lb|fi|ch|sc|sa)\d", it["name"]))
SLOW = re.compile(r'(gt|gc|mq)_')   # 1 Jan 2027 owner: come back when the answer is there. Measured: 5% are ready at 4.2 min, half at 7.8 min; looking after 1 min made 43% of the looks useless
def first_look(it):
    if SLOW.match(it['name']) and CFG.get('first_s'): return CFG['first_s'] if not it.get('nudged') else 60
    if TIMED: return 60 if it.get("nudged") else FIRST.get(it["name"][:3], 200)
    if LATE and is_long(it) and not it.get("nudged"): return 182
    return first_look_(it)
def first_look_(it): return (200 if re.match(r"(st4|le1|lj1|fl2|ho2)", it["name"]) else 285) if CALM and not it.get("nudged") else 60
def nudge_at(it): return CFG.get('nudge_s', 480) if SLOW.match(it['name']) and CFG.get('first_s') else FIRST.get(it["name"][:3], 200) if TIMED else 60 * min(8.5, 0.6 * it.get("max_min", 15)) if CALM else 180
def claiming(): return not STOP["v"] and not os.path.exists(HE) and time.time() - T0 < SOFT and get(DIR + "STOP_ALL") is None and get(DIR + "STOP_" + CFG.get("name", "")) is None

# ---------------- 6 Dec 2026 owner: CLIP jobs on the SAME text worker (Meta 10-22 only; lane.py decides who gets them) ----------------
# Inbox item {"kind": "clip", "name", "prompt", "out", "max_min", "clip": {id, reel, key, shot, sec, ref_image_r2_key|null}, "chat"?}
#   send   : tab-closing method; optional reference picture via input[type=file] (+12 s), prompt, Enter, chat link, 8 s, close the tab.
#   collect: reopen the chat, read the <video> src (the bytes are never loaded: mp4 requests stay aborted) -> PRIVATE R2
#            s2work/clips/links/<clip id>.json {src, chat, t, account, job}; the dileep143 downloader fetches it at once (links expire).
#   quota / no-video reply -> R2 s2work/clips/accounts/<n>.json (CLIP_LIMITED + until / NO_VIDEO); this worker stops taking clip
#            jobs (they come back as "CLIP OFF" -> lane requeues them elsewhere) and keeps doing TEXT. Clip states never contain the words
#            the text side treats as an account stop, so a clip reply can never stop the text worker.
# Only active when the cfg says "clips": true (lane sets it for Meta 10-22). Without clip items the text path is unchanged.
CLIPS_ON = bool(CFG.get("clips"))
try: ACC_N = int(re.search(r"/w(\d+)/?$", DIR).group(1))
except Exception: ACC_N = 0
CLIP = {"off": "", "strikes": 0}
P_LINKS, P_CACC = "s2work/clips/links/", "s2work/clips/accounts/"
CLIP_QUOTA_H = float(CFG.get("clip_quota_h", 24))   # META_RULEBOOK D06: video limit resets in < 24 h; lane probes with ONE clip after `until`
CLIP_FIRST_S, CLIP_RELOOK_S, CLIP_IMG_STRIKES = 120, 60, 3
# same patterns as clip/clip_worker.py classify() (keep in step)
C_QUOTA = re.compile(r"reached (your|the) (daily |video |usage )?limit|limit (reached|for (today|videos?))|daily limit|usage limit|"
                     r"try again (tomorrow|later|in \d+ (hours?|minutes?))|come back tomorrow|create more media with ai tomorrow|too many (requests|videos|messages)|slow down|"
                     r"against the rules|temporarily (blocked|restricted)|out of (video )?(credits|generations)|\bquota\b", re.I)
C_NOVIDEO = re.compile(r"(can.?t|cannot|unable to|not able to|don.?t have the ability to) (create|make|generate|produce) (videos|video clips|animations)\b|"
                       r"video (generation|creation|feature)s? (is |are )?(not|n.?t) (available|supported|enabled)|"
                       r"(isn.?t|is not|not yet) available for your account|"
                       r"i can only (create|make|generate) (images|pictures|photos)", re.I)
C_REFUSED = re.compile(r"(can.?t|cannot|won.?t|unable to|not able to) (help with|create|make|generate) (that|this)|"
                       r"against (our|my|meta.?s) (policies|policy|guidelines)|violates?|not allowed to (create|generate)", re.I)
def c_strip(page, prompt):
    p = page or ""
    for chunk in re.split(r"\n\s*\n|(?<=[.!?])\s+", prompt or ""):
        if len(chunk.strip()) > 25: p = p.replace(chunk.strip(), " ")
    return p
C_COUNTRY = re.compile(r"(isn.?t|is not|not yet|not) (yet )?available (yet )?in your (country|region)", re.I)   # D10: the RUNNER's region, not the account -> retry
def c_classify(page, prompt):
    """-> quota | no_video | refused | '' ; only the last 1500 chars of the page after our own prompt is removed (D13)."""
    t = c_strip(page, prompt)[-1500:]
    if C_COUNTRY.search(t): return "country"
    for kind, rx in (("quota", C_QUOTA), ("no_video", C_NOVIDEO), ("refused", C_REFUSED)):
        if rx.search(t): return kind
    return ""
JS_MEDIA = """()=>{const v=[...document.querySelectorAll('video')].map(e=>e.currentSrc||e.src||(e.querySelector('source')||{}).src||'');
  const https=[...new Set(v.filter(x=>/^https?:/.test(x)))]; https.sort((a,b)=>(/fbcdn|scontent/.test(b)?1:0)-(/fbcdn|scontent/.test(a)?1:0));
  return {videos:https, blobs:v.filter(x=>/^blob:/.test(x)).length,
          images:[...document.querySelectorAll('main img')].filter(e=>e.naturalWidth>=400 && /fbcdn|scontent/.test(e.currentSrc||e.src||'')).length};}"""
def clip_acc_read():
    try: return json.loads(get(P_CACC + f"{ACC_N}.json") or b"{}")
    except Exception: return {}
def clip_acc_check():
    """at start: an account already marked NO_VIDEO / LOGGED_OUT, or CLIP_LIMITED until a later time, takes no clip jobs."""
    if not CLIPS_ON: return
    st = clip_acc_read()
    if st.get("state") in ("NO_VIDEO", "LOGGED_OUT"): CLIP["off"] = st["state"]
    elif st.get("state") == "CLIP_LIMITED" and float(st.get("until") or 0) > time.time(): CLIP["off"] = "CLIP_LIMITED"
def clip_acc_mark(kind):
    """read-merge-write the clip account file; an existing NO_VIDEO / LOGGED_OUT drop is never downgraded."""
    if CLIP["off"]: return
    st = clip_acc_read(); now = time.time()
    if st.get("state") in ("NO_VIDEO", "LOGGED_OUT"): CLIP["off"] = st["state"]; return
    st.update(account=ACC_N, t=now, at=time.strftime("%F %T"), by="meta_worker", worker=CFG.get("name"), reason=kind, dropped_at=time.strftime("%F %T"))
    if kind == "no_video": st["state"] = "NO_VIDEO"; st.pop("until", None)
    else: st["state"] = "CLIP_LIMITED"; st["until"] = now + CLIP_QUOTA_H * 3600
    try: put(P_CACC + f"{ACC_N}.json", json.dumps(st), "application/json")
    except Exception: pass
    CLIP["off"] = st["state"]; log("clip account mark", st["state"])
def clip_state(it, st, pg=None, ok=False):
    """final state of a clip item (never routed through set_state: its stop words would end the TEXT worker)."""
    R[it["name"]]["state"] = st; log(it["name"], "STATE", st)
    if pg is not None and not ok: evidence(pg, it)
    it["finished"] = True; k = "clip_ok" if ok else "clip_failed"; CNT[k] = CNT.get(k, 0) + 1
    save_item(it)
clip_acc_check()

with sync_playwright() as p:
    br = p.chromium.launch(headless=True, args=["--disable-blink-features=AutomationControlled"])
    ctx = br.new_context(storage_state=STATE, viewport={"width": 1280, "height": 900}, locale="en-IN", timezone_id="Asia/Kolkata",
                         user_agent=CFG.get("ua") or None)
    ctx.route("**/*.{mp4,webm,m4s}", lambda r: r.abort())

    def open_and_type(it, pg=None):
        try:
            if pg is None:
                pg = ctx.new_page(); pg.set_default_timeout(90000)
                pg.goto(BASE + "/", wait_until="domcontentloaded", timeout=120000)
            else: pg.wait_for_load_state("domcontentloaded", timeout=120000)   # FAST: page was opened in parallel
        except Exception as e: set_state(it, "LOAD FAILED " + type(e).__name__, pg); close(pg); return None
        time.sleep(0.4 if QUICK else 1.5 if FAST else 4)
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
        if it.get("kind") == "clip": return clip_type(it, pg)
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
            if texts:   # 1 Dec 2026 OWNER: paste only, never attach - texts over INLINE_MAX are pasted in parts
                it["prompt"] = "\n\n".join(texts); it["attach"] = []; it["inline_done"] = True; R[it["name"]]["inline"] = len(it["prompt"])
                if len(it["prompt"]) > INLINE_MAX: it["method"] = "parts"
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
        time.sleep(0.5 if QUICK else 1.5); ed.click(); pg.keyboard.insert_text(it["prompt"]); time.sleep(0.8 if QUICK else 2.5); pg.keyboard.press("Enter")
        return pg

    def clip_type(it, pg):
        """clip send (clip_worker.MetaBrowser.send, proven 6 Dec on Meta 14): reference picture first (6 + 6 s), then the prompt + Enter."""
        time.sleep(1.5)
        rk = (it.get("clip") or {}).get("ref_image_r2_key")
        if rk:
            b_ = get(rk)
            if not b_: clip_state(it, "CLIP FAILED (reference picture missing in R2)"); close(pg); return None
            fp = "/tmp/clipref_" + re.sub(r"[^A-Za-z0-9_.-]", "_", it["name"]) + (os.path.splitext(rk)[1] or ".jpg"); open(fp, "wb").write(b_)
            try: pg.locator("input[type=file]").first.set_input_files([fp]); time.sleep(12); R[it["name"]]["ref"] = 1
            except Exception as e: clip_state(it, "CLIP FAILED (reference upload " + type(e).__name__ + ")", pg); close(pg); return None
        ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
        ed.click(); pg.keyboard.insert_text(it["prompt"]); time.sleep(1); pg.keyboard.press("Enter")
        return pg

    def send_group(group):
        pages = []; pre = {}
        if FAST:   # open every tab of the group at once (loads run in parallel), then type into each
            for it in group:
                try:
                    pg_ = ctx.new_page(); pg_.set_default_timeout(90000); pg_.goto(BASE + "/", wait_until="commit", timeout=120000); pre[it["name"]] = pg_
                except Exception as e: log(it["name"], "preload failed", type(e).__name__)
        for it in group:
            if STOP["v"]:
                close(pre.pop(it["name"], None)); continue
            pg = open_and_type(it, pre.pop(it["name"], None))
            if pg: pages.append((it, pg))
            time.sleep(random.uniform(0.3, 0.8) if FAST else random.uniform(1, 2))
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
        if any(it.get("kind") == "clip" for it, _ in pages): time.sleep(8)   # clips: 18 Nov fix - a chat closed too fast after sending is lost
        for it, pg in pages:
            url = pg.url if pg.url.rstrip("/") != BASE else None
            if url:
                it["chat"] = url; it["sent_t"] = time.time(); R[it["name"]].update({"state": "sent", "sent_after_min": round((time.time() - it["claimed_t"]) / 60, 1)})
                if it.get("kind") == "clip": it["next_check"] = it["sent_t"] + CLIP_FIRST_S   # first look after the ~2-min render
                put(it["out"] + "chat.json", json.dumps({"chat": url, "account": ACCOUNT}), "application/json"); save_item(it); CNT["sent"] += 1; log(it["name"], "SENT")
            elif it.get("kind") == "clip":   # never the text LIMIT_WORDS path: a video-quota page must not stop the text worker
                try: body = pg.evaluate(JS_PAGE)
                except Exception: body = ""
                k_ = c_classify(body, it["prompt"])
                if k_ in ("quota", "no_video"): clip_acc_mark(k_); clip_state(it, "CLIP OFF (" + k_ + " before send)", pg)
                else: clip_state(it, "CLIP NOT SENT", pg)
            else:
                try: body = pg.evaluate(JS_PAGE).lower()[-600:]
                except Exception: body = ""
                set_state(it, "NOT SENT" + (" (limit/login/check words on page)" if any(k in body for k in LIMIT_WORDS) else ""), pg)
            close(pg)

    def send_followups(group):
        """10 Dec: reopen each saved chat, type the next message of the same conversation, confirm it is in the chat, close the tab."""
        tabs = []
        for it in group:
            pg = None
            try:
                pg = ctx.new_page(); pg.set_default_timeout(90000); pg.goto(it["followup"], wait_until="commit", timeout=120000); tabs.append((it, pg))
            except Exception as e: set_state(it, "FOLLOWUP LOAD FAILED " + type(e).__name__); close(pg)
        for it, pg in tabs:
            if STOP["v"]:
                close(pg); continue
            try:
                pg.wait_for_load_state("domcontentloaded", timeout=120000); time.sleep(3)
                if re.search(r"login|checkpoint|two_step|recover", pg.url, re.I): set_state(it, "LOGGED OUT / CHECKPOINT (url)", pg); close(pg); continue
                ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
                ed.wait_for(state="visible", timeout=60000)
                try: before = max(0, pg.evaluate(JS_FU_COUNT, fu_head(it)))
                except Exception: before = 0
                ensure_mode(pg, it)
                time.sleep(1); ed.click(); pg.keyboard.insert_text(it["prompt"]); time.sleep(2.5)
                sent = False
                for _ in range(4):
                    try:
                        if not pg.evaluate(JS_SEND): pg.keyboard.press("Enter")
                    except Exception: pg.keyboard.press("Enter")
                    time.sleep(4)
                    try: sent = pg.evaluate(JS_FU_COUNT, fu_head(it)) > before
                    except Exception: sent = False
                    if sent: break
                if sent:
                    it["chat"] = it["followup"]; it["sent_t"] = time.time()
                    R[it["name"]].update({"state": "sent", "followup": 1, "sent_after_min": round((time.time() - it["claimed_t"]) / 60, 1)})
                    put(it["out"] + "chat.json", json.dumps({"chat": it["chat"], "account": ACCOUNT}), "application/json"); save_item(it); CNT["sent"] += 1; log(it["name"], "SENT follow-up")
                    time.sleep(4)
                else: set_state(it, "FOLLOWUP NOT SENT", pg)
            except Exception as e: set_state(it, "FOLLOWUP FAILED " + type(e).__name__, pg)
            close(pg)

    def send_followups_fast(group):
        """10 Dec (owner: speed): like send_followups, but every tab is typed first and all are confirmed together."""
        tabs = []
        for it in group:
            pg = None
            try:
                pg = ctx.new_page(); pg.set_default_timeout(90000); pg.goto(it["followup"], wait_until="commit", timeout=120000); tabs.append((it, pg))
            except Exception as e: set_state(it, "FOLLOWUP LOAD FAILED " + type(e).__name__); close(pg)
        typed = []
        for it, pg in tabs:
            if STOP["v"]:
                close(pg); continue
            try:
                pg.wait_for_load_state("domcontentloaded", timeout=120000)
                if re.search(r"login|checkpoint|two_step|recover", pg.url, re.I): set_state(it, "LOGGED OUT / CHECKPOINT (url)", pg); close(pg); continue
                ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
                ed.wait_for(state="visible", timeout=60000)
                try: before = max(0, pg.evaluate(JS_FU_COUNT, fu_head(it)))
                except Exception: before = 0
                ensure_mode(pg, it)
                ed.click(); pg.keyboard.insert_text(it["prompt"]); time.sleep(1.2)
                try:
                    if not pg.evaluate(JS_SEND): pg.keyboard.press("Enter")
                except Exception: pg.keyboard.press("Enter")
                typed.append((it, pg, before))
            except Exception as e: set_state(it, "FOLLOWUP FAILED " + type(e).__name__, pg); close(pg)
        done_ = []
        for rnd in range(5):
            time.sleep(3)
            left = []
            for it, pg, before in typed:
                try: sent = pg.evaluate(JS_FU_COUNT, fu_head(it)) > before
                except Exception: sent = False
                if sent:
                    it["chat"] = it["followup"]; it["sent_t"] = time.time()
                    R[it["name"]].update({"state": "sent", "followup": 1, "fu_fast": 1, "sent_after_min": round((time.time() - it["claimed_t"]) / 60, 1)})
                    put(it["out"] + "chat.json", json.dumps({"chat": it["chat"], "account": ACCOUNT}), "application/json"); save_item(it); CNT["sent"] += 1; log(it["name"], "SENT follow-up")
                    done_.append(pg)
                else: left.append((it, pg, before))
            if not left: break
            if rnd < 4:
                for it, pg, before in left:   # Enter did not take: press again
                    try:
                        if not pg.evaluate(JS_SEND): pg.keyboard.press("Enter")
                    except Exception:
                        try: pg.keyboard.press("Enter")
                        except Exception: pass
            typed = left
        else:
            for it, pg, before in typed: set_state(it, "FOLLOWUP NOT SENT", pg); close(pg)
        time.sleep(3)
        for pg in done_: close(pg)

    def finish(it, pg, stable, ans):
        r = R[it["name"]]; r["stable"] = stable
        try: full = pg.evaluate(JS_PAGE)
        except Exception: full = ""
        try: links = [] if it.get("followup") else pg.evaluate("(snip)=>{window.__links=[1]; (" + JS_ANSWER + ")(snip); return window.__links;}", snip(it))
        except Exception: links = []
        LITE = it["name"].startswith(("apt_", "hd", "mt_", "gt_", "gc_", "nt_", "exL"))   # 31 Dec: these jobs need only the answer (fewer Drive writes)
        put(it["out"] + "answer.md", ans)
        if not LITE: put(it["out"] + "page_full.txt", full); put(it["out"] + "links.json", json.dumps(links, ensure_ascii=False), "application/json")
        m = re.search(r"Answered with (\d+) sub-?agents", full or "", re.I)
        try:   # every link on the page outside the answer text = the Steps / Sources panel; saved for fact-checking
            src = pg.evaluate(JS_SOURCES)
            LITE or put(it["out"] + "sources.json", json.dumps(src, ensure_ascii=False), "application/json"); r["sources"] = len(src)
        except Exception: pass
        r.update({"anchor_links": len(links), "chars": len(ans), "answer_after_min": round((time.time() - it["sent_t"]) / 60, 1),
                  "subagents": int(m.group(1)) if m else 0, "thinking_shown": bool(re.search(r"Show thinking|Thought for", full or ""))})
        if len(ans) < 300 and "\U0001F4CE" not in ans and not it.get("short_done") and not (stable and it.get("need") == "DONE" and re.search(r"DONE[\s.!*_]*$", ans)) and not short_ok(it.get("prompt", ""), ans) and not fu_done(it, ans):
            # look for limit words OUTSIDE our own prompt text (27 Nov 18:25: the prompt itself contains "limit" / "log in" -> false account stops)
            page = (full or "").lower()
            for chunk in re.split(r"\n\s*\n", it["prompt"].lower()):
                if len(chunk) > 40: page = page.replace(chunk.strip(), " ")
            if BROWSE_LIMIT.search(page[-2000:]): set_state(it, "SHORT/NO ANSWER (browsing cooldown on this account)", pg)
            else:
                _fl = (full or "").lower(); _pt = it["prompt"].lower().strip()[-60:]; _at = _fl.rfind(_pt) if len(_pt) > 20 else -1
                _reg = _fl[_at + len(_pt):] if _at >= 0 else page[-1500:]   # 15 Dec: look ONLY at the text after our last message - Meta's earlier answers ("too many big new words") stopped accounts 11/17/18 by mistake
                lim = any(k in _reg for k in LIMIT_WORDS)
                set_state(it, "SHORT/NO ANSWER" + (" (limit/login words)" if lim else " (no answer yet; prompt shown, nothing written)"), pg)
        else: set_state(it, "DONE" if stable else "DONE (hit max time, may be cut)")

    def clip_link(it, media):
        """the clip's video link -> private R2 for the dileep143 downloader (it deletes the record once the mp4 is safe)."""
        cj = dict(it.get("clip") or {}); cid = cj.get("id") or it["name"]
        rec = {"clip_id": cid, "src": media["videos"][0], "srcs": media["videos"][:4], "share": None, "chat": it["chat"], "t": time.time(),
               "at": time.strftime("%F %T"), "account": ACC_N, "worker": CFG.get("name"), "lane_key": it["name"], "job": dict(cj, prompt=it["prompt"])}
        put(P_LINKS + cid + ".json", json.dumps(rec, ensure_ascii=False), "application/json")

    def clip_decide(it, pg, media, busy, text):
        r = R[it["name"]]; now = time.time(); age = (now - it["sent_t"]) / 60; it["looks"] = it.get("looks", 0) + 1
        r.update(looks=it["looks"], blobs=media.get("blobs", 0), images=media.get("images", 0))
        if media.get("videos"):
            clip_link(it, media); CLIP["strikes"] = 0; r["answer_after_min"] = round(age, 1); clip_state(it, "CLIP LINK", ok=True); return
        k_ = c_classify(text, it["prompt"])
        if k_ in ("quota", "no_video"): clip_acc_mark(k_); clip_state(it, "CLIP OFF (" + k_ + ")", pg); return
        if k_ == "refused" and not busy: clip_state(it, "CLIP REFUSED", pg); return
        if k_ == "country" and not busy: clip_state(it, "CLIP RETRY (country page)", pg); return   # D10: never an account mark
        if age >= it.get("max_min", 25):
            if not busy and media.get("images") and not (it.get("clip") or {}).get("ref_image_r2_key"):   # finished answer = picture, not video
                CLIP["strikes"] += 1   # D07: weak results never switch an account off - only Meta's own "can't create videos" text does
                clip_state(it, "CLIP IMAGE ONLY", pg); return
            clip_state(it, "CLIP TIMEOUT" + (" (blob only)" if media.get("blobs") else ""), pg); return
        it["next_check"] = now + CLIP_RELOOK_S

    def collect_clips(group):
        tabs = []
        for it in group:
            pg = None
            try:
                pg = ctx.new_page(); pg.set_default_timeout(90000); pg.goto(it["chat"], wait_until="commit", timeout=120000); tabs.append((it, pg))
            except Exception as e: log(it["name"], "collect retry", type(e).__name__); close(pg); it["next_check"] = time.time() + CLIP_RELOOK_S
        ok = []
        for it, pg in tabs:
            try:
                pg.wait_for_load_state("domcontentloaded", timeout=120000)
                if re.search(r"login|checkpoint|two_step|recover", pg.url, re.I): set_state(it, "LOGGED OUT / CHECKPOINT (url)", pg); close(pg); continue
                ok.append((it, pg))
            except Exception as e: log(it["name"], "collect retry", type(e).__name__); close(pg); it["next_check"] = time.time() + CLIP_RELOOK_S
        media = {it["name"]: {"videos": [], "blobs": 0, "images": 0} for it, _ in ok}
        for _ in range(15):   # clip_worker.look: up to 15 s for the <video> tag
            time.sleep(1)
            left = [(it, pg) for it, pg in ok if not media[it["name"]]["videos"]]
            if not left: break
            for it, pg in left:
                try: media[it["name"]] = pg.evaluate(JS_MEDIA)
                except Exception: pass
        for it, pg in ok:
            try: busy = pg.evaluate(JS_BUSY)
            except Exception: busy = True
            try: text = pg.evaluate(JS_PAGE)
            except Exception: text = ""
            try: clip_decide(it, pg, media[it["name"]], busy, text)
            except Exception as e: log(it["name"], "clip look error", type(e).__name__); it["next_check"] = time.time() + CLIP_RELOOK_S
            close(pg)

    def collect_group(group):
        cl = [it for it in group if it.get("kind") == "clip"]
        if cl:
            collect_clips(cl); group = [it for it in group if it.get("kind") != "clip"]
            if not group: return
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
            try: first[it["name"]] = (read_ans(pg, it), pg.evaluate(JS_BUSY))
            except Exception: first[it["name"]] = ("", True)
        time.sleep(10 if FAST else 15)
        for it, pg in tabs:
            try: ans = read_ans(pg, it); busy = pg.evaluate(JS_BUSY)
            except Exception: ans, busy = "", True
            a0, b0 = first[it["name"]]; n, prev = len(ans), it.get("prev_len", -1)
            stable = (n > 200 or fu_done(it, ans) or ("\U0001F4CE" in ans and n >= 10)) and n == len(a0) and not busy and not b0   # 22 Dec: a voice reply = file chip + a few words (<200 chars) was never 'stable' -> waited max_min (15-90 min)   # owner 28 Nov 21:00 faster: two identical reads 15 s apart (was: also the previous pass)
            sd = "" if stable or n > 1200 else short_done(pg, it, busy or b0) or ("" if busy or b0 else short_line(it, ans))
            if sd:
                if it.get("sd") == sd: ans = sd; n = len(sd); stable = True; it["short_done"] = True   # the same text in two looks
                else: it["sd"] = sd; it["next_check"] = time.time() + 5
            if stable and not sd:
                try: more = pg.evaluate(JS_MORE)
                except Exception: more = 0
                if more and it.get("clicks", 0) < 5: it["clicks"] = it.get("clicks", 0) + more; stable = False
            if stable and it.get("need") and it["need"] not in ans[-600:] and time.time() - it["sent_t"] < 60 * it.get("max_min", 15): stable = False   # 7 Dec: long Thinking answers were saved mid-thought -> wait for the end marker (e.g. DONE)
            it["prev_len"] = n
            # owner 28 Nov 17:20: Meta sometimes shows only the spinning logo and never answers -> ask once more IN THE SAME CHAT before giving up
            if not stable and not sd and n < 50 and (time.time() - it["sent_t"] > nudge_at(it) if not it.get("nudged") else it.get("asks", 1) < 3 and time.time() - it["nudged"] > 200):   # 1 Jan: up to 3 times;   # owner 28 Nov 18:13: a short follow-up makes Meta answer at once (spinner counts as busy, so no busy check)
                try:
                    ed = pg.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first
                    ed.click(); time.sleep(0.8); pg.keyboard.insert_text("Could you please reply"); time.sleep(1.5)
                    sent = False
                    for _ in range(3):   # 28 Nov 19:20: Enter alone did not send -> click Meta's Send button, then check the text is in the chat
                        try:
                            if not pg.evaluate(JS_SEND): pg.keyboard.press("Enter")
                        except Exception: pg.keyboard.press("Enter")
                        time.sleep(4)
                        try: sent = pg.evaluate("()=>[...document.querySelectorAll('div,span,p')].filter(e=>e.children.length==0 && (e.innerText||'').trim()==='Could you please reply').length") > it.get("asks", 0)
                        except Exception: sent = False
                        if sent: break
                    PT["nudges"] += 1; it["asks"] = it.get("asks", 0) + 1; it["nudged"] = time.time(); R[it["name"]]["nudged"] = "sent" if sent else "typed, not confirmed"; log(it["name"], "NUDGED", "sent" if sent else "NOT CONFIRMED")
                except Exception as e: log(it["name"], "nudge failed", type(e).__name__)
            if it.get("nudged") and not stable and time.time() - it["nudged"] < 8 * 60 and time.time() - it["sent_t"] > 60 * it.get("max_min", 15):
                close(pg); continue   # give the re-asked chat up to 8 more minutes
            if not stable and time.time() - it["sent_t"] > 60 * it.get("max_min", 15):   # last look before giving up: a complete short answer counts
                sd2 = short_done(pg, it, False) or short_line(it, ans)
                if sd2: ans = sd2; stable = True; it["short_done"] = True
            if stable: finish(it, pg, True, ans)
            elif time.time() - it["sent_t"] > 60 * it.get("max_min", 15): finish(it, pg, False, ans)
            if not it.get("finished"): it["next_check"] = time.time() + (5 if sd else 50 if SLOW.match(it['name']) and CFG.get('first_s') else 60 if LATE and is_long(it) and time.time() - (it.get("nudged") or 0) < 40 else 45 if TIMED else 40 if CALM else 15 if FAST else 30)   # owner 1 Dec 19:40: Meta answers in 3-4 min -> re-look every 30 s
            close(pg)

    def claim():
        new = []
        try: objs = S3.list_objects_v2(Bucket=B, Prefix=INBOX).get("Contents", [])
        except Exception: objs = []
        objs = sorted([o for o in objs if mine_(o["Key"])], key=lambda o: o["Key"])
        if FAST:   # claim only what can be sent now, so the rest is not left waiting (and timed) inside this worker
            open_n = sum(1 for it in ITEMS.values() if not it.get("finished") and not it.get("chat"))
            objs = objs[:max(0, 2 * TABS - open_n)]
            if CALM: objs = objs[:max(0, 2 * TABS - sum(1 for it in ITEMS.values() if not it.get("finished")))]   # never more than 40 waiting chats
        for o in objs:
            b = get(o["Key"])
            try: S3.delete_object(Bucket=B, Key=o["Key"])
            except Exception: continue
            if not b: continue
            it = json.loads(b); it["claimed_t"] = time.time()
            R[it["name"]] = {"name": it["name"], "account": ACCOUNT, "state": "started", "worker": CFG.get("name")}
            if it.get("chat"): it["sent_t"] = time.time() - 120; R[it["name"]]["state"] = "sent"   # collect-only item
            ITEMS[it["name"]] = it; CNT["claimed"] += 1
            if it.get("kind") == "clip":
                R[it["name"]]["kind"] = "clip"
                if not it.get("chat") and (not CLIPS_ON or CLIP["off"]):   # clip-limited / no video / old cfg: hand it straight back (lane requeues elsewhere)
                    clip_state(it, "CLIP OFF (" + (CLIP["off"] or "clips not enabled") + ")"); continue
            new.append(it)
        return new

    def claim_send():
        if not claiming(): return False
        got = claim()
        fresh = [it for it in got if not it.get("chat")]
        new_ = [it for it in fresh if not it.get("followup")]; fu_ = [it for it in fresh if it.get("followup")]
        for i in range(0, len(new_), TABS):
            if STOP["v"]: break
            send_group(new_[i:i + TABS]); heartbeat({"phase": "sending"})
        for i in range(0, len(fu_), TABS):
            if STOP["v"]: break
            (send_followups_fast if (CFG.get("fu_fast") or ACC_FAST) else send_followups)(fu_[i:i + TABS]); heartbeat({"phase": "sending follow-ups"})
        for it in fresh:
            if not it.get("chat") and R[it["name"]]["state"] == "started": set_state(it, "NOT STARTED (account stop: " + STOP["v"] + ")")
        return bool(got)

    def guard(fn, *a):
        """1 Jan 2027: one slow page (TimeoutError) ended the whole worker and lost 30-60 open chats. Now: close the pages, keep the chats, go on."""
        try: return fn(*a)
        except Exception as e:
            GE["n"] += 1; tb_ = e.__traceback__; ln_ = []
            while tb_: ln_.append(tb_.tb_lineno); tb_ = tb_.tb_next
            log("page problem, worker goes on", type(e).__name__, "line", ln_[:4], "time", GE["n"])
            if GE["n"] > 40 or "closed" in str(e).lower(): raise
            for q_ in list(ctx.pages):
                try: q_.close()
                except Exception: pass
            for it in list(ITEMS.values()):
                if fn is claim_send and not it.get("finished") and not it.get("chat"):
                    try: set_state(it, "NOT SENT (page problem)")
                    except Exception: pass
                elif not it.get("finished") and it.get("next_check", 0) < time.time(): it["next_check"] = time.time() + 20
            return True
    GE = {"n": 0}
    log("worker", CFG.get("name"), "account", ACCOUNT, "tabs", TABS); heartbeat({"phase": "start"})
    last_collect = 0; last_act = time.time(); IDLE = 60 * CFG.get("idle_min", 20)
    kidn = 0
    while True:
        for h_ in KIDS:   # a crashed hand is started again
            if KIDS[h_].poll() is not None and kidn < 6 and not STOP["v"] and claiming(): kidn += 1; KIDS[h_] = kid(h_); log("hand", h_, "started again", kidn)
        t_ = time.time()
        if guard(claim_send): last_act = time.time()
        PT["send"] += time.time() - t_
        if STOP["v"]: break
        now_ = time.time()   # 30 Nov owner 'faster': Meta answers in ~2-3 min -> first look after 90 s, re-look every 45 s, oldest first, 2 groups per pass
        due = sorted([it for it in ITEMS.values() if it.get("chat") and not it.get("finished") and now_ - it["sent_t"] > first_look(it) and it.get("next_check", 0) <= now_],
                     key=lambda x: x["sent_t"])
        if due and time.time() - last_collect > 10:
            last_collect = time.time()
            for i in range(0, min(len(due), 3 * TABS), TABS):
                t_ = time.time(); guard(collect_group, due[i:i + TABS]); PT["look"] += time.time() - t_; PT["looks"] += len(due[i:i + TABS])
                if STOP["v"]: break
                t_ = time.time(); g_ = guard(claim_send); PT["send"] += time.time() - t_
                if g_: last_act = time.time()   # owner 1 Dec 19:40: new jobs are sent between collect groups, never wait for a whole pass
        heartbeat()
        open_ = [it for it in ITEMS.values() if not it.get("finished")]
        if open_: last_act = time.time()
        if not claiming() and not open_: break
        if not open_ and time.time() - last_act > IDLE: log("idle", CFG.get("idle_min", 20), "min: exit"); break
        if time.time() - T0 > HARD: break
        t_ = random.uniform(2, 4); PT["idle"] += t_; time.sleep(t_)
    for it in ITEMS.values():
        if not it.get("finished"):
            R[it["name"]]["state"] = "SENT, NOT COLLECTED" if it.get("chat") else "NOT STARTED (worker exit)"; save_item(it)
    if KIDS:   # the other hands collect what they have sent, then the worker ends
        open(HE, "w").write("1")
        while any(k.poll() is None for k in KIDS.values()) and time.time() - T0 < HARD + 300: heartbeat({"claiming": False}); time.sleep(10)
        for k in KIDS.values():
            if k.poll() is None: k.terminate()
    heartbeat({"exited": True})
    t_ = time.time()
    while TIMED and WQ.unfinished_tasks and time.time() - t_ < 300: time.sleep(1)   # everything saved before the end
    log("worker end", CNT, "minutes", round((time.time() - T0) / 60, 1), "stop", STOP["v"][:60])
    br.close()
