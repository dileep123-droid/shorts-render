# one virtual phone with a password-protected screen page. The address and password go ONLY to a private Drive file. This log never shows them, nor anything typed.
import os, sys, json, time, subprocess, re, io, secrets, threading, hmac, base64, wave
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
HERE = os.path.dirname(os.path.abspath(__file__)); src = open(HERE + "/vphone.py", encoding="utf-8").read()
code = src[:src.index('r = sh(A + f"install -g')].replace('-partition-size 8192', '-partition-size 8192 -grpc 8554').replace('-memory 6144', '-memory 8192')
code = code.replace('subprocess.Popen(f"{S}/emulator', """OLD_ = q1(f"name='vphone_state_1.tgz' and '{FOLDER}' in parents")
if OLD_:   # the saved, signed-in phone
    fetch("vphone_state_1.tgz", W + "state.tgz"); sh(f"rm -rf {W}avd; cd {W} && tar xzf state.tgz && rm state.tgz; find {W}avd -name '*.lock' -delete", 600); log("saved phone put back", os.path.isdir(W + "avd/t.avd"))
subprocess.Popen(f"{S}/emulator""", 1)
exec(code)
from PIL import Image
HAVE = PK in sh(A + f"shell pm list packages {PK}"); r = "Success" if HAVE else sh(A + f"install -g {W}app.apk", 400); log("app already there", HAVE, "install", "Success" in r)
[sh(A + "shell input keyevent 24") for _ in range(16)]   # volume up
for c_ in ("settings put system sound_effects_enabled 0", "settings put system haptic_feedback_enabled 0", "settings put system lockscreen_sounds_enabled 0", "settings put global heads_up_notifications_enabled 0", "settings put system notification_sound null", "cmd notification set_dnd alarms", "cmd media_session volume --stream 1 --set 0", "cmd media_session volume --stream 2 --set 0", "cmd media_session volume --stream 5 --set 0", "cmd media_session volume --stream 4 --set 0", f"cmd notification set_notifications_enabled {PK} true", f"pm grant {PK} android.permission.POST_NOTIFICATIONS"): sh(A + "shell " + c_, 15)   # only the voice may be heard in a recording
log("quiet mode", sh(A + "shell settings get global zen_mode", 15), "| voice volume", sh(A + "shell cmd media_session volume --stream 3 --get", 15)[-60:])
sh(A + "shell settings put system screen_off_timeout 2147483647"); sh(A + "shell svc power stayon true"); sh(A + "logcat -G 64K")
sys.path.insert(0, W + "pb"); os.makedirs(W + "pb", exist_ok=True); PR = S + "/emulator/lib/"
log("control parts", sh(f"python -m grpc_tools.protoc -I{PR} --python_out={W}pb --grpc_python_out={W}pb {PR}emulator_controller.proto", 60)[-200:] or "ok")
ST = None
try:
    import grpc, emulator_controller_pb2 as pb, emulator_controller_pb2_grpc as pg
    ST = pg.EmulatorControllerStub(grpc.insecure_channel("localhost:8554", options=[("grpc.max_receive_message_length", 64 << 20)]))
