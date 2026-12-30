# sentence recorder: one machine, one login, 4 copies of the phone taking turns. Every sentence is its own message and its own recording. This log shows only counts.
import os, sys, re, time, json, zipfile, queue, random
HERE = os.path.dirname(os.path.abspath(__file__)); VS = open(HERE + "/varm.py", encoding="utf-8").read(); exec(VS[:VS.index("P = {1: Phone(1)}")])
from concurrent.futures import ThreadPoolExecutor
E_ = os.environ; NUM, OF, LOGIN = int(E_["NUM"]), int(E_["OF"]), E_["LOGIN"]; END = time.time() + 60 * int(E_.get("MINUTES") or 320); COP = 4
fetch(E_["JOBS"] + ".json", W + "voice.json"); JV = json.load(open(W + "voice.json", encoding="utf-8")); OUT = JV["folder"]; ref = JV["cps"]
V = open(HERE + "/vlogin.py", encoding="utf-8").read(); V = V[V.index('PAGE = """'):]
# 1. first phone: the app and the saved login
p = Phone(1); P = {1: p}; p.install(); fetch(f"vphone_login_{LOGIN}.tgz", W + "l.tgz"); os.makedirs(W + "l", exist_ok=True); sh(f"tar xzf {W}l.tgz -C {W}l", 60); L_ = W + "l/"
if not os.path.exists(L_ + "login.tgz"): L_ = os.path.dirname(sh(f"find {W}l -name login.tgz").splitlines()[0]) + "/"
uid = sh(p.A + f"shell stat -c %u /data/data/{PK}"); sh(p.A + f"shell am force-stop {PK}"); aid = json.load(open(L_ + "aid.json"))["android_id"]
if re.fullmatch(r"[0-9a-f]+", aid): sh(p.A + f"shell settings put secure android_id {aid}")
p.adb("push", L_ + "login.tgz", "/data/local/tmp/l.tgz", t=90); r = sh(p.A + "shell tar -C / -xzf /data/local/tmp/l.tgz", 120)
sh(p.A + f"shell 'chown -R {uid}:{uid} /data/data/{PK} /data/user_de/0/{PK}; restorecon -RF /data/data/{PK} /data/user_de/0/{PK}; rm /data/local/tmp/l.tgz'", 90); log("login put back", LOGIN, uid.isdigit(), len(r))
# 2. sound settings: the phone's own speaker goes to the recorder
a = sh("docker exec ph1 cat /vendor/etc/primary_audio_policy_configuration.xml"); b = sh("docker exec ph1 cat /vendor/etc/r_submix_audio_policy_configuration.xml")
a=a.replace("        <item>Speaker</item>\n","").replace("    <defaultOutputDevice>Speaker</defaultOutputDevice>\n","")
a=re.sub(r'<mixPort name="primary output".*?</mixPort>','',a,flags=re.S);a=re.sub(r'<devicePort tagName="Speaker".*?</devicePort>','',a,flags=re.S);a=re.sub(r'<route type="mix" sink="Speaker"\s*sources="primary output"/>','',a)
b=b.replace("<item>Remote Submix In</item>\n    </attachedDevices>","<item>Remote Submix In</item>\n        <item>Remote Submix Out</item>\n    </attachedDevices>\n    <defaultOutputDevice>Remote Submix Out</defaultOutputDevice>").replace('<mixPort name="r_submix output" role="source">','<mixPort name="r_submix output" role="source" flags="AUDIO_OUTPUT_FLAG_PRIMARY">').replace('role="sink">\n           <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"\n                    samplingRates="48000" channelMasks="AUDIO_CHANNEL_OUT','role="sink" address="0">\n           <profile name="" format="AUDIO_FORMAT_PCM_16_BIT"\n                    samplingRates="48000" channelMasks="AUDIO_CHANNEL_OUT')
os.makedirs(W + "pol", exist_ok=True); open(W + "pol/p.xml", "w").write(a); open(W + "pol/r.xml", "w").write(b); log("sound settings", "address" in b, "default" in b, "Speaker" in a)
# 3. four copies
s = VS[VS.index("class Phone:"):VS.index("def wav(")]
for x, y in (("androidboot.redroid_fps=15", "androidboot.redroid_fps=5"), ("androidboot.redroid_width={X_} androidboot.redroid_height={Y_} androidboot.redroid_dpi=294", "androidboot.redroid_width=360 androidboot.redroid_height=780 androidboot.redroid_dpi=147"), ("-v {W}d{k}:/data {extra}", "-v {W}d{k}:/data -v {W}pol/p.xml:/vendor/etc/primary_audio_policy_configuration.xml:ro -v {W}pol/r.xml:/vendor/etc/r_submix_audio_policy_configuration.xml:ro {extra}")): assert x in s, x; s = s.replace(x, y)
sh(f"chmod 644 {W}pol/*.xml; chmod 755 {W}pol"); exec(s); sh(p.A + "shell sync"); sh("docker rm -f ph1", 90)
def mk(k): sh(f"sudo rm -rf {W}d{k}; sudo cp -a {W}d1 {W}d{k}", 200)
with ThreadPoolExecutor(2) as X: list(X.map(mk, range(2, COP + 1)))
with ThreadPoolExecutor(4) as X: LP = list(X.map(Phone, range(1, COP + 1)))
P = {q.k: q for q in LP if q.up}
def au(q):
    try: q.sound(); q.control(); return True
    except Exception as e: return type(e).__name__
