# asks many text questions, some tabs at a time; a tab is closed after sending and opened again later. Public log: counts only.
import json,sys,time
sys.excepthook=lambda t,v,b:print('worker error',t.__name__,flush=True)
exec(open('drive_only.py',encoding='utf-8').read())
CFG=json.loads(boot_get(sys.argv[1]));S3=LaneS3(None,CFG['folder']);ST='/tmp/s.json';open(ST,'wb').write(S3.get_object(Bucket='drive',Key=CFG['session'])['Body'].read())
from playwright.sync_api import sync_playwright
put=lambda k,b:S3.put_object(Bucket='drive',Key=CFG['out']+k,Body=b);Q=[dict(i,tr=0) for i in CFG['items']];W=[];n=0;T0=time.time()
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--disable-blink-features=AutomationControlled']);c=b.new_context(storage_state=ST,user_agent=CFG.get('ua') or None,viewport={'width':1280,'height':900},locale='en-IN',timezone_id='Asia/Kolkata')
    while (Q or W) and time.time()-T0<CFG['min']*60:
        while Q and len(W)<CFG['tabs']:
            it=Q.pop(0);it['tr']+=1;g=c.new_page();g.set_default_timeout(45000)
            try:
                g.goto('https://www.meta.ai/',wait_until='domcontentloaded');e=g.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first;e.wait_for(state='visible');time.sleep(2);e.click();g.keyboard.insert_text(it['prompt']);time.sleep(1);g.keyboard.press('Enter');u=''
                for _ in range(25):
                    time.sleep(1);u=g.url
                    if len(u)>40:break
                time.sleep(3);W.append([it,u,time.time()+70,time.time()])
            except Exception as z:
                if it['tr']<3:Q.append(it)
            g.close()
        for x in W[:]:
            it,u,nx,t=x
            if time.time()<nx:continue
            g=c.new_page();txt=''
            try:g.goto(u,wait_until='domcontentloaded');time.sleep(7);txt=g.evaluate("()=>(document.querySelector('main')||document.body).innerText").split(it['prompt'][-60:])[-1]
            except Exception:pass
            g.close()
            if 'FINISHED' in txt and len(txt)>60:put(it['id']+'.json',json.dumps({'id':it['id'],'text':txt,'sec':round(time.time()-t)},ensure_ascii=False).encode());n+=1;W.remove(x);print('done',n,'left',len(Q)+len(W),flush=True)
            elif time.time()-t>420:
                W.remove(x)
                if it['tr']<3:Q.append(it)
            else:x[2]=time.time()+30
        time.sleep(1)
    print('END',n,'not done',len(Q)+len(W),flush=True);b.close()
