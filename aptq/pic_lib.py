import re
KIND='ORDER|PICK|MATCH|SORT|PIN'
SUB=['Ancient History','Medieval History','Modern History','World History','Art and Culture','Indian Geography','World Geography','Polity','Governance and Schemes','Economy','Agriculture','Environment','Physics','Chemistry','Biology and Health','Science and Technology','Space and Defence','Computers','International Relations','Society','Ethics','Disaster Management','Law','Sports, Awards and Days','State: '+'name of the state']
RULE='''RULES FOR THE PAGE
- The page is a line that goes down. Each STOP on it has a heading of 2 to 6 words, 2 to 4 facts and one horizontal picture. 4 to 7 stops (a sheet with fewer than 9 facts: 2 or 3 stops; more than 28 facts: 8 stops at most).
- Group the facts by idea, in the order that explains best (time order for history, cause before result, term before use). Give only the numbers of the facts, never rewrite a fact. Every fact number is used exactly once: as HOOK, as RECAP or in one stop.
- HOOK is the number of the fact that asks the question or opens the topic. RECAP is the number of the fact that sums everything up, or a dash.
- A "do not confuse" fact goes to the stop that it makes clear. A comparison and its setup stay together.
- A heading says the idea of the stop, with the year or name when that is the key: "1986: Whaling paused".
RULES FOR A PICTURE (20 to 50 words)
- It shows the MAIN fact of its stop as one real, clear scene: one subject doing one action in a named kind of place and period, in the middle of the picture, simple background, clear even when small. Say the place, period, materials, clothes, light and colours, so that it is right for history and science.
- An abstract idea (law, tax, right, index) is shown as a real situation in which it happens to ordinary people, not as a symbol.
- People: unnamed people of that place and time; Indians have medium-brown skin and decent everyday clothes. Real leaders, rulers, gods and holy persons are never shown by face: show them from behind and far away, or show their work or place.
- No writing, digits, letters, signs, charts, screens with text, flags, maps, national emblem, lion capital, party symbol, logo or brand. No blood, no cruelty.
- The pictures of one page look clearly different from each other. If a stop is only about a list, a number or a place name and no picture would help, write a dash.
RULES FOR THE 2 TASKS
- They test the two most important ideas, the ones an exam asks. Use only the facts of the sheet. Every answer follows from the facts, and only one answer is right. No task about a comparison story of the sheet (neighbours, houses, classmates).
- A learner who reads only the task must understand it, without the words "sheet", "fact" or "picture above".
- The last field of an item is the stop whose picture it uses: S1, S2 ... or a dash for a text card. Use the pictures of the stops wherever they fit, each picture once in a task. The short name must not give the answer away.
- ORDER: 3 or 4 items, target 1, 2, 3, 4 (time, steps, route). PICK: 4 items, one YES, three NO; the wrong ones are typical mistakes. MATCH: 3 or 4 items, each target is a different meaningful label of 1 to 5 words. SORT: 4 to 6 items into two boxes, target A or B. PIN: 3 to 5 real places in India, target is the state or union territory (the app has the map).
- The hint is one small clue, never the answer. The reason of an item is one sentence: why it is right or wrong there.
Simple, polite English everywhere.'''
FORM='''TITLE: the topic in 2 to 6 words
SUBJECT: one of: '''+', '.join(SUB)+'''
HOOK: fact number
STOP | heading | fact numbers | picture scene or -
STOP | heading | fact numbers | picture scene or -
... (all stops)
RECAP: fact number or -
TASK 1 | KIND
QUESTION: one short question or order
BOXES: name of box A / name of box B        (only for SORT)
ITEM | short name | target | reason | S number or -
... (all items)
HINT: one small clue
LEARNED: 2 or 3 sentences that explain the whole answer
FACTS: numbers of the used facts
TASK 2 | KIND
... the same form ...
DONE'''
facts=lambda it:f"Topic of the sheet: {it['q']}\nFacts:\n"+'\n'.join(f'{i}. {x}' for i,x in enumerate(it['L'],1))
def p_make(it):return 'You are the best teacher and the best picture editor for Indian competitive exams. From this checked fact sheet make one page for a phone that a learner explores by scrolling, and 2 small tasks.\n\n'+facts(it)+'\n\n'+RULE+'\n\nAnswer in exactly this form, plain text, nothing before or after:\n'+FORM
def show(c):
    P,T=c['page'],c['tasks'];o=['TITLE: '+P['title'],'SUBJECT: '+P['sub'],f"HOOK: {P['hook'] or '-'}"]+[f"STOP | {s['h']} | {', '.join(map(str,s['f']))} | {s['p'] or '-'}" for s in P['stops']]+[f"RECAP: {P['recap'] or '-'}"]
    for i,t in enumerate(T,1):o+=[f"TASK {i} | {t['kind']}",'QUESTION: '+t['q']]+(['BOXES: '+' / '.join(t['box'])] if t.get('box') else [])+[f"ITEM | {x['n']} | {x['t']} | {x['why']} | {x['s'] or '-'}" for x in t['items']]+['HINT: '+t['hint'],'LEARNED: '+t['learn'],'FACTS: '+', '.join(map(str,t['facts']))]
    return '\n'.join(o)
