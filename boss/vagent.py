# records whole approved scripts with the app's live voice agent, one after another in the same call. List and results are private Drive files; this log shows only counts.
import os
HERE = os.path.dirname(os.path.abspath(__file__)); Q_ = open(HERE + "/vrec.py", encoding="utf-8").read()
exec(Q_[Q_.index('V = open('):Q_.index('NUM = int(')])   # start the saved phone, safe screen reading
import numpy as np
NUM = int(os.environ["NUM"]); OF = int(os.environ["OF"]); END = time.time() + 60 * int(os.environ.get("MINUTES", "300")); FF = imageio_ffmpeg.get_ffmpeg_exe()
fetch("vagent_jobs.json", W + "jobs.json"); JB = json.load(open(W + "jobs.json", encoding="utf-8")); OUT = JB["folder"]
exec(Q_[Q_.index("def have():"):Q_.index("nrm = lambda")]); exec(Q_[Q_.index("NOTE = []"):Q_.index("def health():")].replace("zz_status_{NUM}", "zz_agent_{NUM}").replace("zz_shot_{NUM}", "zz_agentshot_{NUM}"))
exec(Q_[Q_.index("def reboot():"):Q_.index("def down():")])
def rec_on():
    R = {"b": [], "t": time.time(), "last": 0, "seen": 0}; R["call"] = ST.streamAudio(pb.AudioFormat(samplingRate=44100, channels=pb.AudioFormat.Stereo, format=pb.AudioFormat.AUD_FMT_S16), timeout=2400)
    def go():
        try:
            for p in R["call"]:
                R["b"].append(p.audio)
                if np.abs(np.frombuffer(p.audio[:len(p.audio) // 4 * 4], np.int16)[::40].astype(int)).max(initial=0) > 300: R["last"] = time.time(); R["seen"] = R["seen"] or R["last"]
        except Exception: pass
    R["th"] = threading.Thread(target=go, daemon=True); R["th"].start(); return R
def rec_off(R): R["call"].cancel(); R["th"].join(5); return np.frombuffer(b"".join(R["b"]), np.int16)
def still(R, quiet, most, start=25):   # wait until the voice has been silent for `quiet` seconds
    t0 = time.time()
    while time.time() - t0 < most:
        time.sleep(.5); n = time.time()
        if R["seen"] and n - R["last"] > quiet: return True
        if not R["seen"] and n - t0 > start: return False
    return False
def front(): adb("shell", f"monkey -p {PK} -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1"); time.sleep(3)
def incall(x): return "Call duration" in x and "Switch to text input" in x
def opencall():
    adb("shell", f"settings put global hide_error_dialogs 0; for p in {PK} com.google.android.apps.messaging com.google.android.gm com.google.android.youtube com.google.android.apps.photos; do am force-stop $p; done; wm size 360x780; wm density 147; sleep 3", t=60); front(); time.sleep(11)
    press(ui_(), ["Close app"]); press(ui_(), ["New chat"]); time.sleep(3); press(ui_(), ["Talk"]); time.sleep(6)
    x = ui_()
    if re.search(r"Log in or create|Get started with Meta AI|Password", x): note("signed out: stop"); shot("login"); sh(A + "emu kill", 20); sys.exit(0)
    R = rec_on(); press(x, ["Continue"]); still(R, 5, 40, 14); rec_off(R)   # its greeting is spoken to the end and thrown away
    return incall(ui_())
def holes(x):   # sudden zero stops inside the voice (the "beep"): good sound has none
    x = x[::2].astype(int); z = np.abs(x) <= 2; d = np.diff(np.r_[0, z.astype(int), 0]); a = np.where(d == 1)[0]; b = np.where(d == -1)[0]
    return sum(1 for i, j in zip(a, b) if 44 <= j - i <= 5300 and max(np.abs(x[max(0, i - 60):i]).max(initial=0), np.abs(x[j:j + 60]).max(initial=0)) > 150)
def heal(x):   # 27 Dec: a take with a few tiny stops (under 40 ms) is good speech: close the stop with a 3 ms blend instead of recording 90 s again
    y = x.reshape(-1, 2); m = y[:, 0].astype(int); z = np.abs(m) <= 2; d = np.diff(np.r_[0, z.astype(int), 0]); a = np.where(d == 1)[0]; b = np.where(d == -1)[0]
    H = [(i, j) for i, j in zip(a, b) if 44 <= j - i <= 5300 and max(np.abs(m[max(0, i - 60):i]).max(initial=0), np.abs(m[j:j + 60]).max(initial=0)) > 150]
    if not H or len(H) > 8 or sum(j - i > 1764 for i, j in H) > 3: return x, 0   # stops of 40-120 ms: at most 3 (every part is word-checked later)
    f = 132; out = []; c = 0
    for i, j in H:
        if i < f: c = j; continue   # a stop at the very start: just begin after it
        if i - c < f or j + f > len(y): return x, 0
        w = np.linspace(0, 1, f)[:, None]; out += [y[c:i - f], (y[i - f:i] * (1 - w) + y[j:j + f] * w).astype(y.dtype)]; c = j + f
    out.append(y[c:]); return np.concatenate(out).reshape(-1), len(H)
def trim(x):
    m = np.abs(x.reshape(-1, 2)[:, 0].astype(int)); k = 2205; L = np.array([m[i:i + k].max(initial=0) > 300 for i in range(0, len(m), k)]); w = np.where(L)[0]
    return x[max(0, w[0] * k - 6000) * 2:(w[-1] + 1) * k * 2 + 12000 * 2] if len(w) else x[:0]
# 28 Dec 07:20: the owner heard glitches. 9 of 10 of them sit in the first 3 seconds of a take (the phone is busy exactly then and loses bits of sound). So the voice first says two throwaway sentences of about 4.5 s;
# they are cut off afterwards (on the laptop, from the untouched take) and the story starts in clean sound. No commas inside, so that the first real pause after 2.2 s is the right place.
WARM = {"te": "నమస్కారం. ఈ రోజు మనం ఒక మంచి విషయాన్ని నెమ్మదిగా తెలుసుకుందాం.", "hi": "नमस्ते। आज हम एक अच्छी बात आराम से समझने वाले हैं।", "ta": "வணக்கம். இன்னைக்கு நாம ஒரு நல்ல விஷயத்தை நிதானமா தெரிஞ்சுக்கலாம்.", "kn": "ನಮಸ್ಕಾರ. ಇವತ್ತು ನಾವು ಒಂದು ಒಳ್ಳೆಯ ವಿಷಯವನ್ನ ನಿಧಾನವಾಗಿ ತಿಳ್ಕೊಳ್ಳೋಣ.", "en": "Hello. Today we are going to learn about one good thing slowly."}
def warmcut(m, sr=44100, exp=4.0):   # second at which the story starts. m = one channel; exp = how long the opening should last at this take's own speed. 28 Dec 08:00: the pause after it is often only 0.1-0.2 s: take the clearest pause near the expected place
    m = np.abs(np.asarray(m, float)); k = sr // 50; n = min(len(m), int(sr * (exp * 1.4 + 3))) // k; e = m[:n * k].reshape(n, k).max(1); q = e <= max(e.max() * 0.018, 1e-9)
    on = int(np.argmin(q)); i = on; best = None
    while i < n:
        if q[i]:
            j = i
            while j < n and q[j]: j += 1
            t, d = (i - on) / 50, (j - i) / 50
            if exp * .58 <= t <= exp * 1.35 and d >= .2 and j < n: return j / 50 - min(.08, d / 2)   # 28 Dec 20:15: the FIRST clear pause is the end of the opening (right in 21 of 21 raw takes); the longest one near the expected place ate first words such as "At last,"
            if exp * .68 <= t <= exp * 1.35 and d >= .08 and j < n:
                w = min(d, .4) - .2 * abs(t - .93 * exp)
                if best is None or w > best[0]: best = (w, j / 50 - min(.08, d / 2))
            i = j
        else: i += 1
    return best and best[1]
def openlen(l, text, sec, greet=False): w = WARM[l].split()[0] if greet else WARM[l]; return len(w) * sec / (len(w) + len(text))
def breaks(m, sr=44100, th=.004):   # lost bits of sound: the voice has nothing above 16.5 kHz, a break always has. Returns their times
    m = np.asarray(m, float); r = np.sqrt((m[np.abs(m) > .01] ** 2).mean()) if (np.abs(m) > .01).any() else 1; f = np.fft.rfft(m * (10 ** (-17 / 20) / r)); f[:int(len(f) * 16500 / (sr / 2))] = 0; h = np.abs(np.fft.irfft(f, len(m))); k = 44; n = len(h) // k
    w = np.where(h[:n * k].reshape(n, k).max(1) > th)[0]; g = [int(z) for y, z in enumerate(w) if y == 0 or z - w[y - 1] > 3]; return [z * k / sr for z in g]
# 28 Dec 22:10 FAST (phones numbered 101+): inside the open call the next sentence is pasted without reading the screen twice. Same text, same opening, same prompt, same sound checks. After any bad sentence the next try goes the old careful way.
# 28 Dec 22:57: sometimes the pasted text is not sent; after about 18 s of silence the voice talks by itself and that was recorded. So: no voice within 8 s = stop at once, empty the box, paste again. Only two bad tries in a row go the slow careful way.
FAST = NUM > 100; HOT = [False]; SPENT = []; MISS = [0]
def one(j):
    t0 = time.time(); hot = FAST and HOT[0] and bool(j.get("s")); HOT[0] = False; P = one_(j, hot); MISS[0] = MISS[0] + 1 if P["why"] else 0; HOT[0] = MISS[0] == 0 or (MISS[0] == 1 and P["why"] not in ("call did not open", "not typed")); SPENT.append([hot, round(time.time() - t0, 1), P.get("sec", 0), P["why"], P.get("start")]); FAST and len(SPENT) % 4 == 0 and note(["last four", SPENT[-4:]]); return P
def one_(j, hot=False):
    P = {"why": "", "words": len(j["t"].split())}
    if hot: adb("shell", f"monkey -p {PK} -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1"); time.sleep(1.5)   # the app is sent home after every sentence (key 3), so it must come back first
    else: front()
    x = "" if hot else ui_()
    if not hot and not incall(x):
        P["new call"] = True
        if not (opencall() or opencall()): P["why"] = "call did not open"; shot("nocall"); return P
    typed = lambda z: any("last line." in n for n, _ in boxes(z)) or z.count("last line.") > x.count("last line."); adb("shell", "input", "tap", "131", "715"); time.sleep(.7 if hot else 1.5 if j.get("s") else 3); hot and MISS[0] and adb("shell", "input keycombination 113 29; input keyevent 67"); ST.setClipboard(pb.ClipData(text=(WARM[j["l"]] + "\n\n" if j["l"] in WARM else "") + j["t"] + JB["prompt"].replace("{L}", j["lang"])), timeout=10); time.sleep(.4 if hot else .6); adb("shell", "input", "keyevent", "279"); time.sleep(1 if hot else 2)
    zz = ""
    for _ in range(0 if hot else 3):   # 28 Dec: the pictures show the text WAS there; the screen reading just failed, so read again before giving up
        zz = ui_() or ""
        if typed(zz): break
        time.sleep(1.5)
    if not hot and not typed(zz): P["screen"] = [len(zz), zz.count("last line"), x.count("last line.")]; P["why"] = "not typed"; shot("nottyped"); adb("shell", f"am force-stop {PK}"); return P
    R = rec_on(); P["talking"] = still(R, 1.2 if j.get("s") else 2.5, 25, 1.2 if j.get("s") else 3); P["chat"] = bool(R["seen"]); R["seen"] = R["last"] = 0; R["b"].clear(); adb("shell", "input keyevent 66 3")   # 28 Dec: after a part the voice asks "what next?" in English: let it finish, keep only the sound after the text is sent
    t1 = time.time(); end = still(R, 2.2 if j.get("s") else 4.5, 90 + P["words"] * 1.1, 8 if hot else 45); P["start"] = round(R["seen"] - t1, 1) if R["seen"] else None; x = trim(rec_off(R)); P["warm"] = 2 if j["l"] in WARM else 0; sec = len(x) / 88200; P.update(sec=round(sec, 1), ended=end, holes=holes(x) if len(x) else 0)
    if P["holes"]:
        x2, k = heal(x)
        if k: P["closed"] = k; x = x2; P["holes"] = holes(x)
    if not end or sec < P["words"] * .3 or sec > P["words"] * 1.05 + (9 if j.get("s") else 15): P["why"] = "short, cut or too long"; shot("nosound")
    elif P["holes"] > 1: P["why"] = "glitches"
    if P["warm"] and len(x):
        m = x[::2].astype(float) / 32768; c = warmcut(m, exp=openlen(j["l"], j["t"], len(m) / 44100)); P["cut"] = c and round(c, 2)
        if c is None: P["why"] = P["why"] or "no pause after the opening"
        else:
            B = breaks(m); P["early"] = sum(t < c for t in B); P["late"] = sum(t >= c for t in B); sec -= c
            if P["late"] > 6: P["why"] = P["why"] or "crackle"
    if FAST and P["start"] and P["start"] > 9: P["why"] = P["why"] or "voice started too late"
    if hot and P["chat"]: P["why"] = P["why"] or "voice was still talking"   # 28 Dec 22:25: its own English talk was once recorded in place of the sentence
    ref = JB.get("cps", {}).get(j["l"]); P["cps"] = round(len(j["t"]) / max(1, sec), 1)   # letters per second: far too slow means it spoke other words, too fast means it left some out
    if not P["why"] and ref and not ref * (.6 if j.get("s") else .8) < P["cps"] < ref * (1.55 if j.get("s") else 1.3): P["why"] = "wrong pace"
    P["snd"] = x; return P
# 28 Dec 10:20 owner: one sentence at a time sounds more lively. A job with "s":1 is still one part of about 90 s, but every sentence is its own message; the opening is cut here and the sentences are joined with a short pause.
def sentences(t):
    L = []
    for q in [z.strip() for z in re.split(r'(?<=[.?!।])\s+|(?<=[.?!।]["”’])\s+', t) if z.strip()]:
        if L and (len(q) < 14 or len(L[-1]) < 14) and len(L[-1]) + len(q) < 120: L[-1] += " " + q   # "Then the back bones." alone is too little to say
        else: L.append(q)
    return L
def edges(x):   # the voice only, with a soft 30 ms before and 60 ms after
    y = x.reshape(-1, 2); m = np.abs(y[:, 0].astype(int)); k = 441; e = m[:len(m) // k * k].reshape(-1, k).max(1); w = np.where(e > max(e.max() * .02, 60))[0]
    if not len(w): return y[:0]
    y = y[max(0, w[0] * k - 1323):(w[-1] + 1) * k + 2646].astype(float); f = min(220, len(y) // 2); y[:f] *= np.linspace(0, 1, f)[:, None]; y[-f:] *= np.linspace(1, 0, f)[:, None]; return y
SAID = {}   # sentences of this part that are already good: a new try repeats only the missing ones
def many(j):
    L = sentences(j["t"])
    if NUM == 103:   # test 28 Dec 22:15: two sentences in one paste (at most 130 letters)
        M = []; single = True
        for t in L:
            if M and single and len(M[-1]) + len(t) < 130: M[-1] += " " + t; single = False
            else: M.append(t); single = True
        L = M
    K = SAID.setdefault(j["n"], {}); refused = []; t0 = time.time()
    for i, t in enumerate(L):
        for q in range(4):
            if i in K: break
            P = one({**j, "t": t}); x = P.get("snd")
            if P["why"] or P.get("cut") is None or P.get("late", 9) > 2: refused.append([i, P["why"] or "breaks"]); continue
            y = edges(x[int(P["cut"] * 44100) * 2:]); v = np.abs(y[:, 0]); K[i] = y * (3000 / max(1, np.sqrt((v[v > 300] ** 2).mean()) if (v > 300).any() else 3000)), P["late"]
        if i not in K: return {"why": "a sentence was not good", "at": i, "of": len(L), "refused": refused}
        if i % 5 == 0: note([j["n"], "sentence", i + 1, "of", len(L), "refused", len(refused)])
    gap = lambda t: np.zeros((int((.6 if t.rstrip('"”’').endswith(("?", "!")) else .45) * 44100), 2)); Z = []
    for i, t in enumerate(L): Z += [K[i][0]] + ([gap(t)] if i < len(L) - 1 else [])
    z = np.concatenate(Z); z = np.clip(z, -32000, 32000).astype(np.int16).reshape(-1); sec = len(z) / 88200; SAID.pop(j["n"], None)
    P = {"why": "", "words": len(j["t"].split()), "sent": len(L), "refused": refused, "spent": SPENT[-len(L) - len(refused):], "took": round(time.time() - t0), "warm": 0, "sec": round(sec, 1), "holes": holes(z), "late": sum(b for _, b in [K[i] for i in range(len(L))]), "cps": round(len(j["t"]) / max(1, sec), 1), "snd": z}
    return P
def loud(x):   # one fixed gain for the whole script, so the emotion stays; only the very highest peaks are held
    m = x[::2].astype(float); v = np.abs(m); r = np.sqrt((m[v > 300] ** 2).mean()); return round(20 * np.log10(10 ** (-17 / 20) * 32768 / r), 1)
log("list", len(JB["jobs"])); note("ready"); TRY = {}; n_ok = 0; bad = 0; opened = opencall(); note(["call open", opened])
while time.time() < END - 400:
    try: fetch("vagent_jobs.json", W + "j2.json"); JB = json.load(open(W + "j2.json", encoding="utf-8"))
    except Exception as e: log("list kept", type(e).__name__)
    if JB.get("stop"): note("asked to stop"); break
    H = have(); L = [j for j in sorted(JB["jobs"], key=lambda j: (j["pri"], j["n"])) if j["n"] + ".mp3" not in H and TRY.get(j["n"], 0) < 3]
    G_ = []; [G_.append(j["g"]) for j in sorted(JB["jobs"], key=lambda j: (j["pri"], j["n"])) if j["g"] not in G_]; G_ = {g: i for i, g in enumerate(G_)}; L = ([j for j in L if G_[j["g"]] % OF == NUM - 1] or L[-1:]) if NUM <= OF else ([j for j in L if j["l"] == "te" and G_[j["g"]] % OF == (NUM - 101) % OF] or [j for j in L if j["l"] == "te"] or L) if FAST else sorted([j for j in L if G_[j["g"]] % 2 == NUM % 2], key=lambda j: (j["l"] != "te", -G_[j["g"]], j["n"]))   # 28 Dec: phones above OF are helpers: Telugu first, from the far end of the list; one phone speaks all parts of one script
    if not L: log("nothing left"); break
    j = L[0]; TRY[j["n"]] = TRY.get(j["n"], 0) + 1
    try: P = many(j) if j.get("s") else one(j)
    except Exception as e: P = {"why": type(e).__name__}
    x = P.pop("snd", None)
    if x is not None and len(x):
        g = loud(x); P["gain"] = g; name = j["n"] if not P["why"] else "zz_agentbad_" + j["n"] + "_" + str(NUM) + str(TRY[j["n"]])
        subprocess.run([FF, "-v", "error", "-y", "-f", "s16le", "-ar", "44100", "-ac", "2", "-i", "-", "-ac", "1", "-af", f"volume={g}dB,alimiter=limit=0.84:level=disabled", "-b:a", "160k", W + "x.mp3"], input=x.tobytes()); up(W + "x.mp3", name + ".mp3"); open(W + "x.json", "w").write(json.dumps({**P, "h": j["h"], "at": time.time(), "num": NUM})); up(W + "x.json", name + ".json")
    if P["why"]: bad += 1
    else: n_ok += 1; bad = 0
    log("done", n_ok, "try", TRY[j["n"]], P); note([j["n"], n_ok, P])
    if bad >= 4: note("four in a row failed: phone restart"); reboot()
    elif bad and P["why"] != "wrong pace": adb("shell", f"am force-stop {PK}"); time.sleep(5)
log("finished", n_ok); note("finished"); sh(A + "emu kill", 20)
