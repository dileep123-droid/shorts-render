# picture maker: one account, several tabs, saves each finished picture to Drive. Public log: counts only.
import json,os,sys,time,re
sys.excepthook=lambda t,v,b:print('worker error',t.__name__,flush=True)
exec(open('drive_only.py',encoding='utf-8').read())
CFG=json.loads(boot_get(sys.argv[1]));
if CFG.get('close'):exec(compile(open('pic_worker2.py',encoding='utf-8').read(),'w2','exec'));sys.exit()
S3=LaneS3(None,CFG['folder']);ST='/tmp/s.json';open(ST,'wb').write(S3.get_object(Bucket='drive',Key=CFG['session'])['Body'].read())
from playwright.sync_api import sync_playwright
JS="()=>[...document.querySelectorAll('main img')].filter(e=>e.complete&&e.naturalWidth>=300&&!/^data:/.test(e.src)).map(e=>[e.currentSrc||e.src,e.naturalWidth,e.naturalHeight])"
LIM=re.compile(r"you(.?ve)? (have )?reached (your|the) [\w ]{0,20}limit|wait until tomorrow|come back tomorrow|try again tomorrow|temporarily (blocked|restricted)",re.I);BUSY=re.compile(r"(couldn.t|could not|can.t|unable to) (be )?(made|create|make|generate)[^.]{0,60}(right now|at the moment)|try again later",re.I);LOG=re.compile(r'log in to continue|continue with facebook|confirm (it.s )?you',re.I)
put=lambda k,b:S3.put_object(Bucket='drive',Key=CFG['out']+k,Body=b);T0=time.time();Q=list(CFG['items']);P=[];n=bad=busy=row=0;pause=0;stop='';TABS=CFG.get('tabs',6)
body="()=>(document.querySelector('main')||document.body).innerText"
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--disable-blink-features=AutomationControlled']);c=b.new_context(storage_state=ST,user_agent=CFG.get('ua') or None,viewport={'width':1280,'height':900},locale='en-IN',timezone_id='Asia/Kolkata');lastlog=0;nobox=0
    while (Q or P) and time.time()-T0<CFG.get('min',240)*60:
        while Q and len(P)<TABS and not stop and time.time()>pause:
            it=Q.pop(0);g=c.new_page();g.set_default_timeout(45000)
            try:
                g.goto('https://www.meta.ai/',wait_until='domcontentloaded');e=g.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first;e.wait_for(state='visible');time.sleep(2);e.click();g.keyboard.insert_text(it['prompt']);time.sleep(1);g.keyboard.press('Enter');P.append([it,g,time.time(),0]);nobox=0;time.sleep(4)
            except Exception:
                g.close();it['t']=it.get('t',0)+1;nobox+=1
                if it['t']<2:Q.append(it)
                if nobox>=3:stop='NO PROMPT BOX'
        if stop and not P:break
        if not P and time.time()<pause:time.sleep(10);continue
        time.sleep(7)
        for x in P[:]:
            it,g,t,k=x;age=time.time()-t
            try:I=g.evaluate(JS);txt=g.evaluate(body)[-1500:]
            except Exception:I=[];txt=''
            if I and x[3]<2:x[3]+=1;continue       # wait until the picture is really finished
            S=[]
            if I:
                u,w,h=I[-1]
                try:
                    r=c.request.get(u)
                    if r.status==200 and len(r.body())>20000:put(it['pid']+'.img',r.body());S=[w,h]
                except Exception:pass
            elif LIM.search(txt.replace(it['prompt'],'')):stop='LIMIT'
            elif LOG.search(txt):stop='LOGGED OUT'
            elif age>25 and BUSY.search(txt.split('subject.')[-1]):      # Meta is busy: put the picture to the end of the line, wait a little, stop after 6 in a row
                busy+=1;row+=1;P.remove(x);g.close();it['b']=it.get('b',0)+1;pause=time.time()+min(60*row,240)
                if it['b']<3:Q.append(it)
                else:bad+=1;put(it['pid']+'.json',json.dumps({'s':[],'a':CFG['a'],'sec':round(age),'text':'BUSY'}).encode())
                if row>=6:stop='BUSY'
                continue
            elif age<330:
                if 90<age and it.get('r',0)<2 and time.time()-it.get('rt',0)>70:
                    it['r']=it.get('r',0)+1;it['rt']=time.time()
                    try:g.reload(wait_until='domcontentloaded')
                    except Exception:pass
                continue
            if stop and not S:P.remove(x);g.close();continue
            if S:n+=1;row=0
            else:bad+=1
            put(it['pid']+'.json',json.dumps({'s':S,'a':CFG['a'],'sec':round(age),'text':'' if S else txt[-500:]}).encode());P.remove(x);g.close()
        if time.time()-lastlog>60:lastlog=time.time();print('pictures',n,'without',bad,'busy',busy,'open',len(P),'left',len(Q),stop,flush=True)
    put(f"_run_{CFG['name']}.json",json.dumps({'a':CFG['a'],'n':n,'bad':bad,'busy':busy,'stop':stop,'min':round((time.time()-T0)/60)}).encode());print('END',n,bad,stop,flush=True);b.close()