def p_check(it,c):return '''You are a strict exam teacher, historian, scientist and picture editor. Somebody else made the page and the tasks below from a checked fact sheet. Test everything yourself.
Page: does every heading fit its facts? Is the order good for learning? Does each picture scene show the main fact of its stop, and is it right for the period, place and science (dress, buildings, animals, machines)? Could it teach something wrong? Would the video or picture tool understand it?
Tasks: solve each one from the facts first, then compare. Is every target right? Is only one answer possible? Does the hint or a short name give the answer away?
Sheet: do the facts belong to the topic named at the top?

'''+facts(it)+'\n\n'+RULE+'\n\nThe page and tasks:\n'+show(c)+'''

Answer in this form, plain text:
SHEET | OK        or  SHEET | DOUBT | what does not fit, in a few words
PAGE | OK         or, when there is a real fault:  PAGE | FIX | the fault   and below it the whole corrected page from TITLE to RECAP in the same form
TASK 1 | OK       or, when there is a real fault:  TASK 1 | FIX | the fault   and below it the whole corrected task, beginning with TASK 1 | KIND
TASK 2 | the same way
Last line: DONE'''
N=lambda s:[int(y) for y in re.findall(r'\d+',s)]
def parse(R):
    R=re.sub(r'\*\*|`','',R).replace('\\|','|').replace('\u00a0',' ');P={'stops':[]};T={};K={};t=None;k=None
    for l in R.split('\n'):
        l=l.strip().lstrip('-•#').strip()
        if not l or l.startswith('DONE') or l=='---':continue
        m=re.match(r'(SHEET|PAGE|TASK\s*\d)\s*\|\s*(\w+)\s*(?:\|\s*(.*))?$',l)
        if m:
            n=m[1].replace(' ','');w=m[2].upper();k=None
            if w in('OK','FIX','DOUBT'):K[n]=(w,m[3] or '')
            elif n[:4]=='TASK' and w in KIND.split('|'):t={'kind':w,'items':[],'_':{}};T[int(n[4:])]=t
            continue
        m=re.match(r'(TITLE|SUBJECT|HOOK|RECAP|QUESTION|BOXES|HINT|LEARNED|FACTS)\s*:\s*(.*)',l)
        if m:
            k=m[1]
            if k in('TITLE','SUBJECT','HOOK','RECAP'):P[k]=m[2];k=None
            elif t is not None:t['_'][k]=m[2]
            continue
        p=[y.strip() for y in l.split('|')]
        if p[0]=='STOP' and len(p)>=4:P['stops'].append(dict(h=p[1],f=N(p[2]),p='' if p[3] in('-','–','') else ' '.join(p[3:])));k=None
        elif p[0]=='ITEM' and t is not None and len(p)>=4:
            s=re.search(r'S\s*(\d)',p[4]) if len(p)>4 else None;t['items'].append(dict(n=p[1],t=p[2],why=p[3],s='S'+s[1] if s else ''));k=None
        elif k and t is not None:t['_'][k]+=' '+l
    for x in T.values():
        d=x.pop('_');x.update(q=d.get('QUESTION',''),hint=d.get('HINT',''),learn=d.get('LEARNED',''),facts=N(d.get('FACTS','')))
        if x['kind']=='SORT':x['box']=[re.sub(r'^(Box )?[AB]\s*[:=.)-]\s*','',y.strip()) for y in d.get('BOXES','').split(' / ')]
    if P['stops']:P=dict(title=P.get('TITLE',''),sub=P.get('SUBJECT','').strip(' .'),hook=(N(P.get('HOOK','')) or [0])[0],recap=(N(P.get('RECAP','')) or [0])[0],stops=P['stops'])
    else:P=None
    return P,T,K