with ThreadPoolExecutor(4) as X: log("phones", len(P), "sound", list(X.map(au, P.values())))
# voice program of the old phones, unchanged, on ARM phones: one separate copy of it for every phone
import html
from types import SimpleNamespace as NS_
fetch("vagent_jobs.json", W + "jobs.json"); JB_ = json.load(open(W + "jobs.json", encoding="utf-8")); VA = open(HERE + "/vagent.py", encoding="utf-8").read()
VA = VA[VA.index("def rec_on():"):VA.index('log("list", len(JB["jobs"]))')].replace("monkey -p", "monkey --pct-syskeys 0 -p"); VL = V[V.index("KEYS = {"):V.index("def login(")].replace("def ui_()", "def ui_old()")
class Str:
    def __init__(s, p): s.p = p; s.q = []; s.on = True; s.t0 = time.time(); p.lock.acquire(); p.subs.append(s.q); p.lock.release()
    def cancel(s):
        s.on = False
        with s.p.lock: s.p.subs = [z for z in s.p.subs if z is not s.q]
    def __iter__(s):
        i = 0
        while s.on:
            if i < len(s.q): i += 1; yield NS_(audio=s.q[i - 1])
            else: time.sleep(.04)
def agent(p, num):
    G = dict(os=os, sys=sys, time=time, re=re, html=html, json=json, np=np, threading=threading, subprocess=subprocess, sh=sh, PK=PK, A=p.A, W=W, NUM=num, OF=1, JB=JB_, NOTES=[], log=lambda *a: None)
    G["adb"] = lambda *a, t=30: p.adb(*a, t=t); G["note"] = lambda x: G["NOTES"].append([time.strftime("%T"), x])
    def shot(tag): p.adb("shell", "screencap -p /sdcard/z.png"); sh(p.A + f"pull /sdcard/z.png {W}out/shot_{p.k}_{tag}.png", 20); G["SHOT"] = f"{W}out/shot_{p.k}_{tag}.png"
    G["shot"] = shot; G["pb"] = NS_(AudioFormat=type("AF", (), {"Stereo": 1, "AUD_FMT_S16": 1, "__init__": lambda s, **k: None}), ClipData=lambda text: text)
    G["ST"] = NS_(streamAudio=lambda f, timeout=0: Str(p), setClipboard=lambda t, timeout=0: p.clip(t))
    exec(VL, G)
    def ui_():
        for k in range(3):
            try:
                x = p.adb("shell", "rm -f /sdcard/u.xml; timeout -s 9 12 uiautomator dump /sdcard/u.xml >/dev/null 2>&1; cat /sdcard/u.xml", t=25).decode("utf-8", "replace")
                if "<node" in x: return x
            except subprocess.TimeoutExpired: pass
            time.sleep(1)
        return ""
    G["ui_"] = ui_; exec(VA, G); return G

# 4. the work: bundles of about 40 sentences. Own ones first, then help the others from the back
def have():
    r, t = set(), None
    while True:
        q = D._ex(D.d.files().list(q=f"'{OUT}' in parents and trashed=false", pageSize=1000, pageToken=t, fields="nextPageToken,files(name)")); r |= {f["name"] for f in q["files"]}; t = q.get("nextPageToken")
        if not t: return r
