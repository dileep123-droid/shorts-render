# 22 Dec owner: delete from R2 ONLY files that are in Drive "BuBu TV Archive/R2/<same path>" with the SAME size; list what still needs copying.
#   python r2_exact.py dry     -> counts per folder (nothing deleted)
#   python r2_exact.py delete  -> deletes exactly the matched files (same rules), record saved to Drive "BuBu TV Archive/r2_cleanup_<stamp>.json"
# Protected (4 Dec rule): app folders (only s2work/ is touched), s2work/shorts1/sfx, s2work/shorts1/gh_prod, s2work/rvc2, meta_tunnel, _transfer,
# anything changed in the last 14 days. s2work/ai_lane is not listed (4.6M job files; Drive has almost none). Public log = counts only.
import json, os, sys, time, collections, urllib.parse, boto3, datetime
from botocore.config import Config
import drive_io
MODE = sys.argv[1]
if MODE == "space":
    import json as _j
    r = drive_io._api("https://www.googleapis.com/drive/v3/about?fields=storageQuota"); r = r if isinstance(r, dict) else _j.load(r)
    q = r["storageQuota"]; print("RESULT drive space: limit %.0f GB | used %.0f GB | free %.0f GB" % (int(q.get("limit", 0)) / 1e9, int(q["usage"]) / 1e9, (int(q.get("limit", 0)) - int(q["usage"])) / 1e9)); sys.exit(0)
S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
B = "eduorbex-media"
def q(qs, tok=None):
    p = {"q": qs, "fields": "nextPageToken,files(id,name,size,mimeType,md5Checksum)", "pageSize": 1000}
    if tok: p["pageToken"] = tok
    r = drive_io._api("https://www.googleapis.com/drive/v3/files?" + urllib.parse.urlencode(p)); return r if isinstance(r, dict) else json.load(r)
def kids(pid):
    out = []; tok = None
    while True:
        r = q(f"'{pid}' in parents and trashed=false", tok); out += r.get("files", []); tok = r.get("nextPageToken")
        if not tok: return out
pid = "root"
for part in ["BuBu TV Archive", "R2"]: pid = [f for f in kids(pid) if f["name"] == part and f["mimeType"].endswith("folder")][0]["id"]
DRV = {}; MD5 = {}
def walk(pid, path):
    for f in kids(pid):
        p = (path + "/" + f["name"]).strip("/")
        if f["mimeType"].endswith("folder"): walk(f["id"], p)
        elif p in DRV: DRV[p] = -1   # duplicate names in Drive -> never treat as an exact copy
        else: DRV[p] = int(f.get("size", 0) or 0); MD5[p] = f.get("md5Checksum", "")
walk(pid, ""); print("drive files", len(DRV), flush=True)
# 22 Dec owner OK ("delete the completed ones, 1000% sure; app must be safe"): ONLY these groups may be deleted, each file only if
# Drive has the same path + same size. Everything else on R2 is never touched (app, clips, prod1, library, voices, workers, ai_lane...).
ch = json.loads(S3.get_object(Bucket=B, Key="s2work/orch/chain.json")["Body"].read()); LATEST = ch["base"]
KEEP_INC = {str(x).split("/")[-1] for x in (ch.get("incs") or [])}
print("latest boss snapshot kept:", LATEST, "| incs kept:", len(KEEP_INC), flush=True)
cut = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=14)
APP_UNUSED = ("_img_backup/", "covers/_png_backup/", "_samples/", "reels_sample/", "voice_demo/", "debug-builds/", "instrumentals_preview/", "csat_samples/")
if MODE == "delete": APP_UNUSED = ()   # 22 Dec: app folders are never deleted in this run (their Drive copy is not finished)
DUPS = ("s2work/cinekit/", "s2work/backups/", "s2work/longform/", "s2work/shorts_cut/", "s2work/shorts1/")
NEVER = ("s2work/shorts1/sfx/", "s2work/shorts1/gh_prod/", "s2work/shorts1/out/")
def group(k, lm):
    if k.startswith("s2work/orch/base/"):
        stamp = k.split("/")[3]
        return None if stamp >= LATEST else "boss_old_snapshots"
    if k.startswith("s2work/orch/inc/"):
        return None if k.split("/")[3] in KEEP_INC else "boss_old_savepoints"
    if k.startswith(NEVER): return None
    if k.startswith(DUPS) and lm < cut: return "dup_" + k.split("/")[1]
    if k.startswith(APP_UNUSED) and lm < cut: return "app_unused_" + k.split("/")[0].strip("_")
    return None
