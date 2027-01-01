# picture maker: one account, several tabs, saves each finished picture to Drive. Public log: counts only.
import json,os,sys,time,re
sys.excepthook=lambda t,v,b:print('worker error',t.__name__,flush=True)
exec(open('drive_only.py',encoding='utf-8').read())
CFG=json.loads(boot_get(sys.argv[1]));S3=LaneS3(None,CFG['folder']);ST='/tmp/s.json';open(ST,'wb').write(S3.get_object(Bucket='drive',Key=CFG['session'])['Body'].read())
from playwright.sync_api import sync_playwright
JS="()=>[...document.querySelectorAll('main img')].filter(e=>e.complete&&e.naturalWidth>=300&&!/^data:/.test(e.src)).map(e=>[e.currentSrc||e.src,e.naturalWidth,e.naturalHeight])"
LIM=re.compile(r"you(.?ve)? (have )?reached (your|the) [\w ]{0,20}limit|wait until tomorrow|come back tomorrow|try again tomorrow|temporarily (blocked|restricted)",re.I);BUSY=re.compile(r"(couldn.t|could not|can.t|unable to) (be )?(made|create|make|generate)[^.]{0,60}(right now|at the moment)|try again later",re.I);LOG=re.compile(r'log in to continue|continue with facebook|confirm (it.s )?you',re.I)
SEEN=[]
def seen(g,t):   # 1 Jan: keep the real limit message (text + screenshot), once per run
    if SEEN:return
    SEEN.append(1)
    try:
        m=LIM.search(t);put(f"_limit_{CFG['name']}.txt",t[max(0,m.start()-500):m.end()+300].encode());put(f"_limit_{CFG['name']}.png",g.screenshot())
    except Exception as e:print('seen',type(e).__name__,flush=True)
put=lambda k,b:S3.put_object(Bucket='drive',Key=CFG['out']+k,Body=b);T0=time.time();Q=list(CFG['items']);W=[];n=bad=busy=row=nobox=0;pause=0;stop='';TABS=CFG.get('tabs',20)
# tab closing: SEND up to TABS prompts at once, keep the chat links, CLOSE the tabs; COLLECT: open the chats again in groups, take the finished pictures, close
body="()=>(document.querySelector('main')||document.body).innerText"
def shut(g):
    try:g.close()
    except Exception:pass
def text(g,it):
    try:return g.evaluate(body)[-1500:].replace(it['prompt'],'')
    except Exception:return ''
def end(it,S,txt=''):
    global n,bad,row
    if S:n+=1;row=0
    else:bad+=1
    put(it['pid']+'.json',json.dumps({'s':S,'a':CFG['a'],'sec':round(time.time()-it['at']),'text':'' if S else txt[-500:]}).encode())
def isbusy(it,age):   # Meta is busy: later again, stop after 6 in a row
    global busy,row,pause,stop
    busy+=1;row+=1;it['b']=it.get('b',0)+1;pause=time.time()+min(60*row,240)
    if it['b']<3:Q.append(it)
    else:it.setdefault('at',time.time());end(it,[],'BUSY')
    if row>=6:stop='BUSY'
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--disable-blink-features=AutomationControlled']);c=b.new_context(storage_state=ST,user_agent=CFG.get('ua') or None,viewport={'width':1280,'height':900},locale='en-IN',timezone_id='Asia/Kolkata');lastlog=0
    while (Q or W) and time.time()-T0<CFG.get('min',240)*60:
        if Q and not stop and time.time()>pause and len(W)<=TABS:
            G=[]
            for it in Q[:TABS]:
                Q.remove(it);g=c.new_page();g.set_default_timeout(45000)
                try:g.goto('https://www.meta.ai/',wait_until='commit')
                except Exception:pass
                G.append((it,g))
            SN=[]
            for it,g in G:
                if stop:Q.append(it);shut(g);continue
                try:
                    e=g.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first;e.wait_for(state='visible');time.sleep(1);e.click();g.keyboard.insert_text(it['prompt']);time.sleep(.8);g.keyboard.press('Enter');it['at']=time.time();SN.append((it,g));nobox=0;time.sleep(1.5)
                except Exception:
                    shut(g);it['t']=it.get('t',0)+1;nobox+=1
                    if it['t']<2:Q.append(it)
                    if nobox>=3:stop='NO PROMPT BOX'
            for it,g in SN:
                d=max(0,9-(time.time()-it['at']));time.sleep(d)   # a chat closed too fast is lost
                for _ in range(10):
                    if '/prompt/' in g.url:break
                    time.sleep(1)
                t=text(g,it)
                if LIM.search(t):seen(g,t);stop='LIMIT'
                elif LOG.search(t):stop='LOGGED OUT'
                if '/prompt/' in g.url:it['chat']=g.url.split('?')[0];it['v']=0;it['next']=it['at']+70;W.append(it)
                elif not stop:
                    it['t']=it.get('t',0)+1
                    if it['t']<2:Q.append(it)
                    else:end(it,[],'no chat link')
                shut(g)
        if stop and not W:break
        due=[it for it in W if it['next']<=time.time()][:TABS]
        if not due:time.sleep(4);continue
        G=[]
        for it in due:
            g=c.new_page();g.set_default_timeout(45000)
            try:g.goto(it['chat'],wait_until='commit')
            except Exception:pass
            G.append([it,g])
        t1=time.time()
        while G and time.time()-t1<40:
            time.sleep(2)
            for x in G[:]:
                it,g=x
                try:I=g.evaluate(JS)
                except Exception:I=[]
                if not I:continue
                u,w,h=I[-1]
                try:
                    r=c.request.get(u)
                    if r.status!=200 or len(r.body())<20000:continue
                    put(it['pid']+'.img',r.body())
                except Exception:continue
                end(it,[w,h]);W.remove(it);G.remove(x);shut(g)
        for it,g in G:
            t=text(g,it);age=time.time()-it['at'];it['v']+=1
            if LIM.search(t):seen(g,t);stop='LIMIT';W.remove(it)
            elif LOG.search(t):stop='LOGGED OUT';W.remove(it)
            elif BUSY.search(t.split('subject.')[-1]):W.remove(it);isbusy(it,age)
            elif it['v']>=5 or age>480:W.remove(it);end(it,[],t)
            else:it['next']=time.time()+45
            shut(g)
        if time.time()-lastlog>45:lastlog=time.time();print('pictures',n,'without',bad,'busy',busy,'waiting chats',len(W),'left',len(Q),stop,flush=True)
    put(f"_run_{CFG['name']}.json",json.dumps({'a':CFG['a'],'n':n,'bad':bad,'busy':busy,'stop':stop,'min':round((time.time()-T0)/60)}).encode());print('END',n,bad,stop,flush=True);b.close()
