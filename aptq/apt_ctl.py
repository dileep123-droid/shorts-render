# controller for text jobs: sends, collects, checks. Texts, state and results live on Google Drive. This log shows counts only.
import sys,json,time,re,os,collections,gzip,io,urllib.request
exec(open('drive_only.py',encoding='utf-8').read());from apt_lib import *
SH=os.environ['SHARD'];ACS=os.environ['ACCS'].split();MAXW=int(os.environ.get('MAXW','19'));PER=int(os.environ.get('PER','12'));BIG=set(ACS);PQ=lambda a:60;LIMIT=float(os.environ.get('HOURS','4.5'))*3600;ONLY=os.environ.get('ONLY','')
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
I=json.loads(gzip.decompress(rd(ff('apt_items.json.gz',S.folder)[0]['id'])));SN=f'apt_state_{SH}.json.gz';f=ff(SN,S.folder)
Z=json.loads(gzip.decompress(rd(f[0]['id']))) if f else {'jobs':{},'off':{}};SID=f[0]['id'] if f else S._ex(S.d.files().create(body={'name':SN,'parents':[S.folder]},media_body=wr(gzip.compress(json.dumps(Z).encode())),fields='id'))['id'];LS=[0]
def save(force=False):
    if force or time.time()-LS[0]>90:S._ex(S.d.files().update(fileId=SID,media_body=wr(gzip.compress(json.dumps(Z,ensure_ascii=False).encode()))));LS[0]=time.time()
J=Z['jobs'];ORDER=[]
fq=ff('apt_items_q.json.gz',S.folder)   # finished questions to translate
if fq:
    q_=json.loads(gzip.decompress(rd(fq[0]['id'])));I['T'].update(q_['T']);I['order']=q_['order']+I['order'] if q_.get('first') else I['order']+q_['order']
LN=lambda it:[tuple(x) for x in it['L']] if it.get('qs') else lines(it['txt'])
for k in I['order']:
    if k['s']!=SH or ONLY and not k.get('test'):continue
    ORDER.append(k['id']);J.setdefault(k['id'],{'st':'new','n':0,'step':'make'})
S.idx={};S.t=min([j['t'] for j in J.values() if j['st']=='wait']+[time.time()])-120
put=lambda k,b:S.put_object(Bucket='drive',Key=k,Body=b if isinstance(b,bytes) else b.encode());get=lambda k:S.get_object(Bucket='drive',Key=k)['Body'].read().decode('utf8','ignore')
from concurrent.futures import ThreadPoolExecutor
TP=ThreadPoolExecutor(10);PEND={}
def done(id_,o):PEND[id_]=json.loads(json.dumps(o))   # uploaded together by flush(); the state is saved only after that
def flush():
    def one(k):
        try:done_(k,PEND[k]);return k
        except Exception as e:log('retry save',type(e).__name__)
    for k in list(TP.map(one,list(PEND))):
        if k:PEND.pop(k)
    return not PEND
def done_(id_,o):
    n=id_.replace('|','_')+'.json';b=json.dumps(o,ensure_ascii=False).encode();x=ff(n,OUTF)
    if x:S._ex(S.d.files().update(fileId=x[0]['id'],media_body=wr(b)))
    else:S._ex(S.d.files().create(body={'name':n,'parents':[OUTF]},media_body=wr(b),fields='id'))
def item(id_):
    a=id_.split('|');return (I['Q'][a[1]],None) if a[0]=='q' else (I['T'][a[1]],a[2])
def prompt(id_,j):
    it,lg=item(id_)
    if lg is None:
        G=j.get('good',[]);return p_make(it,[x['text'] for x in G],10-len(G) if not G else max(3,10-len(G))) if j['step']=='make' else p_solve(it,j['cand'])
    L=LN(it);
    if j['step']=='make':return p_tr(it,L,lg)
    if j['n']>=2:   # empty answers before: half of the lines, and a first line to begin with
        h=len(L)//2;L=L[h:] if j.get('h1') is not None else L[:h]
        return p_tc(it,L,j['d'],lg).replace('Find only REAL problems','Begin your answer at once with the line: I READ THE LINES\nThen find only REAL problems')
    return p_tc(it,L,j['d'],lg)
