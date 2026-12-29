# 21 Dec 2026 owner: "control the workers through Google Drive" (R2 bill $93 was mostly polling).
# LaneS3(real_s3) looks like a boto3 S3 client. Keys under s2work/ai_lane/ (inbox, STOP, heartbeats, answers, results) live in ONE
# Google Drive folder (file name = full key); worker configs (s2work/ai_lane/workers/w<a>_*.json) and everything else stay on R2.
# Drive login = limited "drive.file" scope (sees only files this app made). Credentials: env DRIVE_LANE (json) or the laptop file.
# One folder listing per process every LIST_S seconds answers all "does it exist / list prefix" questions, so polling costs ~3 calls/min.
import os, io, re, json, time, threading
import datetime as _DTM   # 21 Dec: own name - judge.py does 'from datetime import datetime' in the same namespace
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload, MediaIoBaseDownload

LIST_S = float(os.environ.get("LANE_LIST_S", "20"))
RECENT_H = float(os.environ.get("LANE_RECENT_H", "0"))   # 0 = the whole folder is listed
_R2_KEEP = re.compile(r"^s2work/ai_lane/workers/w\d+_")   # worker configs: written once, read once -> stay on R2


DRVWHY26_ = {}
def drvwait26_(i, e):   # 26 Dec: Google's advice for 403/429: 2^n seconds plus a random part, at most 32; the reason is printed once a minute
    import random
    s = str(e)
    if "403" in s or "429" in s:
        DRVWHY26_["last"] = time.time()
        r = (re.findall(r"'reason': '(\w+)'", s + str(getattr(e, "error_details", ""))) or [s[-160:]])[0]; DRVWHY26_[r] = DRVWHY26_.get(r, 0) + 1
        if time.time() - DRVWHY26_.get("t", 0) > 60: DRVWHY26_["t"] = time.time(); print(time.strftime("%H:%M:%S"), "DRIVE SLOW DOWN", {k: v for k, v in DRVWHY26_.items() if k not in ("t", "last")}, flush=True)
        time.sleep(min(2 ** i, 32) + random.random() * 4)
    else: time.sleep(min(2 * (i + 1), 12) + random.random())


class _NoKey(Exception):
    def __init__(self, k):
        super().__init__("NoSuchKey " + k); self.response = {"Error": {"Code": "NoSuchKey"}}


