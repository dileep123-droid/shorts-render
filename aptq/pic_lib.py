import re
KIND='SORT|ORDER|PICK|MATCH|PIN'
RULE='''The five kinds of task:
- SORT: 4 pictures go into 2 boxes. Target is A or B. Both boxes are used.
- ORDER: 3 or 4 pictures are put in the right order (time, steps of a process, route, size). Target is 1, 2, 3, 4.
- PICK: 3 pictures, exactly one is right. Target is YES or NO.
- MATCH: 3 pictures, each belongs to a different short label of 1 to 4 words. Target is that label.
- PIN: 3 or 4 real places are put on a map of India (the app has the map). Target is the state or union territory. The picture field is only a dash.
Rules for the task:
- Use ONLY facts from the list. Never add a fact, date or name of your own. Every answer must follow clearly from the listed facts, and only one answer may be right.
- Choose the most important ideas of the sheet, the ones an exam really asks. The two tasks test different ideas.
- Choose the kind that fits: places on a map PIN, events or processes ORDER, two groups SORT, one right thing PICK, thing and role MATCH.
- The learner must be able to answer by thinking, not by guessing from the drawing style.
- Simple English, short sentences, polite. The hint gives one small clue and never the answer.
- The reason of each picture is one sentence: why it belongs there.
Rules for each picture prompt (15 to 45 words):
- One single real object or one small closed group that can be cut out: a tool, plant, animal, building, vehicle, food, stone, machine, dress, or a small scene model on a round base. Say material, colour, shape, period and region, so that it is historically and scientifically right.
- An abstract idea (law, tax, right, vote) becomes one clear real object or a small model scene that shows it.
- People only as unnamed typical people of that time in India, medium-brown skin, decent clothes. No famous person, ruler, god or holy person by face.
- No writing, digits, letters, labels, signs, flags, maps, national emblem, lion capital, party symbol, logo or brand.
- Pictures of one task look clearly different from each other.
Rule for the background prompt (15 to 40 words): one calm real place that fits the task, without people in front, without writing.'''
FORM='''TASK 1 | KIND
QUESTION: one short question or order to the learner
BOXES: name of box A / name of box B        (only for SORT)
ITEM | short name | target | reason | picture prompt
ITEM | short name | target | reason | picture prompt
ITEM | short name | target | reason | picture prompt
HINT: one small clue
LEARNED: 2 or 3 sentences that explain the whole answer
FACTS: numbers of the used facts
BACK: background prompt
TASK 2 | KIND
... the same form ...
DONE'''
facts=lambda it:f"Subject: {it.get('subject','')}\nQuestion of the sheet: {it['q']}\nFacts:\n"+'\n'.join(f'{i}. {x}' for i,x in enumerate(it['L'],1))
def p_make(it):return 'You are the best teacher and the best picture-game designer for Indian competitive exams. Make 2 picture tasks for a phone from this checked fact sheet. The learner drags or taps real pictures.\n\n'+facts(it)+'\n\n'+RULE+'\n\nAnswer in exactly this form, plain text, nothing before or after:\n'+FORM
def show(T):
    o=[]
    for i,t in enumerate(T,1):o+=[f"TASK {i} | {t['kind']}",'QUESTION: '+t['q']]+(['BOXES: '+' / '.join(t['box'])] if t.get('box') else [])+[f"ITEM | {x['n']} | {x['t']} | {x['why']} | {x['p'] or '-'}" for x in t['items']]+['HINT: '+t['hint'],'LEARNED: '+t['learn'],'FACTS: '+', '.join(map(str,t['facts'])),'BACK: '+t['back']]
    return '\n'.join(o)
