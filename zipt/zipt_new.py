# GitHub: many small text files of Drive -> a few zips (the laptop then loads 8 files instead of 40,000). Log shows counts only
import os,re,json,io,time,zipfile,threading,zlib,random
from concurrent.futures import ThreadPoolExecutor as TP
from google.oauth2.credentials import Credentials;from googleapiclient.discovery import build;from googleapiclient.http import MediaIoBaseUpload as U
T=threading.local();K=int(os.environ['PART']);N=int(os.environ['PARTS']);t0=time.time()
def d():
    T.d=getattr(T,'d',None) or build('drive','v3',credentials=Credentials.from_authorized_user_info(json.loads(os.environ['DRIVE_LANE'])),cache_discovery=False);return T.d
JB=json.loads(d().files().get_media(fileId=os.environ['JOB']).execute(num_retries=10))
FS=set(JB['films']);OK=lambda n:(m:=re.match(r'(?:gt_[qs]|gc_)(\d+[a-z]?)_',n)) and m[1] in FS and zlib.crc32(n.encode())%N==K
for w,fo in JB['folders'].items():
    L={};t=None
    while 1:
        x=d().files().list(q=f"'{fo}' in parents and trashed=false",fields='nextPageToken,files(id,name)',pageSize=1000,pageToken=t).execute(num_retries=8)
        for f in x['files']:
            if f['name'].startswith(w+'_') and f['name'].endswith('.json'):L[f['name']]=f['id']
        t=x.get('nextPageToken')
        if not t:break
    W=[x for x in sorted(L) if OK(x)];bad=[];b=io.BytesIO();z=zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED);lk=threading.Lock();n=[0]
    def g(k):
        try:
            x=d().files().get_media(fileId=L[k]).execute(num_retries=8)
            with lk:
                z.writestr(k,x);n[0]+=1
                if n[0]%1000==0:print(w,n[0],'of',len(W),round(time.time()-t0),flush=True)
        except Exception as e:bad.append(k)
    for r in range(4):
        Q=W if r==0 else bad[:];bad.clear()
        if r and Q:time.sleep(60)
        with TP(6) as e:list(e.map(g,Q))
        if not bad:break
    assert not bad,f'{len(bad)} files could not be read'
    z.close();d().files().create(body={'name':f'zipt6_{w}_n{K}.zip','parents':[JB['out']]},media_body=U(io.BytesIO(b.getvalue()),'application/octet-stream')).execute(num_retries=5);print('END',w,n[0],'bad',len(bad),round(time.time()-t0),flush=True)