BAN=re.compile(r'\b(flags?|emblem|lion capital|logo|brand|portrait of|map of|lettering|labelled|labeled|captions?|signboard|watermark|Gandhi|Nehru|Ambedkar|Modi|Patel|Bose|Bhagat Singh|Indira|Shiva|Vishnu|Krishna|Ganesha?|Durga|Jesus|Muhammad)\b',re.I)
NEG=re.compile(r'\b(no|without( any)?|not|never)\b[^.;]*',re.I)
def test_page(P,it):
    n=len(it['L'])
    if not P or not P['title'] or not P['sub']:return 'page missing'
    if not any(P['sub'].lower().startswith(s.lower()[:9]) for s in SUB):return 'subject '+P['sub'][:20]
    if not 2<=len(P['stops'])<=8:return 'count of stops'
    U=[P['hook'],P['recap']]+[f for s in P['stops'] for f in s['f']];U=[u for u in U if u]
    if any(u>n for u in U) or any(not s['f'] for s in P['stops']):return 'fact numbers'
    if len(U)!=len(set(U)):return 'fact used twice'
    miss=[i for i in range(1,n+1) if i not in U]
    if len(miss)>max(2,n//8):return 'facts forgotten'
    P['rest']=miss
    for s in P['stops']:
        if not 1<=len(s['h'].split())<=9:return 'heading'
        if s['p']:
            if not 12<=len(s['p'].split())<=75:return 'picture length'
            m=BAN.search(NEG.sub('',s['p']))
            if m:return 'picture word '+m[0].lower()
    if sum(bool(s['p']) for s in P['stops'])<max(1,len(P['stops'])//2):return 'too few pictures'
    return ''
def test_task(t,it,P):
    k=t['kind'];I=t['items'];n=len(I);T=[x['t'].strip().upper() for x in I]
    if not all(t.get(x) for x in('q','hint','learn')):return 'task field missing'
    if not t['facts'] or max(t['facts'])>len(it['L']):return 'task facts'
    lo,hi={'ORDER':(3,4),'PICK':(3,4),'MATCH':(3,4),'SORT':(4,6),'PIN':(3,5)}[k]
    if not lo<=n<=hi:return 'count of items'
    if len({x['n'].lower() for x in I})<n:return 'same item twice'
    S=[x['s'] for x in I if x['s']]
    if len(S)!=len(set(S)):return 'same picture twice'
    for s in S:
        i=int(s[1:])
        if not 1<=i<=len(P['stops']) or not P['stops'][i-1]['p']:
            for x in I:
                if x['s']==s:x['s']=''
    if k=='SORT' and (sorted(set(T))!=['A','B'] or len(t['box'])!=2):return 'sort boxes'
    if k=='ORDER' and sorted(T)!=[str(i+1) for i in range(n)]:return 'order numbers'
    if k=='PICK' and sorted(T)!=['NO']*(n-1)+['YES']:return 'pick'
    if k=='MATCH' and len(set(T))<n:return 'match labels'
    return ''