ET = {}
pg = S3.get_paginator("list_objects_v2"); st = collections.defaultdict(lambda: collections.Counter()); DEL = []
for pre in ("s2work/orch/base/", "s2work/orch/inc/") + DUPS + APP_UNUSED:
    for page in pg.paginate(Bucket=B, Prefix=pre):
        for o in page.get("Contents", []):
            k, s = o["Key"], o["Size"]; t = group(k, o["LastModified"])
            if t is None: st["kept_" + pre.strip("/").replace("/", "_")]["keep_protected_n"] += 1; st["kept_" + pre.strip("/").replace("/", "_")]["keep_protected_b"] += s; continue
            c = st[t]
            if s > 0 and DRV.get(k) == s and MD5.get(k): c["exact_n"] += 1; c["exact_b"] += s; DEL.append(k); ET[k] = o["ETag"].strip('"')
            elif k in DRV: c["size_diff_n"] += 1; c["size_diff_b"] += s
            else: c["copy_n"] += 1; c["copy_b"] += s
assert all(group(k, datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc)) for k in DEL)
assert not any(k.startswith("s2work/orch/base/" + LATEST) for k in DEL) and not any(k.startswith(NEVER) for k in DEL)
G = lambda b: f"{b / 1e9:.1f} GB"
for t in sorted(st, key=lambda t: -sum(v for k, v in st[t].items() if k.endswith("_b"))):
    c = st[t]; print(f"RESULT {t}: exact-on-Drive {c['exact_n']} ({G(c['exact_b'])}) | NOT on Drive {c['copy_n']} ({G(c['copy_b'])}) | size differs {c['size_diff_n']} ({G(c['size_diff_b'])}) | protected/recent {c['keep_protected_n']} ({G(c['keep_protected_b'])})")
T = lambda f: sum(st[t][f] for t in st)
print(f"RESULT TOTAL exact {T('exact_n')} ({G(T('exact_b'))}) | not on Drive {T('copy_n')} ({G(T('copy_b'))}) | size differs {T('size_diff_n')} | protected/recent {T('keep_protected_n')} ({G(T('keep_protected_b'))})")
if MODE in ("check", "delete"):
    import hashlib, concurrent.futures as cf
    def same(k):
        if "-" not in ET[k]: return ET[k] == MD5[k], 0
        h = hashlib.md5(); b = S3.get_object(Bucket=B, Key=k)["Body"]
        for ch in iter(lambda: b.read(8 << 20), b""): h.update(ch)
        return h.hexdigest() == MD5[k], 1
    ok, bad, rd = [], [], 0
    def same2(k):
        try: return same(k)
        except Exception as e: print("RESULT read error", type(e).__name__, str(e)[:80], flush=True); return False, 0
    with cf.ThreadPoolExecutor(12) as ex:
        for k, (m, r) in zip(DEL, ex.map(same2, DEL)):
            rd += r; (ok if m else bad).append(k)
    print(f"RESULT content check (MD5): same {len(ok)} | DIFFERENT {len(bad)} (kept) | read in full {rd}", flush=True)
    if len(bad) > max(5, len(DEL) // 100): print("RESULT STOP: too many content differences - nothing deleted"); sys.exit(1)
    if MODE == "check": print("RESULT check only - nothing deleted"); sys.exit(0)
    DEL = ok
    stamp = time.strftime("%Y%m%d_%H%M"); json.dump(DEL, open("/tmp/rec.json", "w"))
    arch = [f for f in kids("root") if f["name"] == "BuBu TV Archive"][0]["id"]
    drive_io.put_file("/tmp/rec.json", arch, f"r2_cleanup_{stamp}.json"); print("RESULT record saved to Drive", len(DEL), flush=True)
    n = 0
    for i in range(0, len(DEL), 1000):
        r = S3.delete_objects(Bucket=B, Delete={"Objects": [{"Key": k} for k in DEL[i:i + 1000]], "Quiet": True}); n += len(DEL[i:i + 1000]) - len(r.get("Errors", []))
    print(f"RESULT deleted {n} of {len(DEL)}")
