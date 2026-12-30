# voice work: private audio comes from and goes back to our private Drive; only counts and times are printed
import os,sys,json,io,time,zipfile,subprocess,collections,threading,numpy as np,parselmouth as pm
from concurrent.futures import ThreadPoolExecutor,ProcessPoolExecutor
from parselmouth.praat import call
from scipy.fft import rfft,irfft,rfftfreq,next_fast_len
from scipy.signal import butter,sosfiltfilt,fftconvolve
SR=44100;SM=os.environ.get('SM','48k');FF=os.environ.get('FF','ffmpeg')
#      pitch throat speed range | bass cut, low, high colour
V={'deep_man':(120,.87,.98,1,.3,0,0),'soft_woman':(180,.98,1,1,0,0,0),'man':(131,.88,1,1,.3,0,0),'older_woman':(164,.94,.97,1,.05,0,0),'young_man':(150,.92,1.05,1.1,.2,0,.15),'teacher_woman':(188,.94,1.04,1.1,0,-.15,.35),'old_man':(124,.90,.95,1,.25,.1,-.1),'calm_low_woman':(165,1.0,.95,.9,.1,.25,-.3)}
B=lambda y,a,b,o=1:sosfiltfilt(butter(o,[a/(SR/2),b/(SR/2)],'band',output='sos'),y)
def lev(y):
    e=np.sqrt((y[:len(y)//2205*2205].reshape(-1,2205)**2).mean(1));return 20*np.log10(np.sqrt((e[e>e.max()*.1]**2).mean()))
def rd(b):return np.frombuffer(subprocess.run([FF,'-v','error','-i','-','-ac','1','-ar',str(SR),'-f','f32le','-'],input=b,capture_output=True,check=True).stdout,np.float32).astype(np.float64)
def small(y):return subprocess.run([FF,'-v','error','-f','f32le','-ar',str(SR),'-ac','1','-i','-','-ar','24000','-b:a',SM,'-f','mp3','-'],input=y.astype(np.float32).tobytes(),capture_output=True,check=True).stdout
def wr(y):return subprocess.run([FF,'-v','error','-f','f32le','-ar',str(SR),'-ac','1','-i','-','-b:a','96k','-f','mp3','-'],input=y.astype(np.float32).tobytes(),capture_output=True,check=True).stdout
def f0(y):p=pm.Sound(y,SR).to_pitch(.01,90,480).selected_array['frequency'];p=p[p>0];return float(np.median(p)) if len(p) else 0.
def comb(y):
    # hiss cleaner: where the voice repeats, average each pitch pulse with its neighbours; s, sh, k, t stay untouched
    q=pm.Sound(y,SR).to_pitch_ac(.005,75,voicing_threshold=.5,pitch_ceiling=480);p=q.selected_array['frequency'];ts=q.xs();n=np.arange(len(y));v=(p>0).astype(float)
    if v.sum()<4:return y
    f=np.interp(n/SR,ts[p>0],p[p>0]);j=np.r_[0,abs(np.diff(np.log(np.where(p>0,p,1))))];v[(j>.12)]=0;w=np.interp(n/SR,ts,np.convolve(np.minimum(v,np.minimum(np.r_[v[1:],0],np.r_[0,v[:-1]])),np.ones(3)/3,'same'))
    h=sosfiltfilt(butter(2,900/(SR/2),'high',output='sos'),y);T=SR/f;g=lambda s:np.interp(n+s*np.interp(n+s*T/2,n,T),n,h)
    m=int(.012*SR);k=np.ones(m)/m
    def c(u,q):z=np.cumsum(np.r_[np.zeros(m//2+1),u*q,np.zeros(m)]);return (z[m:]-z[:-m])[:len(u)]/m
    a,b=g(1),g(-1);E=c(h,h)+1e-10;ra=np.clip(c(h,a)/np.sqrt(E*(c(a,a)+1e-10)),0,1);rb=np.clip(c(h,b)/np.sqrt(E*(c(b,b)+1e-10)),0,1)
    wa=w*np.clip((ra-.35)/.4,0,1);wb=w*np.clip((rb-.35)/.4,0,1);return y-h+(h+wa*a+wb*b)/(1+wa+wb)
def low(x,bs):
    if not bs:return x
    n=len(x);m=next_fast_len(n+SR//4,True);S=rfft(x,m);f=rfftfreq(m,1/SR);return irfft(S*(1-bs/(1+(f/175)**6)),m)[:n]
def warm(y,bs):return low(y+.12*B(y,150,380)+.10*B(y,2200,4800),bs)
def body(y,bs,lo,hi,g,k,t):
    y=warm(y,bs);z=(y+g*B(y,1500,5000))*k;z=np.where(abs(z)>.7,np.sign(z)*(.7+.27*np.tanh((abs(z)-.7)/.27)),z)
    if t is None:return z
    h=sosfiltfilt(butter(2,4500/(SR/2),'high',output='sos'),z);w=np.hanning(int(SR*.012));e=np.sqrt(fftconvolve(h**2,w/w.sum(),'same').clip(1e-10));z=z-h*(1-np.minimum(1,(t/e)**.6))
    return z+lo*B(z,200,600)+hi*B(z,2500,6000)
def settings(m,bs,lo,hi):
    # measured once on up to 3 minutes of the script, then used for every sentence (little memory needed)
    m=m[:SR*180];w=warm(m,bs)
    for g in np.arange(0,.85,.05):
        z=w+g*B(w,1500,5000)
        if lev(B(z,1500,5000,2))-lev(z)>=-18.5:break
    k=10**((-29-lev(B(z,450,7000,2)))/20);k=min(k,10**((-17.5-lev(z))/20));t=10**((lev(body(m,bs,lo,hi,g,k,None))-9)/20)
    z=body(m,bs,lo,hi,g,k,t);return g,k,t,.085/np.sqrt((z[abs(z)>.01]**2).mean())
def script(a):
    # one script in one language: every sentence stays its own file
    name,voice,X=a;hz,fr,rate,rng,bs,lo,hi=V[voice];t0=time.time();R=[];Y=[];F=[]
    for k,b in X:
        y=rd(b);v=np.flatnonzero(abs(y)>.01)
        if len(v)<SR*.05:R.append((k,'no sound'));continue
        y=y[max(0,v[0]-2000):v[-1]+3000];Y.append((k,y));F.append(f0(y))
    med=np.median([f for f in F if f] or [200.]);P=[];C=[];gap=np.zeros(int(.12*SR))
    for (k,y),f in zip(Y,F):
        try:
            y0=len(y);y=comb(y);z=call(pm.Sound(y,SR),'Change gender',90,480,fr,hz*((f or med)/med)**.5,rng,1/rate).values[0].copy();z=comb(z);z*=.085/np.sqrt((z[abs(z)>.01]**2).mean())
            if abs(len(z)/len(y)*rate-1)>.03 or not np.isfinite(z).all():raise ValueError('length')
            n=int(.01*SR);z[:n]*=np.linspace(0,1,n);z[-n:]*=np.linspace(1,0,n);C.append((k,sum(map(len,P)) if 0 else None,len(z)));P+=[z,gap]
        except Exception as e:R.append((k,repr(e)[:60]))
    Q=[];n=0
    for p in P:
        Q.append(p);n+=len(p)
        if n>SR*180:break
    q=np.concatenate(Q)[:SR*180];g,k0,t,v=settings(q,bs,lo,hi);g*=.5;hi*=.5;z=body(q,bs,lo,hi,g,k0,t);v=.085/np.sqrt((z[abs(z)>.01]**2).mean());O=[];cl=0;tot=0;pad=np.zeros(SR//4)
    for i,(k,_,n) in enumerate(C):
        z=np.clip(body(np.concatenate([pad,P[2*i],pad]),bs,lo,hi,g,k0,t)[len(pad):len(pad)+n]*v,-.98,.98);P[2*i]=None;cl+=int((abs(z)>=.979).sum());tot+=n
        if float(np.sqrt((z**2).mean()))<.01:R.append((k,'too quiet'))
        O.append((k,wr(z),round(n/SR,2),small(z)))
    clip=100*cl/max(1,tot)
    ST=dict(voice=voice,med=float(med),g=float(g),k=float(k0),t=float(t),v=float(v))
    return name,ST,O,R,round(clip,4),round(sum(map(len,(y for _,y in Y)))/SR),round(time.time()-t0,1)
def pack(a):
    # one script in one language: fetch, change, save two zips (full quality and small), check
    n,j=a;t0=time.time()
    from googleapiclient.http import MediaIoBaseUpload
    try:
        need=collections.defaultdict(list)
        for k,i in j['k'].items():need[i].append(k)
        X={}
        for i in need:
            for tr in range(5):
                try:
                    z=zipfile.ZipFile(io.BytesIO(D().files().get_media(fileId=i).execute(num_retries=6)));break
                except Exception:
                    if tr==4:raise
                    time.sleep(3*2**tr)
            for k in need[i]:
                try:X[k]=z.read(k+'.mp3')
                except KeyError:pass
        lost=[k for k in j['k'] if k not in X];t1=time.time();_,ST,O,R,clip,sec,_=script((n,j['v'],[(k,X[k]) for k in j['k'] if k in X]));R=[list(r) for r in R]+[[k,'not in zip'] for k in lost];t2=time.time()
        info=json.dumps(dict(settings=ST,sec={o[0]:o[2] for o in O},bad=R,clip=clip,takes=j['k']));sz=[]
        for w,F in((1,OUT['full']),(3,OUT['small'])):
            b=io.BytesIO()
            with zipfile.ZipFile(b,'w') as z:
                for o in O:z.writestr(o[0]+'.mp3',o[w])
                z.writestr('info.json',info)
            m=len(b.getvalue());r=D().files().create(body={'name':n+'.zip','parents':[F]},media_body=MediaIoBaseUpload(b,'application/zip',resumable=m>5e6,chunksize=2**25),fields='size').execute(num_retries=6);assert int(r['size'])==m;sz.append(m)
        return n,len(O),R,sec,sz,[round(t1-t0),round(t2-t1),round(time.time()-t2)],None
    except Exception as e:return n,0,[],0,[0,0],[],repr(e)[:200]
_d={}
def D():
    if os.getpid() not in _d:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        X=json.loads(os.environ['DRIVE_LANE']);_d[os.getpid()]=build('drive','v3',credentials=Credentials(None,refresh_token=X['refresh_token'],token_uri='https://oauth2.googleapis.com/token',client_id=X['client_id'],client_secret=X['client_secret']),cache_discovery=False)
    return _d[os.getpid()]
def ls(F):
    o=[];t=None
    while 1:
        r=D().files().list(q=f"'{F}' in parents and trashed=false",fields='nextPageToken,files(id,name)',pageSize=1000,pageToken=t).execute(num_retries=6);o+=r['files'];t=r.get('nextPageToken')
        if not t:return o
if __name__=='__main__':
    R0=D().files().list(q="name='EDUORBEX_BOSS_WORK' and mimeType='application/vnd.google-apps.folder' and trashed=false",fields='files(id)').execute(num_retries=6)['files'][0]['id']
    W=json.loads(D().files().get_media(fileId=D().files().list(q=f"name='fj_work.json' and '{R0}' in parents and trashed=false",fields='files(id)').execute(num_retries=6)['files'][0]['id']).execute(num_retries=6))
    OUT=W['out'];me=int(sys.argv[1]);mine=W['parts'][me];have={x['name'][:-4] for x in ls(OUT['full'])}&{x['name'][:-4] for x in ls(OUT['small'])};todo=[(n,W['jobs'][n]) for n in mine if n not in have];T0=time.time();print('part',me,'all',len(mine),'todo',len(todo),flush=True);tot=0;err=[];bad=0
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        for c,r in enumerate(ex.map(pack,todo),1):
            tot+=r[3];bad+=len(r[2])
            if r[6]:err.append(r[0]);print('ERR',c,r[6],flush=True)
            if c%8==0 or c==len(todo):print('done',c,'of',len(todo),'hours',round(tot/3600,2),'speed',round(tot/(time.time()-T0),1),'x problems',bad,flush=True)
    print('END part',me,'errors',len(err),'time',round(time.time()-T0));sys.exit(1 if err else 0)
