# 29 Dec: one signed-in Android phone on an ARM machine (container, no translation), a password-protected page for the owner's login, sound recording, and copies of the same phone on the same machine.
# The page address and password go only to a private Drive file. This log never shows them, nor anything typed.
import os, sys, json, time, subprocess, re, io, secrets, threading, hmac, base64, wave, socket, struct, traceback, contextlib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); src = open(HERE + "/vphone.py", encoding="utf-8").read()
exec(src[:src.index('S = os.environ.get("ANDROID_HOME")')])
IMG = "redroid/redroid:13.0.0_64only-latest"; SV = "3.3.4"; X_, Y_ = 720, 1560
sh("sudo apt-get update -qq", 120); sh("sudo apt-get install -y -qq adb ffmpeg", 240); sh("sudo apt-get install -y -qq linux-modules-extra-$(uname -r)", 200); sh("sudo modprobe binder_linux devices=binder,hwbinder,vndbinder")
log("tools", "version" in sh("adb version"), sh("grep -c binder /proc/filesystems")); sh(f"docker pull -q {IMG}", 400)
sh(f"curl -sSL -o {W}s.jar https://github.com/Genymobile/scrcpy/releases/download/v{SV}/scrcpy-server-v{SV}", 60); log("sound helper KB", os.path.getsize(W + "s.jar") >> 10)
def busy(t=5):
    f = lambda: [int(z) for z in open("/proc/stat").readline().split()[1:9]]
    a = f(); time.sleep(t); b = [y - x for x, y in zip(a, f())]; return round(100 - 100 * (b[3] + b[4]) / max(1, sum(b)))