def _creds():
    j = os.environ.get("DRIVE_LANE")
    if j:
        d = json.loads(j)
    else:
        raise SystemExit("DRIVE_LANE is not set")
    c = Credentials(None, refresh_token=d["refresh_token"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=d["client_id"], client_secret=d["client_secret"], scopes=["https://www.googleapis.com/auth/drive.file"])
    return c, d["folder"]


class LaneS3:
    def __init__(self, real=None, folder=None):
        self.dead = set()
        self.real = real; c, f0 = _creds(); self.folder = folder or f0; self.c = c
        self.L = threading.Lock(); self.idx = {}; self.t = 0; self.calls = 0
        self.tl = threading.local()

    @property
    def d(self):   # googleapiclient objects are not thread safe: one per thread
        if not getattr(self.tl, "d", None): self.tl.d = build("drive", "v3", credentials=self.c, cache_discovery=False)
        return self.tl.d

    def _reset(self, http=None):   # 22 Dec: a dropped connection stays in httplib2's cache -> every retry failed with BrokenPipeError and the worker died
        for h in (http, getattr(getattr(self.tl, "d", None), "_http", None)):
            h = getattr(h, "http", h)
            cs = getattr(h, "connections", None)
            if cs:
                for c in list(cs.values()):
                    try: c.close()
                    except Exception: pass
                cs.clear()

    @staticmethod
    def _temp(e):
        s = str(e)
        return isinstance(e, OSError) or type(e).__name__ in ("IncompleteRead", "BadStatusLine", "RemoteDisconnected", "CannotSendRequest", "ResponseNotReady", "ServerNotFoundError", "TransportError") or any(x in s for x in ("403", "429", "500", "502", "503", "timed out", "Connection", "SSL", "10054", "forcibly closed"))

    def _ex(self, req):
        for i in range(9):
            try:
                self.calls += 1; return req.execute()
            except Exception as e:
                if self._temp(e) and i < 8: self._reset(getattr(req, "http", None)); drvwait26_(i, e); continue
                raise

    def _lane(self, k): return True   # 23 Dec owner: R2 is never used, everything is on Drive

    def _pages(self, q, new, tok=None, part=None):
        while True:
            r = self._ex(self.d.files().list(q=q, pageSize=1000, pageToken=tok, fields="nextPageToken,files(id,name,modifiedTime,size)"))
            for f in r.get("files", []):
                if f["id"] in self.dead: continue
                o = new.get(f["name"])
                if not o or f["modifiedTime"] > o["modifiedTime"]: new[f["name"]] = f
            tok = r.get("nextPageToken")
            if part is not None: part["tok"] = tok
            if not tok: return new

    def _refresh(self, force=False):   # 26 Dec: whole-folder listings cost 10,000-21,000 of the 325,000 points a minute -> shared list, recent files only, and never again from page 1
        with self.L:
            if not force and time.time() - self.t < LIST_S * (2.5 if time.time() - DRVWHY26_.get("last", 0) < 120 else 1): return   # 28 Dec: Google said "too many calls" in the last 2 minutes -> ask less often until it is quiet
            now = time.time(); q = f"'{self.folder}' in parents and trashed=false"; first = not self.t or force
            g = time.gmtime; since = lambda t: " and modifiedTime > '" + time.strftime("%Y-%m-%dT%H:%M:%S", g(t)) + "'"
            fn = os.path.join(os.environ.get("LANE_IDX") or "-", "idx_" + self.folder + ".json")
            if first and os.path.exists(fn) and time.time() - os.path.getmtime(fn) < 6 * 3600:   # the boss listed the folder once for all its programs
                j = json.load(open(fn, encoding="utf-8")); j["idx"].update(self.idx); self.idx = j["idx"]; self.t = j["t"]; self.tf = now; first = False
            if first and RECENT_H: self.idx.update(self._pages(q + since(now - RECENT_H * 3600), {})); self.t = self.tf = now; return
            if first or (not RECENT_H and now - getattr(self, "tf", 0) > 6 * 3600):
                p = getattr(self, "part", None)
                if not p or now - p["t"] > 900: p = self.part = {"t": now, "new": {}, "tok": None}
                self._pages(q, p["new"], p["tok"], p); self.part = None; self.idx = p["new"]; self.t = p["t"]; self.tf = now; return
            self.idx.update(self._pages(q + since(self.t - 90), {})); self.t = now

    def _find(self, k, old=True):
        self._refresh()
        f = self.idx.get(k)
        if not f and RECENT_H and old:   # an older file: asked by its name, once
            a = self.__dict__.setdefault("asked", set())
            if k not in a:
                n = self._pages(f"'{self.folder}' in parents and trashed=false and name='" + k.replace("\\", "\\\\").replace("'", "\\'") + "'", {}); a.add(k)
                f = n.get(k)
                if f: self.idx.setdefault(k, f)
        return f

    def _prefix(self, p):
        self._refresh()
        if RECENT_H and p:
            a = self.__dict__.setdefault("askedp", set())
            if p not in a:
                n = self._pages(f"'{self.folder}' in parents and trashed=false and name contains '" + p.replace("'", "\\'") + "'", {}); a.add(p)
                for k, f in n.items():
                    if k.startswith(p): self.idx.setdefault(k, f)

    # ---- boto3-like API ----
    def get_object(self, Bucket, Key, **kw):
        if not self._lane(Key): return self.real.get_object(Bucket=Bucket, Key=Key, **kw)
        f = self._find(Key)
        if not f: raise _NoKey(Key)
        memo26 = self.__dict__.setdefault("memo26", {}); mk_ = (f["id"], f["modifiedTime"])   # 26 Dec: 480 waiting chats read the same status file every 15 s; an unchanged file is not downloaded again
        if memo26.get(Key, (0,))[0] == mk_: b = memo26[Key][1]; return {"Body": io.BytesIO(b), "ContentLength": len(b), "LastModified": _dt(f["modifiedTime"])}
        for i in range(9):   # 22 Dec: reads had no retry at all
            buf = io.BytesIO(); dl = MediaIoBaseDownload(buf, self.d.files().get_media(fileId=f["id"]))
            try:
                done = False
                while not done: _, done = dl.next_chunk()
                break
            except Exception as e:
                if "404" in str(e):
                    with self.L: self.idx.pop(Key, None)
                    raise _NoKey(Key)
                if self._temp(e) and i < 8: self._reset(); drvwait26_(i, e); continue
                raise
        self.calls += 1; b = buf.getvalue()
        if len(b) < 60000:
            if len(memo26) > 6000: memo26.clear()
            memo26[Key] = (mk_, b)
        return {"Body": io.BytesIO(b), "ContentLength": len(b), "LastModified": _dt(f["modifiedTime"])}

    def head_object(self, Bucket, Key, **kw):
        if not self._lane(Key): return self.real.head_object(Bucket=Bucket, Key=Key, **kw)
        f = self._find(Key)
        if not f: raise _NoKey(Key)
        return {"ContentLength": int(f.get("size") or 0), "LastModified": _dt(f["modifiedTime"])}

    def put_object(self, Bucket, Key, Body=b"", ContentType="application/octet-stream", IfNoneMatch=None, **kw):
        if not self._lane(Key): return self.real.put_object(Bucket=Bucket, Key=Key, Body=Body, ContentType=ContentType, **({"IfNoneMatch": IfNoneMatch} if IfNoneMatch else {}), **kw)
        b = Body if isinstance(Body, bytes) else (Body.read() if hasattr(Body, "read") else str(Body).encode())
        f = self._find(Key, IfNoneMatch == "*")
        if f and IfNoneMatch == "*": raise Exception("PreconditionFailed 412 " + Key)
        m = MediaIoBaseUpload(io.BytesIO(b), mimetype=ContentType or "application/octet-stream", resumable=len(b) > 5_000_000)
        if f:
            r = self._ex(self.d.files().update(fileId=f["id"], media_body=m, fields="id,name,modifiedTime,size"))
        else:
            r = self._ex(self.d.files().create(body={"name": Key, "parents": [self.folder]}, media_body=m, fields="id,name,modifiedTime,size"))
        with self.L: self.idx[Key] = r
        return {}

    def delete_object(self, Bucket, Key, **kw):
        if not self._lane(Key): return self.real.delete_object(Bucket=Bucket, Key=Key, **kw)
        f = self._find(Key)
        if not f: return {}
        self.dead.add(f["id"])
        try: self._ex(self.d.files().delete(fileId=f["id"]))
        except Exception as e:
            if "404" not in str(e): raise
        with self.L: self.idx.pop(Key, None)
        return {}

    def list_objects_v2(self, Bucket, Prefix="", MaxKeys=1000, **kw):
        if not self._lane(Prefix):
            return self.real.list_objects_v2(Bucket=Bucket, Prefix=Prefix, MaxKeys=MaxKeys, **kw)
        self._prefix(Prefix)
        ks = sorted(k for k in list(self.idx) if k.startswith(Prefix))[:MaxKeys]
        c = [{"Key": k, "LastModified": _dt(self.idx[k]["modifiedTime"]), "Size": int(self.idx[k].get("size") or 0)} for k in ks]
        return {"Contents": c, "KeyCount": len(c)} if c else {"KeyCount": 0}

    def generate_presigned_url(self, *a, **kw): return self.real.generate_presigned_url(*a, **kw)

    def __getattr__(self, n): return getattr(self.real, n)


def _dt(s): return _DTM.datetime.fromisoformat(s.replace("Z", "+00:00"))

def boot_get(key):   # one small file by exact name, in any folder this app made
    L = LaneS3(); r = L._ex(L.d.files().list(q="name='%s' and trashed=false" % key, orderBy="modifiedTime desc", pageSize=1, fields="files(id)"))["files"]
    if not r: raise _NoKey(key)
    return L._ex(L.d.files().get_media(fileId=r[0]["id"]))