def p_check(it,T):return 'You are a strict exam teacher and picture editor. Somebody else made the picture tasks below from a checked fact sheet. Test each task yourself: solve it from the facts first, then compare. Is every target right by the facts? Is only one answer possible? Is anything claimed that is not in the facts? Does the hint give the answer away? Is each picture right for its period, place and science, can a learner recognise it without any writing, and does it obey the rules?\n\n'+facts(it)+'\n\n'+RULE+'\n\nThe tasks:\n'+show(T)+'\n\nAnswer in this form. For a task without a real fault, one line:\nTASK 1 | OK\nFor a task with a real fault, first one line with the fault and then the whole corrected task in the same form as above:\nTASK 1 | FIX | the fault in a few words\nTASK 1 | KIND\nQUESTION: ...\n(and so on, all lines)\nLast line: DONE'
def parse(R):
    R=re.sub(r'\*\*|`','',R).replace('\\|','|').replace('\u00a0',' ');O={};K={}
    for b in re.split(r'^\W*(?=TASK\s*\d)',R,flags=re.M):
        m=re.match(r'TASK\s*(\d)\s*\|\s*(\w+)',b)
        if not m:continue
        n=int(m[1])
        if m[2].upper() in('OK','FIX'):K[n]=m[2].upper();continue
        if m[2].upper() not in KIND.split('|'):continue
        t={'kind':m[2].upper(),'items':[]};k=None
        for l in b.split('\n')[1:]:
            l=l.strip().lstrip('-•').strip();x=re.match(r'(QUESTION|BOXES|HINT|LEARNED|FACTS|BACK)\s*:\s*(.*)',l)
            if x:k=x[1];t[k]=x[2]
            elif l.startswith('ITEM'):
                k=None;p=[y.strip() for y in l.split('|')][1:]
                if len(p)>=4:t['items'].append(dict(n=p[0],t=p[1],why=p[2],p='' if p[3] in('-','–','') else ' '.join(p[3:])))
            elif k and l and not l.startswith('DONE') and l!='---':t[k]+=' '+l
        t.update(q=t.pop('QUESTION',''),hint=t.pop('HINT',''),learn=t.pop('LEARNED',''),back=t.pop('BACK',''),facts=[int(y) for y in re.findall(r'\d+',t.pop('FACTS',''))]);b_=t.pop('BOXES','')
        if t['kind']=='SORT':t['box']=[re.sub(r'^(Box )?[AB]\s*[:=.)-]\s*','',y.strip()) for y in b_.split(' / ')]
        O[n]=t
    return O,K
BAN=re.compile(r'\b(flag|emblem|lion capital|logo|brand|portrait of|map of|written|lettering|inscription reading|labelled|labeled|digits?|numbers?|text|captions?|signboard|watermark|Gandhi|Nehru|Ambedkar|Modi|Patel|Bose|Bhagat|Indira|Buddha|Shiva|Vishnu|Krishna|Rama|Ganesha?|Durga|Jesus|Muhammad)\b',re.I)
NEG=re.compile(r'\b(no|without( any)?|not|never)\b[^.;]*',re.I)
def test(t,it):
    k=t['kind'];I=t['items'];n=len(I);T=[x['t'].strip().upper() for x in I]
    if not all(t.get(x) for x in('q','hint','learn','back')):return 'field missing'
    if not t['facts'] or max(t['facts'])>len(it['L']):return 'facts'
    if n!={'SORT':4,'PICK':3,'MATCH':3}.get(k,n) or not 3<=n<=4:return 'count of items'
    if len({x['n'].lower() for x in I})<n:return 'same item twice'
    if k=='SORT' and (sorted(set(T))!=['A','B'] or len(t['box'])!=2):return 'sort boxes'
    if k=='ORDER' and sorted(T)!=[str(i+1) for i in range(n)]:return 'order numbers'
    if k=='PICK' and sorted(T)!=['NO','NO','YES']:return 'pick'
    if k=='MATCH' and len(set(T))<3:return 'match labels'
    for x in I:
        w=len(x['p'].split())
        if k!='PIN':
            if not 9<=w<=70:return 'picture length'
            m=BAN.search(NEG.sub('',x['p']))
            if m:return 'picture word '+m[0]
    return ''
