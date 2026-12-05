# EduOrbex reel voices on GitHub (owner 5 Dec 2026: "generate voice there not here, then save to R2").
# Rules (owner, from the earlier voice work):
#   - Gemini voices only, gemini-3.8-flash-tts, the reel's own voice in all 6 languages.
#   - PACKED requests: one request reads several reels of ONE language + ONE voice, up to ~9 minutes of speech.
#   - Every take is checked (reel boundaries + every line's length vs its text). A reel-language that fails goes into the
#     NEXT pack (attempt +1, max 3, then held for a look) - no single-reel retakes.
#   - Owner keys only (no paid key), ONE request at a time, at most CAP requests per key per Pacific day (half quota or less),
#     a key that gets a quota/refusal error rests for the day. Keys are masked in the log and sent in a header, never in a URL.
# R2 (staging, NOT the app's live voice/ path until the owner approves):
#   s2work/reels_voice/queue.json   items {reel, lang, voice, keys[], texts[]}  (written by the laptop, never by this runner)
#   s2work/reels_voice/state.json   {"done": {"reel|LG": {...}}, "tries": {...}, "held": {...}, "aligned": {...}}
#   s2work/reels_voice/usage/<PT date>.json
#   s2work/reels_voice/<reel>/<lg>_raw.flac + <lg>_lines.json   -> after all 6: <lg>.m4a, <lg>_timings.json, video_slots.json, voice_done.json
import os, re, sys, json, time, base64, subprocess, wave, urllib.request, urllib.error, datetime
import numpy as np, boto3
from botocore.config import Config
B = "eduorbex-media"; P = "s2work/reels_voice/"
MODEL = "gemini-3.8-flash-tts"; SR = 24000
CAP = int(os.environ.get("CAP", "10")); MAX_SEC = float(os.environ.get("MAX_SEC", "510"))   # ~8.5 min of speech per request
RUN_LIMIT = time.time() + float(os.environ.get("RUN_MIN", "300")) * 60
RATE = {"EN": 12.9, "TE": 12.6, "HI": 13.4, "TA": 13.8, "KN": 11.6, "ML": 11.5}   # spoken chars per second (measured 5 Dec)
LANGNAME = {"EN": "English", "TE": "Telugu", "HI": "Hindi", "TA": "Tamil", "KN": "Kannada", "ML": "Malayalam"}
FF = os.environ.get("FFMPEG", "ffmpeg")
s3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
KEYS = [k for k in re.split(r"[,\s;]+", os.environ.get("GEMINI_KEYS", "")) if k]
for k in KEYS: print("::add-mask::" + k, flush=True)          # every single key is masked, not only the joined secret
def log(m): print(time.strftime("%H:%M:%S ") + m, flush=True)
def get(k, default=None):
    try: return json.loads(s3.get_object(Bucket=B, Key=P + k)["Body"].read())
    except s3.exceptions.NoSuchKey: return default
def put(k, obj): s3.put_object(Bucket=B, Key=P + k, Body=json.dumps(obj, ensure_ascii=False, indent=1).encode(), ContentType="application/json")
def put_file(k, path, ct): s3.upload_file(path, B, P + k, ExtraArgs={"ContentType": ct})
def pt_day(): return (datetime.datetime.utcnow() - datetime.timedelta(hours=8)).strftime("%Y-%m-%d")   # Gemini quota resets at Pacific midnight