B = JV["bundles"]; mine = [i for i in range(len(B)) if i % OF == NUM - 1]; rest = [i for i in range(len(B))[::-1] if i % OF != NUM - 1]; random.Random(NUM).shuffle(rest); ORD = mine + rest
LK = threading.Lock(); SL = threading.Semaphore(1); OP = threading.Semaphore(1); CUR = {}; WAIT = []; S = dict(ok=0, bad=0, tries=0, speak=0., why={}); STOPF = {"x": False}; HV = {"t": 0, "s": set()}; IT = iter(ORD); UPL = ThreadPoolExecutor(2)
def nxt():   # next sentence: (bundle, index)
    with LK:
        while True:
            if WAIT: return WAIT.pop(0)
            if time.time() > END - 420 or STOPF["x"]: return None
            if time.time() - HV["t"] > 240: HV["s"] = have(); HV["t"] = time.time(); STOPF["x"] = bool(q1(f"name='vfast_STOP' and '{FOLDER}' in parents"))
            i = next(IT, None)
            if i is None: return None
            if B[i]["n"] + ".zip" in HV["s"]: continue
            CUR[i] = dict(left=len(B[i]["s"]), snd={}, info={}, t=time.time()); WAIT.extend((i, k) for k in range(len(B[i]["s"])))
def save(i):
    c = CUR.pop(i); b = B[i]; f = f"{W}{b['n']}.zip"
    with zipfile.ZipFile(f, "w", zipfile.ZIP_STORED) as z:
        for k, x in c["snd"].items():
            r = subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "44100", "-ac", "2", "-i", "-", "-ac", "1", "-af", "volume=3.8dB,alimiter=limit=0.84:level=disabled", "-b:a", "96k", "-f", "mp3", "-"], input=x.tobytes(), capture_output=True).stdout; z.writestr(b["s"][k][0] + ".mp3", r)
        z.writestr("info.json", json.dumps(dict(n=b["n"], login=LOGIN, num=NUM, at=time.time(), took=round(time.time() - c["t"]), info=c["info"], text={k: t for k, t in b["s"]}), ensure_ascii=False))
    put_(f, b["n"] + ".zip"); os.remove(f); log("bundle", b["n"], len(c["snd"]), "of", len(b["s"]), "| all", S["ok"], "bad", S["bad"], "tries", S["tries"], "| per min", round(S["ok"] / max(.1, (time.time() - T1) / 60), 1), S["why"])