except Exception as e: log("control", type(e).__name__)
sh(A + f"shell monkey -p {PK} -c android.intent.category.LAUNCHER 1"); time.sleep(12)
USER, PW, KEY = "phone", secrets.token_urlsafe(9), secrets.token_urlsafe(12); REC = {"on": False, "data": b"", "err": ""}; STOP = threading.Event(); BAD = [0]; SH = threading.Lock()
def adb(*a, t=30): return subprocess.run(["adb" if False else S + "/platform-tools/adb", *a], capture_output=True, timeout=t).stdout
def rec(sec):
    REC.update(on=True, data=b"", err=""); t = time.time(); b = []
    try:
        fm = pb.AudioFormat(samplingRate=44100, channels=pb.AudioFormat.Stereo, format=pb.AudioFormat.AUD_FMT_S16); call = ST.streamAudio(fm, timeout=sec + 5)
        for p in call:
            b.append(p.audio)
            if time.time() - t > sec or not REC["on"]: call.cancel(); break
    except Exception as e: REC["err"] = type(e).__name__ + " " + str(e)[:150]
    f = io.BytesIO(); w = wave.open(f, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(b"".join(b)); w.close(); REC.update(on=False, data=f.getvalue())
def save():
    sh(A + "shell sync", 30); sh(A + "emu avd stop", 20); sh(f"cd {W} && tar --exclude='*.lock' --exclude=cache.img -czf state.tgz avd", 900); sh(A + "emu avd start", 20)
    old = q1(f"name='vphone_state_1.tgz' and '{FOLDER}' in parents"); D.d.files().create(body={"name": "vphone_state_1.tgz", "parents": [FOLDER]}, media_body=MediaFileUpload(W + "state.tgz", resumable=True, chunksize=32 << 20), fields="id").execute(num_retries=5)
    for o in old: D.d.files().delete(fileId=o["id"]).execute()
    log("phone saved", os.path.getsize(W + "state.tgz") >> 20, "MB"); os.remove(W + "state.tgz")
PAGE = """<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>Phone</title><style>body{margin:0;background:#111;color:#eee;font:16px sans-serif;text-align:center}img{height:74vh;touch-action:none;border:1px solid #444;user-select:none}input{font-size:17px;padding:8px;width:58%}button{font-size:16px;padding:9px 12px;margin:3px}</style>
<form style=padding:8px onsubmit="go(event)"><b>Log in here</b><br><input id=em type=email autocomplete=off placeholder='Email or mobile number'><br><input id=pw type=password autocomplete=off placeholder='Meta password' style=margin-top:6px><br><button>Log in</button> <span id=st></span></form><div style=padding:4px>If Meta asks for a code: tap its box in the picture, type the code below the picture, press Send.</div><img id=s draggable=false><div><input id=t type=password autocomplete=off placeholder='type here'><button onclick=snd()>Send</button><br><label><input type=checkbox style=width:auto onchange="t.type=this.checked?'text':'password'"> show what I type</label></div>
<div><button onclick="k('back')">Back</button><button onclick="k('home')">Home</button><button onclick="k('del')">Delete 1</button><button onclick="k('clear')">Clear box</button><button onclick="k('enter')">Enter</button></div><script>
async function go(e){e.preventDefault();const S=document.getElementById('st'),E=document.getElementById('em'),W=document.getElementById('pw');S.textContent='Working, about 15 seconds...';const r=await P('login',{e:E.value,p:W.value});W.value='';S.textContent=await r.text()}const s=document.getElementById('s'),t=document.getElementById('t');let d;const P=(u,b)=>fetch(u,{method:'POST',body:JSON.stringify(b),headers:{'X-K':'__KEY__'}});
async function loop(){try{const r=await fetch('s.jpg?'+Date.now());if(r.ok){const u=URL.createObjectURL(await r.blob());const o=s.src;s.src=u;if(o)setTimeout(()=>URL.revokeObjectURL(o),500)}}catch(e){}setTimeout(loop,150)}loop();
const xy=e=>{const r=s.getBoundingClientRect();return[(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height]};s.onpointerdown=e=>{d=xy(e);e.preventDefault()};s.onpointerup=e=>{if(d){P('touch',{a:d,b:xy(e)});d=null}};
function snd(){P('text',{t:t.value});t.value=''}t.onkeydown=e=>{if(e.key=='Enter')snd()};function k(n){P('key',{n})}</script>"""
KEYS = {"back": ["4"], "home": ["3"], "del": ["67"], "enter": ["66"], "paste": ["279"], "clear": ["123"] + ["67"] * 60}
def ui_(): adb("shell", "uiautomator", "dump", "/sdcard/u.xml"); return adb("shell", "cat", "/sdcard/u.xml").decode("utf-8", "replace")
def mid(b): v = [int(x) for x in re.findall(r"\d+", b)]; return [str((v[0] + v[2]) // 2), str((v[1] + v[3]) // 2)]
def typ(t): adb("shell", "input", "text", "'" + t.replace("'", "'\\''").replace("%s", "%%s").replace(" ", "%s") + "'")
def boxes(x): return [(n, re.search(r'bounds="([^"]+)"', n)[1]) for n in re.findall(r"<node [^>]+>", x) if 'class="android.widget.EditText"' in n]
def press(x, names):
    for w in names:
        m = re.search(r'(?:text|content-desc)="' + w + r'"[^>]*bounds="([^"]+)"', x)
        if m: adb("shell", "input", "tap", *mid(m[1])); return True
    return False
def login(e, p):   # types the two things into the app's own boxes; nothing is kept or logged
    x = ui_()
    if press(x, ["Get started with Meta AI"]): time.sleep(4); x = ui_()
    b = boxes(x)
    if not b: return "No login box on the phone now. Look at the picture."
    adb("shell", "input", "tap", *mid(b[0][1])); time.sleep(.5); typ(e); time.sleep(.5); press(ui_(), ["Next", "Continue"])
    for _ in range(8):
        time.sleep(1.5); x = ui_(); q = [c for c in boxes(x) if 'password="true"' in c[0]]
        if q: adb("shell", "input", "tap", *mid(q[0][1])); time.sleep(.5); typ(p); time.sleep(.5); press(ui_(), ["Log in", "Log In", "Next", "Continue"]); return "Done. Look at the picture."
    return "No password box came. Look at the picture: Meta may want a code."
class HH(BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def out(s, c, b, t="text/plain; charset=utf-8", h={}):
        b = b if isinstance(b, bytes) else str(b).encode(); s.send_response(c); s.send_header("Content-Type", t); s.send_header("Content-Length", str(len(b))); s.send_header("Cache-Control", "no-store"); [s.send_header(*x) for x in h.items()]; s.end_headers(); s.wfile.write(b)
    def ok(s):
        if BAD[0] > 40: s.out(429, "locked"); return False
        g = s.headers.get("Authorization", ""); w = "Basic " + base64.b64encode(f"{USER}:{PW}".encode()).decode()
        if hmac.compare_digest(g.encode(), w.encode()): return True
        if g: BAD[0] += 1; time.sleep(1)
        s.out(401, "password needed", h={"WWW-Authenticate": 'Basic realm="phone"'}); return False
    def do_GET(s):
        if not s.ok(): return
        u = urlparse(s.path); q = parse_qs(u.query)
        try:
            if u.path == "/": s.out(200, PAGE.replace("__KEY__", KEY), "text/html; charset=utf-8")
            elif u.path == "/s.jpg":
                with SH: b = adb("exec-out", "screencap", "-p")
                f = io.BytesIO(); im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((720, 1600)); im.save(f, "JPEG", quality=70); s.out(200, f.getvalue(), "image/jpeg")
            elif u.path == "/ui": adb("shell", "uiautomator", "dump", "/sdcard/u.xml"); s.out(200, adb("shell", "cat", "/sdcard/u.xml"))
            elif u.path == "/rec": s.out(200, json.dumps(dict(on=REC["on"], bytes=len(REC["data"]), err=REC["err"], control=ST is not None)))
            elif u.path == "/rec.wav": s.out(200, REC["data"], "audio/wav")
            else: s.out(404, "no")
        except Exception as e: s.out(500, type(e).__name__)
    def do_POST(s):
        if not s.ok(): return
        if not hmac.compare_digest(s.headers.get("X-K", "").encode(), KEY.encode()): return s.out(403, "no")
        try:
            b = json.loads(s.rfile.read(min(int(s.headers.get("Content-Length", 0)), 200000)) or b"{}"); p = urlparse(s.path).path
            if p == "/touch":
                (a, c), (e, f) = b["a"], b["b"]; v = [str(int(float(x) * m)) for x, m in ((a, 1080), (c, 2340), (e, 1080), (f, 2340))]
                adb("shell", "input", *(["tap", *v[:2]] if abs(a - e) + abs(c - f) < .02 else ["swipe", *v, "300"]))
            elif p == "/text":   # plain letters are typed; the shell gets them safely quoted
                t = str(b["t"])
                if t.isascii(): adb("shell", "input", "text", "'" + t.replace("'", "'\\''").replace("%s", "%%s").replace(" ", "%s") + "'")
                else: ST.setClipboard(pb.ClipData(text=t), timeout=10); time.sleep(.6); adb("shell", "input", "keyevent", "279")
            elif p == "/login": return s.out(200, login(str(b["e"]).strip(), str(b["p"])))
            elif p == "/key": adb("shell", "input", "keyevent", *KEYS[b["n"]])
            elif p == "/rec": threading.Thread(target=rec, args=(min(int(b.get("sec", 60)), 900),), daemon=True).start()
            elif p == "/recstop": REC["on"] = False
            elif p == "/save": threading.Thread(target=save, daemon=True).start()
            elif p == "/stop": STOP.set()
            else: return s.out(404, "no")
            s.out(200, "ok")
        except Exception as e: s.out(500, type(e).__name__)
threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", 8099), HH).serve_forever, daemon=True).start()
sh(f"curl -sSL -o {W}cf https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x {W}cf", 90)
subprocess.Popen(f"{W}cf tunnel --no-autoupdate --url http://127.0.0.1:8099 > {W}cf.txt 2>&1", shell=True); URL = ""
for _ in range(30):
    time.sleep(2); m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", open(W + "cf.txt").read())
    if m: URL = m[0]; break
log("page ready", bool(URL)); from googleapiclient.http import MediaIoBaseUpload
body = MediaIoBaseUpload(io.BytesIO(json.dumps(dict(url=URL, user=USER, pw=PW, key=KEY, at=time.time())).encode()), mimetype="application/json"); o = q1(f"name='vphone_link.json' and '{FOLDER}' in parents")
D.d.files().update(fileId=o[0]["id"], media_body=body).execute() if o else D.d.files().create(body={"name": "vphone_link.json", "parents": [FOLDER]}, media_body=body, fields="id").execute()
STOP.wait(int(os.environ.get("MINUTES", "300")) * 60); log("closed"); sh(A + "emu kill", 20)
