# opens one app file (kept privately on Drive) on a virtual phone. Pictures and texts go back to Drive only; this log shows short states.
import os, sys, json, time, subprocess, re, io
HERE = os.path.dirname(os.path.abspath(__file__)); exec(open(HERE + "/drive_only.py", encoding="utf-8").read())
from googleapiclient.http import MediaFileUpload
D = LaneS3(); q1 = lambda q: D._ex(D.d.files().list(q=q + " and trashed=false", orderBy="modifiedTime desc", pageSize=50, fields="files(id,name)"))["files"]
FOLDER = q1("name='EDUORBEX_BOSS_WORK' and mimeType='application/vnd.google-apps.folder'")[0]["id"]; W = "/tmp/vp/"; os.makedirs(W + "out", exist_ok=True); T0 = time.time()
def log(*a): print(round(time.time() - T0), *a, flush=True)
def fetch(n, p):
    with open(p, "wb") as o:
        dl = MediaIoBaseDownload(o, D.d.files().get_media(fileId=q1(f"name='{n}' and '{FOLDER}' in parents")[0]["id"]), chunksize=32 << 20); done = False
        while not done: _, done = dl.next_chunk(num_retries=5)
def sh(c, t=60):
    try: r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=t, errors="replace"); return (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired: return "TIMEOUT"
fetch("vphone_app.apk", W + "app.apk"); fetch("vphone_cfg.json", W + "cfg.json"); C = json.load(open(W + "cfg.json")); C["api"] = os.environ.get("API") or C["api"]; PK = C["package"]; log("files here")
S = os.environ.get("ANDROID_HOME") or "/usr/local/lib/android/sdk"; B = S + "/cmdline-tools/latest/bin/"; A = S + "/platform-tools/adb "; IMG = f"system-images;android-{C['api']};google_apis;x86_64"
sh(f"yes | {B}sdkmanager --licenses", 90); sh(f'{B}sdkmanager "emulator" "platform-tools" "{IMG}"', 600); log("image", os.path.isdir(S + "/" + IMG.replace(";", "/")))
os.environ["ANDROID_AVD_HOME"] = W + "avd"; os.makedirs(W + "avd", exist_ok=True)
r = sh(f'echo no | {B}avdmanager create avd -n t -k "{IMG}" -d pixel_5 --force', 90); L = sh(f"{S}/emulator/emulator -list-avds", 30); log("phone made", "t" in L.split(), "" if "t" in L.split() else r[-250:])
if "t" not in L.split(): sys.exit(1)
subprocess.Popen(f"{S}/emulator/emulator -avd t -no-window -no-snapshot -no-boot-anim -gpu swiftshader_indirect -memory 6144 -cores 4 -partition-size 8192 > {W}out/emu.txt 2>&1", shell=True)
for _ in range(60):
    if sh(A + "shell getprop sys.boot_completed", 15) == "1": break
    time.sleep(5)
log("phone started", sh(A + "shell getprop sys.boot_completed", 15) == "1", "| chips", sh(A + "shell getprop ro.product.cpu.abilist"))
r = sh(A + f"install -g {W}app.apk", 400); log("install", r[-200:].replace(PK, "APP"))
def shot(n):
    sh(A + f"exec-out screencap -p > {W}out/{n}.png", 40); sh(A + "shell uiautomator dump /sdcard/u.xml", 40); sh(A + f"pull /sdcard/u.xml {W}out/{n}.xml", 20)
    x = open(W + f"out/{n}.xml", encoding="utf-8", errors="replace").read() if os.path.exists(W + f"out/{n}.xml") else ""; return x
if "Success" in r:
    sh(A + "logcat -c"); sh(A + f"shell monkey -p {PK} -c android.intent.category.LAUNCHER 1")
    for n in range(1, 8):
        time.sleep(14); x = shot(f"s{n}"); alive = bool(sh(A + f"shell pidof {PK}")); front = PK in sh(A + "shell dumpsys activity activities | grep -m1 -E 'mResumedActivity|topResumedActivity'"); log("look", n, "app running", alive, "in front", front, "texts", len(re.findall(r'text="[^"]+"', x)))
    open(W + "out/log.txt", "w").write(sh(A + "logcat -d -t 6000", 60)); log("login screen", "Log in or create an account" in x, "| app running", alive); log("crash lines", len(re.findall(r"FATAL EXCEPTION|Fatal signal", open(W + "out/log.txt").read())))
sh(f"cd {W} && tar czf out.tgz out"); n = f"vphone_out_a{C['api']}_n{os.environ.get('NUM','1')}_" + time.strftime("%H%M%S") + ".tgz"
D.d.files().create(body={"name": n, "parents": [FOLDER]}, media_body=MediaFileUpload(W + "out.tgz"), fields="id").execute(num_retries=5); log("saved", n); sh(A + "emu kill", 20)