def put_(f, n): D.d.files().create(body={"name": n, "parents": [OUT]}, media_body=MediaFileUpload(f), fields="id").execute(num_retries=6)
def shown(q): return b"mInputShown=true" in q.adb("shell", 'dumpsys input_method | grep -m1 -oE "mInputShown=[a-z]+"')
def run(p):
    G = agent(p, 200 + p.k); home = lambda: p.adb("shell", "input", "keyevent", "3"); miss = 0; limit = 0; stuck = 0; last5 = []
    def openc():
        nonlocal limit
        with OP:
            t = time.time(); r = bool(G["opencall"]() or G["opencall"]())
            if not r:
                p.open(); time.sleep(5); log("screen", p.k, [z for z in dict.fromkeys(__import__("re").findall(r'(?:text|content-desc)="([^"]{1,90})"', G["ui_"]()))][:18])
            home(); limit = time.time() + 60 * (41 + 3 * p.k); log("call", p.k, r, round(time.time() - t), "s"); return r
    try:
        sh(p.A + "shell device_config put systemui clipboard_overlay_enabled false")
        if not openc() and not openc(): log("phone", p.k, "has no call", [z for z in dict.fromkeys(__import__("re").findall(r'(?:text|content-desc)="([^"]{1,90})"', G["ui_"]()))][:14]); return
        while True:
            j = nxt()
            if j is None: break
            i, k = j; key, t = B[i]["s"][k]; good = None; why = []
            for q in range(6):
                if time.time() > limit: openc()
                with SL:
                    p.open()
                    for _ in range(12):
                        if PK in p.adb("shell", "dumpsys window | grep mCurrentFocus", t=10).decode(): break
                        time.sleep(.2)
                    time.sleep(.65)
                    if miss >= 2:
                        if miss >= 4 or not G["incall"](G["ui_"]()): openc(); miss = 0; p.open(); time.sleep(1.5)
                    up = False
                    for n in range(4):
                        p.adb("shell", "input", "tap", "131", "715"); c = time.time()
                        while time.time() - c < 1.3 and not up: up = shown(p); up or time.sleep(.06)
                        if up: break
                    if miss or n: p.adb("shell", "input keycombination 113 29; input keyevent 67")
                    p.clip(t + (B[i].get("prompt") or JV.get("prompt_" + key.rsplit("_", 1)[-1]) or JV.get("prompt") or JB_["prompt"]).replace("{L}", JV["lang"])); p.adb("shell", "input", "keyevent", "279"); time.sleep(.6)
                    RC = G["rec_on"](); p.adb("shell", "input keyevent 66 3")
                t3 = time.time(); end = G["still"](RC, 2.2, 30 + len(t) / 7, 9); st = RC["seen"] - t3 if RC["seen"] else None; x = G["trim"](G["rec_off"](RC)); sec = len(x) / 88200; h = G["holes"](x) if len(x) else 0
                if h:
                    x2, z = G["heal"](x)
                    if z: x = x2; h = G["holes"](x)
                cps = len(t) / max(.3, sec); br = G["breaks"](x[::2].astype(float) / 32768) if len(x) else []; lo, hi = (.35, 2.2) if len(t) < 18 else (.62, 1.5)
                w = "no voice" if not RC["seen"] else "cut" if not end else "still talking" if st < -.4 else "glitches" if h > 0 or len(br) > 2 else "wrong pace" if not ref * lo < cps < ref * hi else ""
                miss = miss + 1 if w == "no voice" else 0; S["tries"] += 1
                if RC["seen"]: S["speak"] += RC["last"] - RC["seen"]
                last5 = (last5 + [(len(t), sec)])[-5:] if RC["seen"] and end else last5
                if len(last5) == 5 and all(4.3 <= z[1] <= 5.5 for z in last5) and max(z[0] for z in last5) > 1.7 * min(z[0] for z in last5): stuck = 2
                stuck = 2 if stuck >= 2 else stuck + 1 if w == "wrong pace" and 4.2 <= sec <= 5.6 else 0 if w == "wrong pace" else stuck
                if stuck >= 2: limit = 0; stuck = 0; last5 = []; S["why"]["NEW CALL, stuck"] = S["why"].get("NEW CALL, stuck", 0) + 1   # 30 Dec: a stuck call gives the same 5 second answer to everything
                if w: why.append(w); S["why"][w] = S["why"].get(w, 0) + 1; continue
                y = G["edges"](x); v = np.abs(y[:, 0]); good = np.clip(y * (3000 / max(1, np.sqrt((v[v > 300] ** 2).mean()) if (v > 300).any() else 3000)), -32000, 32000).astype(np.int16).reshape(-1); break
            with LK:
                c = CUR[i]; c["info"][key] = dict(tries=why, sec=round(sec, 2), cps=round(cps, 1), breaks=len(br), phone=p.k)
                if good is None: S["bad"] += 1; c["info"][key]["bad"] = 1
                else: c["snd"][k] = good; S["ok"] += 1
                c["left"] -= 1; full = c["left"] == 0
            if full: UPL.submit(save, i).add_done_callback(lambda f: f.exception() and log("SAVE ERROR", type(f.exception()).__name__))
    except BaseException as e: log("phone", p.k, "ERROR", type(e).__name__, str(e)[:160].replace(PK, "APP"), traceback.format_exc()[-300:].replace(PK, "APP"))
T1 = time.time()
def meter():
    while True: log("busy", busy(10), "% | ok", S["ok"], "| free GB", round(int(re.search(r"MemAvailable:\s+(\d+)", open("/proc/meminfo").read())[1]) / 1048576, 1)); time.sleep(110)
threading.Thread(target=meter, daemon=True).start()
with ThreadPoolExecutor(len(P)) as X: list(X.map(run, list(P.values())))
UPL.shutdown(wait=True); log("finished: good", S["ok"], "bad", S["bad"], "tries", S["tries"], S["why"], "| minutes", round((time.time() - T1) / 60, 1), "| spoken min", round(S["speak"] / 60, 1)); os._exit(0)