class Stop(Exception): pass
def tts(text, voice, usage, uk):
    for i, k in enumerate(KEYS):
        tag = "k%02d" % (i + 1); st = usage.setdefault(tag, {"n": 0, "rest": False})
        if st["rest"] or st["n"] >= CAP: continue
        body = {"contents": [{"parts": [{"text": text}]}],
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": k})
        st["n"] += 1; put(uk, usage)
        try:
            r = json.load(urllib.request.urlopen(req, timeout=600))
            return np.frombuffer(base64.b64decode(r["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]), dtype="<i2"), tag
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")
            if "location is not supported" in msg.lower():   # runner country, not the key: end this run, the next run gets another machine
                st["n"] -= 1; put(uk, usage); raise Stop("runner location not supported")
            st["rest"] = True; put(uk, usage); log(f"{tag} rests today: HTTP {e.code} {msg[:160]}")
        except Exception as e:
            st["rest"] = True; put(uk, usage); log(f"{tag} rests today: {type(e).__name__}")
    return None, None

def frames(a):
    fr = SR // 50; n = len(a) // fr
    rms = np.sqrt(np.mean((a[:n * fr].astype(np.float32).reshape(n, fr)) ** 2, axis=1))
    return fr, n, rms, max(np.percentile(rms, 20) * 1.8, 150)
def silences(rms, thr, n, min_fr):
    sil, i = [], 0
    while i < n:
        if rms[i] < thr:
            j = i
            while j < n and rms[j] < thr: j += 1
            if j - i >= min_fr and i > 0 and j < n: sil.append((i, j))
            i = j
        else: i += 1
    return sil
def pick_bounds(sil, weights, n, w_len=1.0, w_pos=0.25):
    """one boundary per break, near where the text lengths put it, preferring long silences"""
    tot = sum(weights); out, last, sil = [], 0, list(sil)
    for b in range(1, len(weights)):
        exp = n * sum(weights[:b]) / tot
        cand = [(s, e) for s, e in sil if (s + e) / 2 > last]
        if not cand: return None
        s, e = max(cand, key=lambda c: w_len * (c[1] - c[0]) - w_pos * abs((c[0] + c[1]) / 2 - exp))
        out.append((s, e)); last = (s + e) / 2; sil.remove((s, e))
    return out
def dp_bounds(sil, weights, n, bonus=0.35):
    """choose ALL breaks together (dynamic programming): every piece's length should match its text share, and
    breaks prefer longer silences. Returns len(weights)-1 silences or None."""
    K = len(weights) - 1
    if K == 0: return []
    sil = sorted(sil, key=lambda c: c[0])
    if len(sil) < K: return None
    tot = float(sum(weights)); exp = [n * w / tot for w in weights]
    mid = [(s + e) / 2 for s, e in sil]; S = len(sil)
    lc = lambda d, x: (np.log(max(d, 1.0) / x)) ** 2
    sb = [bonus * np.log(1 + (e - s)) for s, e in sil]
    INF = 1e18; dp = [[INF] * S for _ in range(K)]; bk = [[-1] * S for _ in range(K)]
    for j in range(S): dp[0][j] = lc(mid[j], exp[0]) - sb[j]
    for b in range(1, K):
        for j in range(b, S):
            best, arg = INF, -1
            for i in range(b - 1, j):
                if dp[b - 1][i] >= INF: continue
                c = dp[b - 1][i] + lc(mid[j] - mid[i], exp[b])
                if c < best: best, arg = c, i
            if arg >= 0: dp[b][j] = best - sb[j]; bk[b][j] = arg
    best, j = INF, -1
    for jj in range(K - 1, S):
        c = dp[K - 1][jj] + lc(n - mid[jj], exp[K])
        if c < best: best, j = c, jj
    if j < 0: return None
    out = []
    for b in range(K - 1, -1, -1): out.append(sil[j]); j = bk[b][j]
    return out[::-1]
def split_pack(a, items, lg):
    """pack audio -> per item (reel) a list of line pieces; None for an item whose take does not pass the checks"""
    fr, n, rms, thr = frames(a)
    rw = [sum(len(t) for t in it["texts"]) for it in items]
    segs = [(0, n)]
    if len(items) > 1:
        b = dp_bounds(silences(rms, thr, n, 25), rw, n, 1.0)   # reel breaks: >= 0.5 s silences
        if not b: return [None] * len(items)
        segs, cur = [], 0
        for s, e in b: segs.append((cur, s)); cur = e
        segs.append((cur, n))
    res = []
    for it, (s0, e0), w in zip(items, segs, rw):
        dur = (e0 - s0) / 50; exp = w / RATE[lg]
        if not 0.6 * exp < dur < 1.7 * exp: res.append(None); log(f"  {it['reel'][:40]} {lg}: reel length {dur:.0f}s vs expected {exp:.0f}s - next pack"); continue
        sub_rms = rms[s0:e0]; m = e0 - s0
        lw = [max(1, len(t)) for t in it["texts"]]
        b = dp_bounds(silences(sub_rms, thr, m, 5), lw, m)
        if b is None or len(b) != len(lw) - 1: res.append(None); log(f"  {it['reel'][:40]} {lg}: line breaks not found - next pack"); continue
        pieces, cur, bad = [], 0, 0
        for k, (s, e) in enumerate(b + [(m, m)]):
            x, y = cur, s
            while x < y and sub_rms[x] < thr: x += 1
            while y > x and sub_rms[y - 1] < thr: y -= 1
            p = a[max(0, (s0 + x) * fr - fr): min(len(a), (s0 + y) * fr + fr)]
            r = (len(p) / SR) / max(0.4, lw[k] / RATE[lg])
            if lw[k] > 25 and not 0.4 < r < 2.6: bad += 1            # a skipped / merged / doubled line
            pieces.append(p); cur = e
        if bad: res.append(None); log(f"  {it['reel'][:40]} {lg}: {bad} line(s) with the wrong length - next pack"); continue
        res.append(pieces)
    return res

def wav(path, a):
    with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(a.tobytes())
def enc(a, path, args):
    wav("t.wav", a); subprocess.run([FF, "-y", "-loglevel", "error", "-i", "t.wav"] + args + [path], check=True); os.remove("t.wav")
def dec(path):
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", path, "-ac", "1", "-ar", str(SR), "d.wav"], check=True)
    with wave.open("d.wav") as w: a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    os.remove("d.wav"); return a
def tempo(p, f):
    wav("ti.wav", p); subprocess.run([FF, "-y", "-loglevel", "error", "-i", "ti.wav", "-filter:a", f"atempo={f:.3f}", "-ar", str(SR), "-ac", "1", "to.wav"], check=True)
    with wave.open("to.wav") as w: a = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    return a

def save_item(it, pieces):
    gap = np.zeros(int(0.15 * SR), dtype="<i2"); buf, times, t = [], [], 0.0
    for i, p in enumerate(pieces):
        if i: buf.append(gap); t += 0.15
        times.append((round(t, 3), round(t + len(p) / SR, 3))); buf.append(p); t += len(p) / SR
    lg = it["lang"].lower(); enc(np.concatenate(buf), "raw.flac", ["-c:a", "flac"])
    put_file(f"{it['reel']}/{lg}_raw.flac", "raw.flac", "audio/flac"); os.remove("raw.flac")
    put(f"{it['reel']}/{lg}_lines.json", {"voice": it["voice"], "keys": it["keys"], "times": times})
    return round(t, 1)

def align(reel, items_by_lang, voice):
    """one slot per line for all 6 languages: a much slower language (>1.15x median) is sped up (max 1.25x), the others wait"""
    L = list(items_by_lang); pieces = {}
    for lg in L:
        s3.download_file(B, P + f"{reel}/{lg.lower()}_raw.flac", "a.flac"); a = dec("a.flac"); os.remove("a.flac")
        info = get(f"{reel}/{lg.lower()}_lines.json")
        pieces[lg] = {k: a[int(s * SR): int(e * SR)] for k, (s, e) in zip(info["keys"], info["times"])}
    keys = items_by_lang["EN"]["keys"]; gap = int(0.15 * SR); slots = []; sped = 0
    for k in keys:
        dur = {lg: len(pieces[lg][k]) / SR for lg in L}; med = float(np.median(list(dur.values())))
        for lg, s in dur.items():
            if s > 1.15 * med + 0.3: pieces[lg][k] = tempo(pieces[lg][k], min(1.25, s / (1.15 * med))); sped += 1
        slots.append(max(len(pieces[lg][k]) for lg in L) / SR)
    for lg in L:
        it = items_by_lang[lg]; cap = dict(zip(it["keys"], it.get("captions", it["texts"]))); buf, tl, t0 = [], [], 0.0
        for k, slot in zip(keys, slots):
            p = pieces[lg][k]; buf += [p, np.zeros(int(slot * SR) - len(p) + gap, dtype="<i2")]
            tl.append({"key": k, "start_time": round(t0, 3), "end_time": round(t0 + len(p) / SR, 3), "slot_end": round(t0 + slot, 3), "text": cap.get(k, ""), "confidence": 1.0})
            t0 += slot + gap / SR
        enc(np.concatenate(buf), "o.m4a", ["-ac", "1", "-c:a", "aac", "-b:a", "48k", "-movflags", "+faststart"])
        put_file(f"{reel}/{lg.lower()}.m4a", "o.m4a", "audio/mp4"); os.remove("o.m4a")
        put(f"{reel}/{lg.lower()}_timings.json", {"track": f"{reel}__{lg.lower()}", "reel_id": reel, "language": lg.lower(), "speaker": voice,
            "method": f"gemini_tts:{MODEL}+packed+aligned", "duration": round(t0, 3), "line_count": len(tl), "audio_key": f"voice/{reel}/{lg.lower()}.m4a", "lines": tl})
    total = round(sum(slots) + gap / SR * len(slots), 2)
    put(f"{reel}/video_slots.json", {"reel": reel, "slots": [{"key": k, "seconds": round(s + gap / SR, 3)} for k, s in zip(keys, slots)], "total": total})
    put(f"{reel}/voice_done.json", {"voice": voice, "langs": L, "video_seconds": total, "sped_lines": sped, "made": time.strftime("%F %T UTC")})
    log(f"ALIGNED {reel[:50]}: {len(keys)} lines, video {total:.0f}s, {sped} slow lines sped up")

def main():
    q = get("queue.json", []); st = get("state.json", {"done": {}, "tries": {}, "held": {}, "aligned": {}})
    uk = f"usage/{pt_day()}.json"; usage = get(uk, {})
    id_ = lambda it: it["reel"] + "|" + it["lang"]
    todo = [it for it in q if id_(it) not in st["done"] and id_(it) not in st["held"]]
    log(f"queue {len(q)} items, to do {len(todo)}, keys {len(KEYS)}, cap {CAP}/key/day, used today {sum(v['n'] for v in usage.values())}")
    try:
        while todo and time.time() < RUN_LIMIT:
            g = (todo[0]["voice"], todo[0]["lang"]); pack, sec = [], 0.0
            for it in todo:                                   # oldest first, same voice + language, up to MAX_SEC of speech
                if (it["voice"], it["lang"]) != g: continue
                s = sum(len(t) for t in it["texts"]) / RATE[it["lang"]] + 2.2 * len(it["texts"])
                if pack and sec + s > MAX_SEC: continue
                pack.append(it); sec += s
            lg = g[1]
            text = (f"Read aloud in {LANGNAME[lg]} like a clear, friendly teacher, at a steady pace. Pause briefly after each line. "
                    f"At every blank line, pause for two full seconds before going on. Read every line exactly as written, nothing added:\n\n"
                    + "\n\n".join("\n".join(it["texts"]) for it in pack))
            a, tag = tts(text, g[0], usage, uk)
            if a is None: log("no key free for today - stopping"); break
            log(f"pack {lg} {g[0]} {len(pack)} reels, expected {sec:.0f}s, got {len(a) / SR:.0f}s ({tag})")
            for it, pieces in zip(pack, split_pack(a, pack, lg)):
                todo.remove(it)
                if pieces is None:
                    n = st["tries"][id_(it)] = st["tries"].get(id_(it), 0) + 1
                    if n >= 3: st["held"][id_(it)] = "3 takes failed the checks"; log(f"  HELD {id_(it)}")
                    else: todo.append(it)                    # next pack of this voice + language
                else:
                    st["done"][id_(it)] = {"sec": save_item(it, pieces), "pack": len(pack), "key": tag, "at": time.strftime("%F %T")}
            put("state.json", st)
            by = {}
            for it in q: by.setdefault(it["reel"], {})[it["lang"]] = it
            for reel, L in by.items():
                if reel not in st["aligned"] and len(L) == 6 and all(reel + "|" + lg in st["done"] for lg in L):
                    align(reel, L, L["EN"]["voice"]); st["aligned"][reel] = time.strftime("%F %T"); put("state.json", st)
    except Stop as e: log(f"STOP: {e}")
    put("state.json", st)
    log(f"done items {len(st['done'])}, aligned reels {len(st['aligned'])}, held {len(st['held'])}, used today {sum(v['n'] for v in usage.values())}")
if __name__ == "__main__": main()
