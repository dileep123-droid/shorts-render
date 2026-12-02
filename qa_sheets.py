# qa_sheets.py (2 Dec 2026) - clip quality check runs on GitHub, not the laptop (owner rule: nothing heavy on the laptop).
# For each R2 clip folder: 3 frames per clip (start/middle/end), 4 clips per row, 24 clips per sheet, labelled with the clip id.
# Sheets go to R2 s2work/qa_sheets/<folder>/sheet_NN.jpg; the laptop downloads only these small JPGs.
#   python qa_sheets.py "ai_1971_13_days_ended_war,ai_antwerp_diamond_heist_2003"
import os, sys, subprocess, tempfile, boto3
from botocore.config import Config
from PIL import Image, ImageDraw
S = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                 aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
B = "eduorbex-media"; FF = "./ff/ffmpeg" if os.path.exists("./ff/ffmpeg") else "ffmpeg"
def keys(prefix):
    out, tok = [], None
    while True:
        kw = {"Bucket": B, "Prefix": prefix, "MaxKeys": 1000}
        if tok: kw["ContinuationToken"] = tok
        r = S.list_objects_v2(**kw); out += [o["Key"] for o in r.get("Contents", []) if o["Key"].endswith(".mp4")]
        if not r.get("IsTruncated"): return sorted(out)
        tok = r["NextContinuationToken"]
def dur(p):
    r = subprocess.run([FF.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip()
    try: return float(r)
    except Exception: return 5.0
H = 220
for folder in sys.argv[1].split(","):
    folder = folder.strip(); ks = keys(f"s2work/shorts1/clips/{folder}/"); print(folder, len(ks), "clips", flush=True)
    tiles = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, k in enumerate(ks):
            p = os.path.join(tmp, "c.mp4"); S.download_file(B, k, p); d = dur(p); ims = []
            for j, t in enumerate((0.3, d / 2, max(0.3, d - 0.4))):
                f = os.path.join(tmp, f"f{j}.jpg")
                subprocess.run([FF, "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", p, "-frames:v", "1", "-vf", f"scale=-2:{H}", f])
                if os.path.exists(f): ims.append(Image.open(f).convert("RGB").copy()); os.remove(f)
            w = sum(im.width for im in ims) or 390; tile = Image.new("RGB", (w, H + 22), "black"); x = 0
            for im in ims: tile.paste(im, (x, 22)); x += im.width
            ImageDraw.Draw(tile).text((4, 4), os.path.basename(k)[:-4][-70:] + f"  {d:.1f}s", fill="yellow"); tiles.append(tile)
    for n in range(0, len(tiles), 24):
        grp = tiles[n:n + 24]; cw = max(t.width for t in grp); rows = (len(grp) + 3) // 4
        sheet = Image.new("RGB", (cw * 4, rows * (H + 22)), "gray")
        for i, t in enumerate(grp): sheet.paste(t, ((i % 4) * cw, (i // 4) * (H + 22)))
        f = f"/tmp/sheet_{n // 24 + 1:02d}.jpg"; sheet.save(f, quality=78)
        S.upload_file(f, B, f"s2work/qa_sheets/{folder}/sheet_{n // 24 + 1:02d}.jpg"); print(" sheet", n // 24 + 1, flush=True)
