# gives a finished picture to Meta with a question. Saves the answer text and any new picture. Public log: counts only.
import json,os,sys,time,re
sys.excepthook=lambda t,v,b:print('worker error',t.__name__,flush=True)
exec(open('drive_only.py',encoding='utf-8').read())
CFG=json.loads(boot_get(sys.argv[1]));S3=LaneS3(None,CFG['folder']);ST='/tmp/s.json';open(ST,'wb').write(S3.get_object(Bucket='drive',Key=CFG['session'])['Body'].read())
def IMG(k):   # 2 Jan: the picture may be in an older text folder: looked up by its name in the whole Drive
    for n in range(5):
        try:
            f=S3._ex(S3.d.files().list(q=f"name='{k}' and trashed=false",orderBy='modifiedTime desc',pageSize=1,fields='files(id)'))['files'];return S3._ex(S3.d.files().get_media(fileId=f[0]['id']))
        except Exception:
            if n==4:raise
            time.sleep(15)
from playwright.sync_api import sync_playwright
JS="()=>[...document.querySelectorAll('main img')].filter(e=>e.complete&&e.naturalWidth>=300&&!/^(data|blob):/.test(e.src)).map(e=>[e.currentSrc||e.src,e.naturalWidth,e.naturalHeight])"
put=lambda k,b:S3.put_object(Bucket='drive',Key=CFG['out']+k,Body=b);n=0
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--disable-blink-features=AutomationControlled']);c=b.new_context(storage_state=ST,user_agent=CFG.get('ua') or None,viewport={'width':1280,'height':900},locale='en-IN',timezone_id='Asia/Kolkata');P=[]
    def sweep():   # 2 Jan: answers are read while the next pictures are asked
        global n
        for x in P[:]:
            it,g,t,r,old,same=x
            try:txt=g.evaluate("()=>(document.querySelector('main')||document.body).innerText")+'\n@@PRE@@\n'+'\n@@\n'.join(g.evaluate("()=>[...document.querySelectorAll('main pre')].map(e=>e.textContent)"));I=g.evaluate(JS)
            except Exception:continue
            x[5]=same+1 if txt==old else 0;x[4]=txt
            if (x[5]>=4 and time.time()-t>45 and ('DONE' in txt.split(it['prompt'][-60:])[-1] or it.get('pic') and I)) or time.time()-t>300:
                r['imgs']=[]
                if it.get('pic'):
                    for j,(u,w,h) in enumerate(I[-2:]):
                        try:q=c.request.get(u);put(f"{it['id']}_{j}.img",q.body());r['imgs'].append([w,h])
                        except Exception:pass
                r.update(text=txt,sec=round(time.time()-t));put(it['id']+'.json',json.dumps(r,ensure_ascii=False).encode());g.screenshot(path='/tmp/a.png');put(it['id']+'.png',open('/tmp/a.png','rb').read());n+=1;P.remove(x);g.close()
    for it in CFG['items']:
        d=IMG(it['img']);x='png' if d[:4]==b'\x89PNG' else 'webp' if d[8:12]==b'WEBP' else 'jpg';f=f"/tmp/{it['id']}.{x}";open(f,'wb').write(d)
        g=c.new_page();g.set_default_timeout(45000);r={'id':it['id']}
        try:
            g.goto('https://www.meta.ai/',wait_until='domcontentloaded');e=g.locator("[data-lexical-editor]:visible, [contenteditable='true']:visible, textarea:visible").first;e.wait_for(state='visible');time.sleep(3)
            i=g.locator('input[type=file]');r['inputs']=i.count();i.first.set_input_files(f);time.sleep(9);r['thumb']=g.evaluate("()=>[...document.querySelectorAll('img')].filter(e=>/^blob:|scontent|fbcdn/.test(e.src)).length")
            e.click();g.keyboard.insert_text(it['prompt']);time.sleep(1.5);g.keyboard.press('Enter');time.sleep(4);P.append([it,g,time.time(),r,'',0])
        except Exception as z:r['err']=type(z).__name__+str(z)[:200];put(it['id']+'.json',json.dumps(r).encode());g.screenshot(path='/tmp/a.png');put(it['id']+'.png',open('/tmp/a.png','rb').read())
        sweep()
    print('asked',len(CFG['items']),'read',n,flush=True)
    while P:
        time.sleep(8);sweep()
    print('END',n,flush=True);b.close()
