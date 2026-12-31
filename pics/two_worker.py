# one chat per item: message 1 makes a picture, message 2 asks for code around it, message 3 (some) asks to put the picture into the code. Public log: counts only.
import json,sys,time
sys.excepthook=lambda t,v,b:print('worker error',t.__name__,flush=True)
exec(open('drive_only.py',encoding='utf-8').read())
CFG=json.loads(boot_get(sys.argv[1]));S3=LaneS3(None,CFG['folder']);ST='/tmp/s.json';open(ST,'wb').write(S3.get_object(Bucket='drive',Key=CFG['session'])['Body'].read())
from playwright.sync_api import sync_playwright
put=lambda k,b:S3.put_object(Bucket='drive',Key=CFG['out']+k,Body=b)
JS="()=>[...document.querySelectorAll('main img')].filter(e=>e.complete&&e.naturalWidth>=300&&!/^(data|blob):/.test(e.src)).map(e=>[e.currentSrc||e.src,e.naturalWidth,e.naturalHeight])"
TX="()=>(document.querySelector('main')||document.body).innerText";PR="()=>[...document.querySelectorAll('main pre')].map(e=>e.textContent)"
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--disable-blink-features=AutomationControlled']);c=b.new_context(storage_state=ST,user_agent=CFG.get('ua') or None,viewport={'width':1280,'height':900},locale='en-IN',timezone_id='Asia/Kolkata');P=[]
    def say(g,t):
        e=g.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first;e.wait_for(state='visible');e.click();g.keyboard.insert_text(t);time.sleep(1.2);g.keyboard.press('Enter');time.sleep(3)
    for it in CFG['items']:
        g=c.new_page();g.set_default_timeout(45000)
        try:g.goto('https://www.meta.ai/',wait_until='domcontentloaded');time.sleep(3);say(g,it['msg'][0]);P.append(dict(it=it,g=g,n=0,t=time.time(),old='',same=0,r=dict(id=it['id'],sec=[])))
        except Exception as z:put(it['id']+'.json',json.dumps(dict(err=str(z)[:200])).encode())
    print('asked',len(P),flush=True)
    while P:
        time.sleep(7)
        for x in P[:]:
            g=x['g'];it=x['it']
            try:t=g.evaluate(TX);I=g.evaluate(JS);C=g.evaluate(PR)
            except Exception:continue
            x['same']=x['same']+1 if t==x['old'] else 0;x['old']=t;dt=time.time()-x['t'];tail=t.split(it['msg'][x['n']][-60:])[-1]
            ok=(I and x['same']>=3) if x['n']==0 else ('DONE' in tail and x['same']>=2)
            if ok or dt>420:
                x['r']['sec'].append(round(dt));x['r'][f"text{x['n']}"]=tail[:60000]
                if x['n']==0:
                    x['r']['imgs']=[]
                    for j,(u,w,h) in enumerate(I[-2:]):
                        try:put(f"{it['id']}_{j}.img",c.request.get(u).body());x['r']['imgs'].append([w,h])
                        except Exception:pass
                else:x['r'][f"pre{x['n']}"]=C
                go=ok and x['n']+1<len(it['msg'])
                if go:
                    try:x['n']+=1;say(g,it['msg'][x['n']]);x['t']=time.time();x['same']=0
                    except Exception:go=False
                if not go:put(it['id']+'.json',json.dumps(x['r'],ensure_ascii=False).encode());g.screenshot(path='/tmp/a.png');put(it['id']+'.png',open('/tmp/a.png','rb').read());P.remove(x);g.close()
    print('END',flush=True);b.close()