def fail(id_,j,why):
    j['n']+=1;j.setdefault('why',[]).append(why[:80]);j['st']='new'
    if j['n']>=6:
        j['st']='aside'
        if j.get('good'):done(id_,{'id':id_,'part':1,'q':j['good'],'why':j['why']})
def take(id_,j,R):
    it,lg=item(id_);D=Z.setdefault('sum',{})
    def c(k,n=1):D[k]=D.get(k,0)+n
    if lg is None:
        G=j.setdefault('good',[])
        if j['step']=='make':
            K=[];F=[]
            for q in parse_q(R):
                w=test_q(q,[x['text'] for x in G+K]);c('q made')
                if w:F.append(w);c('q bad: '+w)
                else:K.append(q)
            if not K:return fail(id_,j,'no usable question: '+'; '.join(F)[:60])
            j.update(cand=K,step='check',by=j['a'],st='new');return
        A=parse_s(R)
        if len(A)<len(j['cand']):return fail(id_,j,'check incomplete')
        for i,q in enumerate(j['cand']):
            a,n=A.get(i+1,('',''));ok=a==q['ans'] and n.upper().startswith('OK');c('q agreed' if ok else 'q not agreed'+(' (calculated)' if q.get('calc') else ' (thinking)'))
            if ok:q.update(by=j['by'],chk=j['a']);G.append(q)
            else:j.setdefault('drop',[]).append([q['text'][:300],q['ans'],a,n[:120]])
        j.pop('cand');j['step']='make';j['n']+=1
        if len(G)>=10:G=j['good']=G[:10];done(id_,{'id':id_,'sub':it['sub'],'topic':it['topic'],'name':it['name'],'q':G,'drop':j.get('drop',[])});j.clear();j.update(st='ok',n=0,t=time.time())
        elif j['n']>=6:j['st']='aside';done(id_,{'id':id_,'part':1,'q':G,'drop':j.get('drop',[])})
        else:j['st']='new'
        return
    L=LN(it);K=[k for k,_ in L]
    if j['step']=='make':
        d=parse_t(R,K);F=test_t(L,d,lg);c('t made')
        if any(w=='missing' for _,w in F) or len(F)>max(2,len(L)//8):c('t bad');return fail(id_,j,'translation: '+str(F[:3]))
        j.update(d=d,step='check',by=j['a'],st='new',F=F);return
    X=parse_f(R,K)
    if not X and not re.search(r'NO FIX',R):return fail(id_,j,'check has no result')
    if j['n']>=2 and j.get('h1') is None:j.update(h1=[[k,*v] for k,v in X.items()],st='new');return
    X.update({k:(w,t) for k,w,t in j.get('h1') or []})
    d=dict(j['d']);n=0;E=dict(L)
    for k,(w,t) in X.items():
        if not test_t([(k,E[k])],{k:t},lg):d[k]=t;n+=1
    F=test_t(L,d,lg);c('t lines',len(L));c('t lines repaired',n);c('t lines with number doubt',len(F))
    done(id_,{'id':id_,'topic':it['topic'],'lang':lg,'d':d,'by':j['by'],'chk':j['a'],'fix':{k:[w,j['d'][k]] for k,(w,_) in X.items()},'doubt':F});j.clear();j.update(st='ok',n=0,t=time.time())
IDX={}
UA=I['ua'];T0=time.time();lastr=lastl=lasts=0;halt=0;cl=set();log('jobs',len(ORDER),'accounts',len(ACS))
while time.time()-T0<LIMIT:
  try:
    if time.time()-lasts>200:
        lasts=time.time()
        if ff('apt_STOP',S.folder):log('stop file seen');break
    S._refresh();tr=time.time();WQ=[q for q in ORDER if J[q]['st']=='wait']
    def rd1(q):   # result and answer of one job, ten jobs at the same time
        try:
            nm=J[q]['nm'];f=S._find(f's2work/ai_lane/{nm}/result.json',False)
            if not f:return q,None,''
            r=json.loads(rd(f['id']));R=''
            if str(r.get('state','')).startswith('DONE'):
                f=S._find(f's2work/ai_lane/{nm}/answer.md',False);R=rd(f['id']).decode('utf8','ignore') if f else ''
                if not f and time.time()-J[q]['t']<60*60:return q,None,''   # the answer is not in the list yet
            return q,r,R
        except Exception as e:log('retry read',type(e).__name__);return q,None,''
    for q,r,R in TP.map(rd1,WQ):
        j=J[q]
        if r:
            s=r.get('state','')
            if s in('started','sent'):
                if time.time()-j['t']<(75 if j['a'] in BIG else 45)*60:continue
                s='TIMEOUT'
            if s.startswith('DONE'):
                take(q,j,R);continue
            if re.search(r'LOGGED|CHECKPOINT|NO PROMPT BOX|account stop|limit/login',s):Z['off'][j['a']]=time.time()+9e8;j['st']='new';log('account',j['a'],s[:40],'- switched off');continue
            j.setdefault('used',[]).append(j['a']);fail(q,j,s)
        elif time.time()-j['t']>70*60:fail(q,j,'no answer from the worker')
    flush();tr=time.time()-tr
    if time.time()-lastr>90:
        lastr=time.time();cl={m[1] for st in('in_progress','queued') for x in gh(f'/actions/runs?status={st}&per_page=100')['workflow_runs'] if (m:=re.search(r'/w(\d+)_',x['display_title'])) and m[1] in ACS}
        for q in ORDER:   # work that waits at an account without a running worker goes to another account
            j=J[q]
            if j['st']=='wait' and j['a'] not in cl and time.time()-j['t']>300:j['st']='new'
    left=[q for q in ORDER if J[q]['st']=='new'] if time.time()-T0<LIMIT-900 else []
    left.sort(key=lambda q:J[q]['step']!='check');wn=collections.Counter(j['a'] for j in J.values() if j['st']=='wait');free=[a for a in ACS if a not in Z['off']]
    SEND=[]
    for a in sorted(free,key=lambda a:wn[a]):
        if not left:break
        if a not in cl:
            if len(cl)>=MAXW:continue
            n=f"w{a}_{time.strftime('%d%H%M%S')}";kk=W_+n+'.json'
            put(kk,json.dumps({'name':n,'session':f's2work/meta_tunnel/session_{a}.json','ua':UA.get(a),'tabs':PER,'dir':f'{W_}w{a}/','race':False,'lane':'drive','folder':S.folder,'idle_min':25,'max_min':270,'hard_min':290}));gh('/actions/workflows/meta_worker.yml/dispatches',{'ref':'main','inputs':{'job':kk}});cl.add(a);log('worker started');time.sleep(1)
        while wn[a]<PQ(a) and left:
            q=next((x for x in left[:300] if J[x].get('by')!=a and a not in J[x].get('used',[])),None)   # the checker is always another account
            if not q:break
            left.remove(q);j=J[q];nm=f"apt_{re.sub('[^A-Za-z0-9]','_',q)}_{int(time.time()*10)%10000000}"
            SEND.append((q,f'{W_}w{a}/inbox/{nm}.json',json.dumps({'name':nm,'prompt':prompt(q,j),'out':f's2work/ai_lane/{nm}/','max_min':50 if a in BIG else 25,'need':'DONE'},ensure_ascii=False)));j.update(st='wait',a=a,nm=nm,t=time.time());wn[a]+=1
    def sd(x):
        try:put(x[1],x[2]);return None
        except Exception as e:log('retry send',type(e).__name__);return x[0]
    for q in TP.map(sd,SEND):
        if q:J[q]['st']='new'
    if not PEND:save()
    c=collections.Counter((q.split('|')[0],J[q]['st'],J[q].get('step','')) for q in ORDER)
    if time.time()-lastl>120:lastl=time.time();log('progress',{' '.join(k):v for k,v in sorted(c.items())},'workers',len(cl),'read s',round(tr),'sent',len(SEND))
    if all(J[q]['st'] in('ok','aside') for q in ORDER):break
  except Exception as e:log('retry',type(e).__name__,str(e)[:60] if isinstance(e,(KeyError,ValueError,TypeError)) else '')
  time.sleep(12)
for _ in range(6):
    if flush():break
    time.sleep(10)
save(True);log('END',dict(collections.Counter(J[q]['st'] for q in ORDER)))
