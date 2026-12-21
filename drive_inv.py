# 22 Dec owner: what is already in Drive "BuBu TV Archive/R2"? Read-only walk; public log prints only folder names + counts + sizes.
import json, urllib.parse, collections, drive_io
def q(qs, tok=None):
    p={"q": qs, "fields": "nextPageToken,files(id,name,size,mimeType)", "pageSize": 1000}
    if tok: p["pageToken"]=tok
    r=drive_io._api("https://www.googleapis.com/drive/v3/files?" + urllib.parse.urlencode(p)); return r if isinstance(r,dict) else json.load(r)
def kids(pid):
    out=[]; tok=None
    while True:
        r=q(f"'{pid}' in parents and trashed=false", tok); out+=r.get("files",[]); tok=r.get("nextPageToken")
        if not tok: return out
pid="root"
for part in "BuBu TV Archive/R2".split("/"):
    m=[f for f in kids(pid) if f["name"]==part and f["mimeType"].endswith("folder")]
    if not m: print("RESULT folder not found:", part); raise SystemExit
    pid=m[0]["id"]
C=collections.Counter(); S=collections.Counter()
def walk(pid, path, depth):
    for f in kids(pid):
        p=path+"/"+f["name"]
        if f["mimeType"].endswith("folder"): walk(f["id"], p, depth+1)
        else:
            top="/".join(p.strip("/").split("/")[:2]); C[top]+=1; S[top]+=int(f.get("size",0) or 0)
walk(pid,"",0)
for k in sorted(S, key=lambda k:-S[k]): print(f"RESULT {k}: files {C[k]} | {S[k]/1e9:.1f} GB")
print(f"RESULT TOTAL files {sum(C.values())} | {sum(S.values())/1e9:.1f} GB")
