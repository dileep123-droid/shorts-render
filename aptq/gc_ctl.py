# controller for text jobs: sends, collects, checks. Texts, state and results live on Google Drive. This log shows counts only.
import sys,json,time,re,os,collections,gzip,io,urllib.request
exec(open('drive_only.py',encoding='utf-8').read());from gc_lib import *
SH=os.environ['SHARD'];ACS=os.environ['ACCS'].split();MAXW=int(os.environ.get('MAXW','19'));PER=int(os.environ.get('PER','12'));BIG=set(ACS);PQ=lambda a:40;LIMIT=float(os.environ.get('HOURS','4.5'))*3600;ONLY=os.environ.get('ONLY','')
W_='s2work/ai_lane/workers/'
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def gh(p,d=None):
    for i in range(6):
        try:x=urllib.request.urlopen(urllib.request.Request('https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+p,data=json.dumps(d).encode() if d else None,headers={'Authorization':'Bearer '+os.environ['GITHUB_TOKEN'],'User-Agent':'x','Accept':'application/vnd.github+json'}),timeout=30).read();return json.loads(x or b'{}')
        except Exception:
            if i==5:raise
            time.sleep(5*(i+1))
S=LaneS3(None,os.environ['LANE']);OUTF=os.environ['OUTF'];S.tf=time.time()
def ff(n,fo=None):return S._ex(S.d.files().list(q=f"name='{n}' and trashed=false"+(f" and '{fo}' in parents" if fo else ''),orderBy='modifiedTime desc',pageSize=5,fields='files(id,name)'))['files']
rd=lambda i:S._ex(S.d.files().get_media(fileId=i));wr=lambda b:MediaIoBaseUpload(io.BytesIO(b),mimetype='application/octet-stream',resumable=False)
I=json.loads(gzip.decompress(rd(ff('gc_items.json.gz',S.folder)[0]['id'])));SN=f'gc_state_{SH}.json.gz';f=ff(SN,S.folder)
Z=json.loads(gzip.decompress(rd(f[0]['id']))) if f else {'jobs':{},'off':{}};SID=f[0]['id'] if f else S._ex(S.d.files().create(body={'name':SN,'parents':[S.folder]},media_body=wr(gzip.compress(json.dumps(Z).encode())),fields='id'))['id'];LS=[0]
def save(force=False):
    if force or time.time()-LS[0]>90:S._ex(S.d.files().update(fileId=SID,media_body=wr(gzip.compress(json.dumps(Z,ensure_ascii=False).encode()))));LS[0]=time.time()
J=Z['jobs'];ORDER=[]
for k in I['order']:
    if k['s']!=SH or ONLY and not k.get('test'):continue
    ORDER.append(k['id']);J.setdefault(k['id'],{'st':'new','n':0,'step':'make'})
HAVE=set();_t=None   # finished files of ALL lists: never make an answer twice
while 1:
    _r=S._ex(S.d.files().list(q=f"'{OUTF}' in parents and trashed=false",pageSize=1000,pageToken=_t,fields='nextPageToken,files(name)'));HAVE|={x['name'][3:-5] for x in _r['files']};_t=_r.get('nextPageToken')
    if not _t:break
_n=0
for k in ORDER:
    if k in HAVE and J[k]['st']!='ok':J[k]={'st':'ok','n':0,'step':'make','else':1};_n+=1
print('finished in another list',_n,'really open',sum(J[k]['st']!='ok' for k in ORDER),flush=True)
S.idx={};S.t=min([j['t'] for j in J.values() if j['st']=='wait']+[time.time()])-120
put=lambda k,b:S.put_object(Bucket='drive',Key=k,Body=b if isinstance(b,bytes) else b.encode());get=lambda k:S.get_object(Bucket='drive',Key=k)['Body'].read().decode('utf8','ignore')
from concurrent.futures import ThreadPoolExecutor
SEENR={};TP=ThreadPoolExecutor(10);PEND={}
def done(id_,o):PEND[id_]=json.loads(json.dumps(o))   # uploaded together by flush(); the state is saved only after that
def flush():
    def one(k):
        try:done_(k,PEND[k]);return k
        except Exception as e:log('retry save',type(e).__name__)
    for k in list(TP.map(one,list(PEND))):
        if k:PEND.pop(k)
    return not PEND
def done_(id_,o):
    n='gc_'+id_+'.json';b=json.dumps(o,ensure_ascii=False).encode();x=ff(n,OUTF)
    if x:S._ex(S.d.files().update(fileId=x[0]['id'],media_body=wr(b)))
    else:S._ex(S.d.files().create(body={'name':n,'parents':[OUTF]},media_body=wr(b),fields='id'))
def item(id_):return I['F'][id_]
def prompt(id_,j):
    it=item(id_)
    if j['step']=='check':return p_check(it,j['r'])
    return p_fix(it,j['code'],j['f']) if j.get('code') and j.get('f') else p_make(it)
def fail(id_,j,why):
    j['n']+=1;j.setdefault('why',[]).append(why[:80]);j['st']='new'
    if j['n']>=6:j['st']='aside'
def take(id_,j,R):
    it=item(id_);D=Z.setdefault('sum',{})
    def c(k,n=1):D[k]=D.get(k,0)+n
    if j['step']=='make':
        code=code_of(R);r=TST.pop(id_,None) or test(it,code);c('answers')
        if r['f']:
            c('faults in the code');k=re.sub(r'"[^"]*"|[0-9]+','',r['f'][0])[:44];D.setdefault('kinds',{});D['kinds'][k]=D['kinds'].get(k,0)+1
            old=j.get('nf',99)
            if len(code)>900 and (len(r['f'])<=old or not j.get('code')):j.update(code=code,f=r['f'],nf=len(r['f']))
            return fail(id_,j,'test '+r['f'][0])
        c('code good');j.update(code=code,r={k:r[k] for k in('steps','texts','pins')},f=[],nf=99,step='check',by=j['a'],st='new',n=0);return
    f=faults(R)
    if f is None:return fail(id_,j,'check has no result')
    c('checked')
    if f and j.get('rep',0)<2:
        c('fact faults');j.update(rep=j.get('rep',0)+1,step='make',f=f,nf=99,st='new',n=0,used=[]);return
    done(id_,dict(id=id_,q=it['q'],a=it['a'],w=it['w'],y=it['y'],steps=j['r']['steps'],pins=j['r']['pins'],code=j['code'],by=j['by'],chk=j['a'],doubt=f));c('finished');j.clear();j.update(st='ok',n=0,t=time.time())
IDX={};TST={};MAX0=MAXW;ROOM=int(os.environ.get('ROOM','20'));LI=time.time()
UA=I['ua'];T0=time.time();lastr=lastl=lasts=0;halt=0;cl=set();log('jobs',len(ORDER),'accounts',len(ACS))
RES=set();LC=0
RT=[q for q in ORDER if J[q].get('code') and J[q].get('f') and J[q]['step']=='make' and J[q]['st'] in('new','aside') and not J[q].get('rep')]   # answers that failed an older test
def rt(q):
    try:return q,test(item(q),J[q]['code'])
    except Exception:return q,None
n=0
for q,r in ThreadPoolExecutor(4).map(rt,RT):
    if r and not r['f']:J[q].update(st='new',step='check',r={k:r[k] for k in('steps','texts','pins')},f=[],nf=99,n=0,by=(J[q].get('used') or [J[q].get('a','')])[-1]);n+=1
for q in ORDER:
    if J[q]['st']=='aside':J[q].update(st='new',n=0)
log('older faults tested again',len(RT),'good now',n)
def codes():   # finished answers of the agents: only the fact check is left; their open questions (res) are left alone
    f=ff('gc_codes.json.gz',S.folder)
    if not f:return
    C=json.loads(gzip.decompress(rd(f[0]['id'])));RES.clear();RES.update(C['res']);n=0;O=set(ORDER)
    for i,v in C['code'].items():
        if i in O and J[i]['st']=='new' and not J[i].get('code'):J[i].update(step='check',code=v['code'],r=v['r'],f=[],nf=99,by='agent',n=0);n+=1
    log('agents answers taken',n,'kept free',len(RES))
while time.time()-T0<LIMIT:
  try:
    if time.time()-LC>600 and not ONLY:codes();LC=time.time()
    if time.time()-lasts>200:
        lasts=time.time()
        if ff('gc_STOP',S.folder):log('stop file seen');break
    if time.time()-LI>900 and not ONLY:
        LI=time.time();I=json.loads(gzip.decompress(rd(ff('gc_items.json.gz',S.folder)[0]['id'])))
        for k in I['order']:
            if k['s']==SH and k['id'] not in J:ORDER.append(k['id']);J[k['id']]={'st':'new','n':0,'step':'make'}
    S._refresh();tr=time.time();WQ=[q for q in ORDER if J[q]['st']=='wait']
    def rd1(q):   # result and answer of one job, ten jobs at the same time
        try:
            nm=J[q]['nm'];f=S._find(f's2work/ai_lane/{nm}/result.json',False)
            if not f:return q,None,''
            c=SEENR.get(nm);mt=f.get('modifiedTime')
            if c and mt and c[0]==mt:return q,c[1],''   # unchanged since the last look: not asked again (saves most of the Drive calls)
            r=json.loads(rd(f['id']));R=''
            if str(r.get('state','')) in('started','sent') and mt:SEENR[nm]=(mt,r)
            if str(r.get('state','')).startswith('DONE'):
                f=S._find(f's2work/ai_lane/{nm}/answer.md',False);R=rd(f['id']).decode('utf8','ignore') if f else ''
                if not f and time.time()-J[q]['t']<60*60:return q,None,''   # the answer is not in the list yet
            return q,r,R
        except Exception as e:log('retry read',type(e).__name__);return q,None,''
    def ts(x):   # the code tests run at the same time
        q,r,R=x
        if R and J[q]['step']=='make':TST[q]=test(item(q),code_of(R))
        return x
    for q,r,R in TP.map(ts,list(TP.map(rd1,WQ))):
        j=J[q]
        if r:
            s=r.get('state','')
            if s in('started','sent'):
                if time.time()-j['t']<28*60:continue
                s='TIMEOUT'
            if s.startswith('DONE'):
                take(q,j,R);continue
            if re.search(r'LOGGED|CHECKPOINT|NO PROMPT BOX|account stop|limit/login',s):Z['off'][j['a']]=time.time()+9e8;j['st']='new';log('account',j['a'],s[:40],'- switched off');continue
            j.setdefault('used',[]).append(j['a']);fail(q,j,s)
        elif time.time()-j['t']>32*60:fail(q,j,'no answer from the worker')
    flush();tr=time.time()-tr
    if time.time()-lastr>90:
        lastr=time.time();RUNN=sum(x['status']=='in_progress' or time.time()-time.mktime(time.strptime(x['created_at'],'%Y-%m-%dT%H:%M:%SZ'))<7200 for st in('in_progress','queued') for x in gh(f'/actions/runs?status={st}&per_page=100')['workflow_runs']);cl={m[1] for st in('in_progress','queued') for x in gh(f'/actions/runs?status={st}&per_page=100')['workflow_runs'] if (m:=re.search(r'/w(\d+)_',x['display_title'])) and m[1] in ACS}
        MAXW=min(MAX0,len(cl)+max(0,ROOM-RUNN));log('places in use',RUNN,'may use',MAXW)
        for q in ORDER:   # work that waits at an account without a running worker goes to another account
            j=J[q]
            if j['st']=='wait' and j['a'] not in cl and time.time()-j['t']>300:j['st']='new'
    left=[q for q in ORDER if J[q]['st']=='new' and (q not in RES or J[q].get('code'))] if time.time()-T0<LIMIT-900 else []
    left.sort(key=lambda q:J[q]['step']!='check');wn=collections.Counter(j['a'] for j in J.values() if j['st']=='wait');free=[a for a in ACS if a not in Z['off']]
    SEND=[];CAP=max(4,-(-(len(left)+sum(wn.values()))//max(1,min(MAXW,len(free)))))   # equal shares
    for a in sorted(free,key=lambda a:(a not in cl,wn[a])):
        if not left:break
        if a not in cl:
            if len(cl)>=MAXW:continue
            n=f"w{a}_{time.strftime('%d%H%M%S')}";kk=W_+n+'.json'
            put(kk,json.dumps({'name':n,'session':f's2work/meta_tunnel/session_{a}.json','ua':UA.get(a),'tabs':PER,'dir':f'{W_}w{a}/','race':False,'lane':'drive','folder':S.folder,'idle_min':25,'max_min':270,'hard_min':290}));gh('/actions/workflows/meta_worker.yml/dispatches',{'ref':'main','inputs':{'job':kk}});cl.add(a);log('worker started');time.sleep(1)
        while wn[a]<min(PQ(a),CAP) and left:
            q=next((x for x in left[:300] if J[x].get('by')!=a and a not in J[x].get('used',[])),None)   # the checker is always another account
            if not q:break
            left.remove(q);j=J[q];nm=f"gc_{re.sub('[^A-Za-z0-9]','_',q)}_{int(time.time()*10)%10000000}"
            SEND.append((q,f'{W_}w{a}/inbox/{nm}.json',json.dumps({'name':nm,'prompt':prompt(q,j),'out':f's2work/ai_lane/{nm}/','max_min':50 if a in BIG else 25,'need':'DONE'},ensure_ascii=False)));j.update(st='wait',a=a,nm=nm,t=time.time());wn[a]+=1
    def sd(x):
        try:put(x[1],x[2]);return None
        except Exception as e:log('retry send',type(e).__name__);return x[0]
    for q in TP.map(sd,SEND):
        if q:J[q]['st']='new'
    if not PEND:save()
    c=collections.Counter(('set',J[q]['st'],J[q].get('step','')) for q in ORDER)
    if time.time()-lastl>120:lastl=time.time();log('progress',{' '.join(k):v for k,v in sorted(c.items())},'workers',len(cl),'read s',round(tr),'sent',len(SEND))
    if all(J[q]['st'] in('ok','aside') for q in ORDER):break
  except Exception as e:log('retry',type(e).__name__,str(e)[:60] if isinstance(e,(KeyError,ValueError,TypeError)) else '')
  time.sleep(12)
for _ in range(6):
    if flush():break
    time.sleep(10)
save(True);log('END',dict(collections.Counter(J[q]['st'] for q in ORDER)))