class Phone:
    def __init__(s, k, extra=""):
        s.k = k; s.ser = f"localhost:{5554 + k}"; s.A = f"adb -s {s.ser} "; s.subs = []; s.lock = threading.Lock(); s.audio_err = ""
        sh(f"mkdir -p {W}d{k}; docker rm -f ph{k}"); r = sh(f"docker run -d --privileged --name ph{k} -v {W}d{k}:/data {extra} -p 127.0.0.1:{5554 + k}:5555 {IMG} androidboot.redroid_width={X_} androidboot.redroid_height={Y_} androidboot.redroid_dpi=294 androidboot.redroid_fps=15 androidboot.redroid_gpu_mode=guest", 60)
        t = time.time(); s.up = False
        while time.time() - t < 240 and not s.up: sh(f"adb connect {s.ser}", 10); s.up = sh(s.A + "shell getprop sys.boot_completed", 10) == "1"; time.sleep(2)
        sh(s.A + "root", 15); time.sleep(2); sh(f"adb connect {s.ser}", 10)
        for c in ("pm disable-user --user 0 com.android.bluetooth", "svc bluetooth disable", "settings put system screen_off_timeout 2147483647", "svc power stayon true", "settings put system sound_effects_enabled 0", "settings put global heads_up_notifications_enabled 0", "cmd media_session volume --stream 3 --set 15", "cmd media_session volume --stream 0 --set 5"): sh(s.A + "shell " + c, 20)
        log("phone", k, "on", s.up, round(time.time() - t), "s")
    def adb(s, *a, t=30): return subprocess.run(["adb", "-s", s.ser, *a], capture_output=True, timeout=t).stdout
    def install(s): r = "Success" if PK in sh(s.A + f"shell pm list packages {PK}") else sh(s.A + f"install -g {W}app.apk", 400); log("app in", s.k, "Success" in r or r[-100:].replace(PK, "APP"))
    def open(s): return "injected: 1" in sh(s.A + f"shell monkey --pct-syskeys 0 -p {PK} -c android.intent.category.LAUNCHER 1")
    def _server(s, scid, port, opt):
        s.adb("push", W + "s.jar", "/data/local/tmp/s.jar"); sh(s.A + f"forward tcp:{port} localabstract:scrcpy_{scid}")
        p = subprocess.Popen(["adb", "-s", s.ser, "shell", f"CLASSPATH=/data/local/tmp/s.jar app_process / com.genymobile.scrcpy.Server {SV} scid={scid} tunnel_forward=true video=false cleanup=false clipboard_autosync=false raw_stream=true {opt}"], stdout=open(f"{W}out/srv{s.k}_{scid}.txt", "wb"), stderr=subprocess.STDOUT); time.sleep(2.5)
        c = socket.create_connection(("127.0.0.1", port), 10); c.settimeout(None); return p, c
    def sound(s, source="output"):   # always-on sound stream of this phone, changed from 48000 to 44100 as the voice program expects
        with contextlib.suppress(Exception): s.ap.kill(); s.ac.close(); s.ff.kill()
        s.ap, s.ac = s._server("0000000%d" % (s.k % 8) if s.k < 8 else "000001%02d" % s.k, 27000 + s.k, f"control=false audio=true audio_codec=raw audio_source={source}")
        s.ff = subprocess.Popen(["ffmpeg", "-v", "error", "-fflags", "nobuffer", "-probesize", "32", "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", "-", "-f", "s16le", "-ar", "44100", "-ac", "2", "-flush_packets", "1", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0); s.nbytes = 0
        def a(c=s.ac, f=s.ff):
            try:
                while True:
                    b = c.recv(65536)
                    if not b: break
                    s.nbytes += len(b); f.stdin.write(b)
            except Exception as e: s.audio_err = type(e).__name__
        def d(f=s.ff):
            rest = b""
            while True:
                b = f.stdout.read(8192)
                if not b: break
                b = rest + b; n = len(b) // 4 * 4; rest = b[n:]
                with s.lock: [q.append(b[:n]) for q in s.subs]
        threading.Thread(target=a, daemon=True).start(); threading.Thread(target=d, daemon=True).start()
    def control(s): s.cp, s.cc = s._server("000002%02d" % s.k, 28000 + s.k, "control=true audio=false")
    def clip(s, text): b = text.encode(); s.cc.sendall(struct.pack(">BQBI", 9, 0, 0, len(b)) + b); time.sleep(.2)
    def record(s, sec):
        q = []
        with s.lock: s.subs.append(q)
        time.sleep(sec)
        with s.lock: s.subs = [z for z in s.subs if z is not q]
        return np.frombuffer(b"".join(q), np.int16)
def wav(x, p):
    w = wave.open(p, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(x.tobytes()); w.close()
def put(p, n): D.d.files().create(body={"name": n, "parents": [FOLDER]}, media_body=MediaFileUpload(p), fields="id").execute(num_retries=5)
def copies(n):   # stop phone 1, copy its whole memory, start n phones together
    from concurrent.futures import ThreadPoolExecutor
    sh(P[1].A + "shell sync"); sh("docker rm -f " + " ".join(f"ph{k}" for k in range(1, 21)), 90)
    for k in range(2, n + 1): sh(f"sudo rm -rf {W}d{k}; sudo cp -a {W}d1 {W}d{k}", 200)
    with ThreadPoolExecutor(4) as X: L = list(X.map(Phone, range(1, n + 1)))
    P.clear(); P.update({q.k: q for q in L}); return [q.up for q in L]
P = {1: Phone(1)}; P[1].install(); log("opened", P[1].open())
adb = lambda *a, t=30: P[1].adb(*a, t=t); ST = None; REC = {"on": False, "data": b"", "err": ""}
USER, PW, KEY = "phone", secrets.token_urlsafe(9), secrets.token_urlsafe(12); STOP = threading.Event(); BAD = [0]; SH = threading.Lock(); rec = save = lambda *a: None
V = open(HERE + "/vlogin.py", encoding="utf-8").read(); V = V[V.index('PAGE = """'):]
for a, b in (("((a, 1080), (c, 2340), (e, 1080), (f, 2340))", "((a, X_), (c, Y_), (e, X_), (f, Y_))"), ("cloudflared-linux-amd64", "cloudflared-linux-arm64"), ("ST.setClipboard(pb.ClipData(text=t), timeout=10)", "P[1].clip(t)")): assert a in V, a; V = V.replace(a, b)
exec(V[:V.index("STOP.wait(")])
def job(f):   # small test programs come only from the private Drive folder
    n = f["name"][9:-3]; o = io.StringIO(); t = time.time()
    try:
        c = D.d.files().get_media(fileId=f["id"]).execute(num_retries=5).decode()
        exec(c, {**globals(), "print": lambda *a, **k: print(*a, file=o, flush=True)})
    except Exception: o.write("\n" + traceback.format_exc()[-1500:])
    o.write(f"\n[{round(time.time() - t)} s]"); open(W + "o.txt", "w").write(o.getvalue()); put(W + "o.txt", f"varm_out_{n}.txt"); log("test", n, "done", round(time.time() - t), "s")
DONE = set(); END = time.time() + 60 * int(os.environ.get("MINUTES", "240")); T1 = time.time()
while time.time() < END and not STOP.is_set():
    try:
        for f in q1(f"name contains 'varm_cmd_' and '{FOLDER}' in parents and modifiedTime>'{time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(T1 - 5))}'")[::-1]:
            if f["id"] not in DONE: DONE.add(f["id"]); threading.Thread(target=job, args=(f,), daemon=True).start()
    except Exception as e: log("look", type(e).__name__)
    STOP.wait(4)
log("closed")
