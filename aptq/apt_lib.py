import re,ast,math,json
from difflib import SequenceMatcher as SM
FN=dict(sum=sum,range=range,len=len,abs=abs,min=min,max=max,round=round,sqrt=math.sqrt,cbrt=lambda x:math.copysign(abs(x)**(1/3),x),log=lambda x,b=10:math.log(x)/math.log(b),pi=math.pi,sin=lambda d:math.sin(math.radians(d)),cos=lambda d:math.cos(math.radians(d)),tan=lambda d:math.tan(math.radians(d)),gcd=math.gcd,lcm=math.lcm,factorial=lambda n:math.factorial(n) if n<60 else 1/0,comb=math.comb,perm=math.perm)
def P_(a,b):
    if abs(b)>200 or abs(a)>1e6:raise ValueError('big')
    return a**b
BADN=(ast.Attribute,ast.Lambda,ast.Subscript,ast.Dict,ast.Await,ast.Yield,ast.NamedExpr,ast.JoinedStr)
class PW(ast.NodeTransformer):
    def visit_BinOp(s,n):
        s.generic_visit(n);return ast.copy_location(ast.Call(ast.Name('P_',ast.Load()),[n.left,n.right],[]),n) if isinstance(n.op,ast.Pow) else n
def val(c):
    t=ast.parse(c.strip().strip('`').replace('\u00d7','*').replace('\u00f7','/').replace('^','**').replace('\u2212','-'),mode='eval');lo={n.id for n in ast.walk(t) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}
    for n in ast.walk(t):
        if isinstance(n,BADN) or isinstance(n,ast.Name) and n.id not in FN and n.id not in lo:raise ValueError('not allowed')
        if isinstance(n,ast.Constant) and not(isinstance(n.value,(int,float)) and abs(n.value)<1e9):raise ValueError('constant')
        if isinstance(n,ast.Call) and getattr(n.func,'id','')=='range' and any(isinstance(a,ast.Constant) and abs(a.value)>200000 for a in n.args):raise ValueError('range')
    return eval(compile(ast.fix_missing_locations(PW().visit(t)),'c','eval'),{'__builtins__':{},'P_':P_,**FN})
def modval(c):   # (a^b×c)%m with very large powers
    t=ast.parse(c.strip().strip('`').replace('\u00d7','*').replace('^','**').replace('\u2212','-'),mode='eval').body
    if not(isinstance(t,ast.BinOp) and isinstance(t.op,ast.Mod)):return None
    num=lambda n:val(ast.unparse(n).replace('**','^').replace('*','\u00d7'));m=int(num(t.right))
    def f(n):
        if isinstance(n,ast.BinOp):
            if isinstance(n.op,ast.Pow):
                e=num(n.right)
                if e!=int(e) or e<0:raise ValueError('power')
                return pow(f(n.left),int(e),m)
            o={ast.Mult:lambda a,b:a*b,ast.Add:lambda a,b:a+b,ast.Sub:lambda a,b:a-b}.get(type(n.op))
            if o:return o(f(n.left),f(n.right))%m
        if isinstance(n,ast.Call) and getattr(n.func,'id','')=='factorial':
            k=int(num(n.args[0]));p=1
            for i in range(2,min(k,5000)+1):p=p*i%m
            return p
        x=num(n)
        if x!=int(x):raise ValueError('not whole')
        return int(x)%m
    return f(t.left)
def clean(R):
    for a,b in(('\u2212','-'),('\u00a0',' '),('\\=','='),('\\*','*'),('\\_','_'),('\\|','|')):R=R.replace(a,b)
    return re.sub(r'\*\*','',R)
def nums(s):
    s=s.replace(',','')
    X=[]
    for a,b,c in re.findall(r'(\d+)\.(\d*)\((\d+)\)',s)+[(a,b,re.sub('[\u0304\u0305]','',c)) for a,b,c in re.findall(r'(\d+)\.(\d*?)((?:\d[\u0304\u0305])+)',s)]:
        k=10**len(b);X.append((-1 if '-'+a in s else 1)*(int(a)+int(b or 0)/k+int(c)/(k*(10**len(c)-1))))   # recurring decimals 0.(6)
    X+=[float(a or 1)*math.pi/float(b) for a,b in re.findall(r'(\d*)\s*\u03c0\s*/\s*(\d+)',s)]
    F=X+[float(a)/float(b) for a,b in re.findall(r'(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)',s) if float(b)]
    M=[int(a)+int(b)/int(c) for a,b,c in re.findall(r'(\d+)\s+(\d+)\s*/\s*(\d+)',s) if int(c)]
    Q=[float(a or 1)*math.sqrt(float(b)) for a,b in re.findall(r'(\d+)?\s*\u221a\s*\(?(\d+)\)?',s)];W=[float(a)*math.pi for a in re.findall(r'(\d+(?:\.\d+)?)\s*\u03c0',s)]
    return F+M+Q+W+[float(x) for x in re.findall(r'-?\d+(?:\.\d+)?',s)]
KEY='QUESTION|A|B|C|D|ANSWER|HINT|SOLUTION|MISTAKES|CODE'
def parse_q(R):   # -> list of questions that keep the exact form
    O=[]
    for b in re.split(r'^\W*Q\s*\d+\s*(?=\||$)',clean(R),flags=re.M)[1:]:
        lv=re.match(r'\s*\|\s*(\w+)',b);d={};k=None
        for l in b.split('\n')[1:] if lv else b.split('\n'):
            m=re.match(rf'\s*({KEY})\s*[:)]\s*(.*)',l)
            if m and m[1] not in d:k=m[1];d[k]=m[2].strip()
            elif k and l.strip() and not re.match(r'\s*(DONE|===)',l):d[k]+='\n'+l.strip()
        if all(d.get(x) for x in KEY.split('|')) and re.match(r'[ABCD]\b',d['ANSWER'].strip()):
            O.append(dict(lv=(lv[1].lower() if lv else 'medium'),text=d['QUESTION'],o={x:d[x] for x in 'ABCD'},ans=d['ANSWER'].strip()[0],hint=d['HINT'],sol=d['SOLUTION'],mis=d['MISTAKES'],code=d['CODE'].split('\n')[0].strip()))
    return O
def sums(t):   # every plain calculation "a × b = c" of the explanation -> the wrong ones
    B=[]
    for l in t.split('\n'):
        l=re.sub(r'(?<=\d),(?=\d{2,3}\b)','',re.sub(r'^\s*Step \d+\s*:','',l)).replace('−','-').replace('÷','/').replace('*','×');P=re.split(r'=|≈',l)
        for a,b in zip(P,P[1:]):
            x=re.search(r'[\d.()\s+\-×/^]+$',a);y=re.match(r'[\d.()\s+\-×/^]+',b)
            if not x or not y:continue
            pre=a[:x.start()];post=b[y.end():];e=x[0].strip().lstrip('.').strip();c=y[0].strip().rstrip('.').strip()
            if not e or not c or re.match(r'[+×/^)]',e) or re.match(r'-\s',e) or re.search(r'[+\-×/^(]$',c+e) or re.search(r'\d\s+[\d(]|\)\s*[\d(]|\d\(',e+' | '+c):continue
            if pre and not x[0][0].isspace() and pre[-1] not in ',;"':continue
            if re.search(r'(sin|cos|tan|cot|sec|cosec|log|sqrt|root|of|mod|base|√|π|θ|%|°|[+\-×/^]|\d\s*:|\b[a-zA-Z])\s*$',pre) or re.match(r'\s*(remainder|[%°π√:!⁄]|with rem)',post) or re.match(r'[a-zA-Z]',post) and not y[0][-1].isspace():continue
            if not re.search(r'[+\-×/^]',e[1:]):continue
            if re.search(r'/\s*[\d.]+\s*/',e+' | '+c) or re.match(r'[²³⁰-₟]|\s*(percent|h\b|hours?|min|layers?|units?|parts?)',post) and '/' in e:continue
            try:v,w=val(e),val(c)
            except Exception:continue
            if not all(isinstance(z,(int,float)) for z in(v,w)):continue
            d=re.fullmatch(r'-?\d+(?:\.(\d+))?',c);tol=(.6*10**-len(d[1]) if d[1] else (.51 if re.search('about|nearly|almost|round|approx|≈',l) else 1e-6)) if d else 1e-6
            if abs(v-w)>tol+1e-9*abs(v):B.append(f'{e} = {c}')
    return B
def test_q(q,old):   # -> '' or the fault
    o=[re.sub(r'\s+',' ',x).strip() for x in q['o'].values()]
    if len(set(o))<4:return 'same options'
    if any(SM(None,q['text'].lower(),x.lower()).ratio()>.93 for x in old):return 'repeated question'
    if re.search(r'https?://|figure below|shown below|given figure|diagram below',q['text'],re.I):return 'needs a picture'
    if len(re.findall(r'^\s*Step \d',q['sol'],re.M))<3:return 'explanation too short'
    if sums(q['sol']):return 'a wrong calculation in the explanation'
    c=q['code']
    if re.match(r'none\b',c,re.I):q['calc']=0;return ''
    try:v=modval(c) if '%' in c and ('^' in c or 'factorial' in c) else None
    except Exception:v=None
    try:v=val(c) if v is None else v
    except Exception as e:return 'code cannot be read'
    if isinstance(v,bool):q['calc']=0;return '' if v else 'code false'
    v=list(v) if isinstance(v,(list,tuple,set)) else [v]
    if not all(isinstance(x,(int,float)) for x in v):return 'code no number'
    near=lambda n,x:abs(n-x)<=max(.0051 if n!=int(n) else 1e-6,1e-6*abs(x))
    rec=lambda t:re.search(r'\d\.\d*(\(\d|\d[\u0304\u0305])',t)
    hit=[k for k,t in q['o'].items() if all(any(abs(n-x)<1e-9 if rec(t) else near(n,x) for n in nums(t)) for x in v)]
    if q['ans'] not in hit and not re.search(r'\d',re.sub(r'\bI+\b','',q['o'][q['ans']])) and len(q['o'][q['ans']].split())>=3:q['calc']=0;return ''   # answer in words: the other account decides
    if q['ans'] not in hit:return 'answer is not the calculated value'
    q['calc']=1;q['val']=v;return ''
LANG={'te':('Telugu','\u0c00-\u0c7f','Everyday spoken Telugu as a friendly teacher in Andhra Pradesh or Telangana speaks. Not bookish (granthika) Telugu.'),'hi':('Hindi','\u0900-\u097f','Everyday spoken Hindi as a friendly teacher in Delhi or Patna speaks. Not Sanskrit-heavy Hindi. Always say "aap".'),'ta':('Tamil','\u0b80-\u0bff','Everyday spoken Tamil (pechu Tamil) as a good Tamil teacher on YouTube speaks, in every line. Never change to written Tamil.'),'kn':('Kannada','\u0c80-\u0cff','Everyday spoken Kannada as a friendly teacher in Bengaluru or Mysuru speaks. Not old literary Kannada.'),'ml':('Malayalam','\u0d00-\u0d7f','Everyday spoken Malayalam as a friendly teacher in Kerala speaks. Not stiff written Malayalam.')}
def qlines(Q):   # finished questions -> [(key, english)] ; q.0 question, q.1-4 options, q.5 hint, q.6.. steps, q.8x mistakes
    O=[]
    for n,q in enumerate(Q,1):
        W=lambda t:re.search(r'[A-Za-z]{3,}',t)
        for i,t in enumerate([x for x in q['text'].split('\n') if x.strip()]):
            if W(t):O.append((f'{n}.{10+i}B',t.strip()))
        for i,k in enumerate('ABCD'):
            if W(q['o'][k]):O.append((f'{n}.{30+i}B',q['o'][k]))
        O.append((f'{n}.40V',' '.join(q['hint'].split())))
        for i,t in enumerate(x for x in q['sol'].split('\n') if x.strip()):O.append((f'{n}.{50+i}B',re.sub(r'^\s*Step \d+\s*:\s*','',t).strip()))
        for i,(k,t) in enumerate(re.findall(r'\b([ABCD])\s*:\s*(.+?)(?=\s*;?\s*\b[ABCD]\s*:|$)',' '.join(q['mis'].split()))):O.append((f'{n}.{80+"ABCD".index(k)}B',t.strip(' ;')))
    return O
def lines(txt):   # lesson text -> [(key, english)] ; DRAW, CHECK stay English
    O=[];n=0
    for b in re.split(r'^(?==== )',txt,flags=re.M):
        m=re.match(r'=== (\w+) \| (.*?)(?: \| (.*))?$',b,re.M)
        if not m:continue
        n+=1;O.append((f'{n}.N',m[2].strip()));p=0
        for l in b.split('\n')[1:]:
            if l.startswith('PART:'):p+=1
            x=re.match(r'(VOICE|BOARD): (.+)',l)
            if x and x[2].strip()!='-' and (x[1]=='VOICE' or re.search(r'[A-Za-z]{3,}',x[2])):O.append((f'{n}.{p}{x[1][0]}',x[2].strip()))
    return O
def parse_t(R,keys):
    d={}
    for l in clean(R).split('\n'):
        m=re.match(r'\s*(\d+\.(?:N|\d+[VB]))\s*[:|]\s*(.+)',l)
        if m and m[1] in keys and m[1] not in d:d[m[1]]=m[2].strip()
    return d
NW={w:n for n,ws in enumerate('zero|one once single first|two twice both double second half pair|three thrice triple third|four fourth quarter|five fifth|six sixth|seven seventh|eight eighth|nine ninth nines|ten tenth|eleven eleventh|twelve twelfth dozen|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty'.split('|')) for w in ws.split()};NW.update(thirty=30,forty=40,fifty=50,sixty=60,seventy=70,eighty=80,ninety=90,hundred=100,thousand=1000,ones=1,twos=2,threes=3,fours=4,fives=5,hourly=1,daily=1)
def same_n(e,t):   # 31 Dec: "eight years" may become "8 years" in the translation. Every figure of the English line must be there; an extra figure must come from a number word of the English line
    import collections
    f=lambda s:collections.Counter(re.findall(r'\d+(?:\.\d+)?',s));E,T=f(e),f(t);w=collections.Counter(str(NW[x]) for x in re.findall('[a-z]+',e.lower()) if x in NW)
    return not E-T and not (T-E)-w
def test_t(L,d,lg):
    F=[];r=LANG[lg][1]
    qs=any(re.search(r'\.40V$',k) for k,_ in L)
    for k,e in L:
        t=d.get(k)
        if not t:F.append((k,'missing'));continue
        if qs and t.strip()==e.strip() and (w:=re.findall('[A-Za-z]+',e)) and set(w)<=set(re.findall('[A-Za-z]+',d.get(k.split('.')[0]+'.10B','')+' '+d.get(k.split('.')[0]+'.50B',''))):continue   # 31 Dec: word puzzles keep their English example words, also in the options
        if qs and len(re.findall(f'[{LANG[lg][1]}]',t))<3 and len(re.findall('[A-Za-z]{3,}',e))>5:F.append((k,'not translated'));continue
        n=len(re.findall(f'[{r}]',t));a=len(re.findall('[A-Za-z]',t))
        if k[-1] in 'VN' and n<max(2,.35*len(e)*.5) and len(e)>12:F.append((k,'not translated'))
        if k[-1]=='B' and not same_n(e,t):F.append((k,'numbers differ'))
        if k[-1]=='V' and not .3<len(t)/max(1,len(e))<2.4:F.append((k,'length'))
        o=''.join(x[1] for g,x in LANG.items() if g!=lg)
        if re.search(f'[{o}]',t):F.append((k,'other script'))
    return F
def p_make(it,have,n):
    lo='1 to 3 easy, 4 to 7 medium (normal exam level), 8 to 10 hard (exam level with one twist)' if n==10 else 'a mix of easy, medium and hard'
    av='' if not have else '\n\nThese questions exist already. Yours must be different:\n'+'\n'.join('- '+x[:160] for x in have)
    return f'''You write practice questions for Indian exam students (SSC, banking, railways, police and state exams, UPSC). Do not search the internet. Write {n} NEW questions of exactly ONE type.

SUBJECT: {it['sub']}
TOPIC: {it['topic']}
QUESTION TYPE: {it['name']}
METHOD: {it['method']}
MODEL QUESTION (do not repeat it): {it['q']}
ITS ANSWER: {it['a']}

Rules
- Levels: {lo}.
- All questions test exactly this type, but the situation, the given facts and the thing asked change. Do not only change the numbers.
- Everything needed stands in the words of the question. No pictures. If a table is needed, write it inside the question in words, row by row.
- Exactly one option is right. Four different options. The three wrong ones come from real mistakes. The right option is A, B, C and D about equally often.
- Real-life numbers and a clean answer. Simple exam English, Indian names, rupees. No brands, no real people.
- HINT: one or two short sentences. It shows the first small step of the way, so that the student can start alone. It never gives the answer. A student who has not seen the lesson must understand it: say what to find first in ordinary words. No private names from the METHOD (box, walk, chain, flip, tag), no bare formula.
- SOLUTION is read by a student who chose a wrong option and does not know this method yet. Explain everything from the beginning, very simply, like a kind teacher at the board, by the METHOD above. 4 to 8 lines, each on its own line, starting with "Step 1:", "Step 2:" and so on. Step 1 says what is given and what is asked. Then one small action in each step: first say in plain words what we do and why, then show the calculation with every number. Never jump over a calculation. Explain a rule or a special word when you use it. The last step says the answer and the letter of the option, and shows a quick check that it is right.
- Easy words, short sentences. No textbook language, no short forms that were not explained.
- MISTAKES: for each wrong option one full sentence to the student: what went wrong in the thinking and what to do instead.
- CODE: one line that calculates the right answer from the numbers of the question in the long, direct way. Python form, but write multiplication as \u00d7 and power as ^ , never a star. Allowed: numbers, brackets, + - \u00d7 / // % ^, sum, range, min, max, abs, round, sqrt, gcd, lcm, factorial, comb, pi, sin, cos, tan (degrees), log(x, base). If the answer is not a number, write CODE: NONE

Exact form, plain text, nothing in bold, no table:
Q1 | easy
QUESTION: ...
A: ...
B: ...
C: ...
D: ...
ANSWER: C
HINT: ...
SOLUTION: Step 1: ...
Step 2: ...
Step 3: ...
MISTAKES: A: ... ; B: ... ; D: ...
CODE: 5\u00d721-4\u00d720

Solve every question twice before you write its answer.{av}

After the last question write only the word DONE'''
def p_solve(it,Q):
    return f'''You are a strict examiner. Solve each question below yourself, from the beginning, without searching the internet. Subject: {it['sub']}, topic: {it['topic']}. Some questions may be faulty: no right option, two right options, a missing fact, or two possible meanings.

'''+'\n\n'.join(f"Q{i+1}: {q['text']}\n"+'\n'.join(f'{k}) {v}' for k,v in q['o'].items()) for i,q in enumerate(Q))+'''

First work out every question step by step. Then finish with one line for each question, exactly like this:
RESULT Q1 | B | OK
RESULT Q2 | NONE | FAULTY: two options are right
The very last line is only the word DONE'''
def parse_s(R):return {int(m[0]):(m[1].upper(),m[2].strip()) for m in re.findall(r'RESULT\s*Q\s*(\d+)\s*\|\s*([ABCD]|NONE)\b[^|\n]*\|\s*(.+)',clean(R),re.I)}
def p_qtr(it,L,lg):
    n,_,s=LANG[lg]
    return f'''Translate practice questions with their hints and explanations from English into {n} for exam students who read them on a phone. Topic: {it['topic']}. Marks: .10B and on = the question, .30B to .33B = the options A to D, .40V = the hint, .50B and on = the steps of the explanation, .80B to .83B = what went wrong in options A to D.

How it must read
- {s} But question lines and options: clear and exact like a good exam paper in {n}.
- The student chose a wrong answer and does not know the method. Hint and steps must be very easy: short sentences, everyday words, like a kind teacher at the board. If the English hint uses a strange word (box, walk, chain, flip), say plainly what to do.
- Say the MEANING, not the English sentence shape. Same respect form everywhere.
- Maths words that students hear in class (average, percent, speed, profit, ratio) are welcome in {n} letters. No rare bookish words.
- Every number, sign, unit and formula stays exactly as it is, in digits. Names of people in {n} letters. Letters and code words the question is about, and names A, B, x, P, stay English. In step lines an option is called by its English letter.
- Every fact and condition stays the same. Add nothing, leave nothing out.

Write one line for every line below, with the same mark, a colon, and the {n} text. Nothing else. After the last line write only the word DONE

'''+'\n'.join(f'{k}: {e}' for k,e in L)
def p_tr(it,L,lg):
    if it.get('qs'):return p_qtr(it,L,lg)
    n,_,s=LANG[lg]
    return f'''Translate a spoken maths and reasoning lesson from English into {n}. Students hear the lines marked V once, while the lines marked B stand on the board. Lines marked N are titles. Topic: {it['topic']}.

How it must sound
- {s}
- One warm teacher speaks to one student, in the same style and the same respect form from the first to the last line.
- Say the MEANING in the way people really speak. Never follow the shape of the English sentence. If it sounds translated, say it more simply.
- Use the maths words students really hear in class. Everyday English words that people use while speaking (number, average, percent, speed, option, formula, minus) are welcome, written in {n} letters. Do not use too many, and do not use rare bookish words.
- Every fact, step and condition stays exactly the same. Add nothing, leave nothing out.
- V lines: only the numbers of the problem and of the calculation are digits (24, 3/4, 2.5). Small counting words in ordinary speech are WORDS of {n}, as people say them: one name, one step, two people, the first time, only one (never "1 name" or "1 step"). Letters used as names or codes (A, B, x, PQR) stay English.
- B lines: keep every number, sign and formula exactly. Translate only the words.
- If the lesson is about English letters, codes or words (like coding, series or analogy), keep those letters and example words in English.

Write one line for every line below, with the same mark, a colon, and the {n} text. Nothing else. After the last line write only the word DONE

'''+'\n'.join(f'{k}: {e}' for k,e in L)
def p_tc(it,L,d,lg):
    n,_,s=LANG[lg]
    what='are practice questions with options, hint and explanation steps, read on a phone' if it.get('qs') else 'is a spoken lesson'
    return f'''You are a {n} teacher of maths and reasoning, and {n} is your mother tongue. Below {what}, line by line: the English and its {n} translation. Topic: {it['topic']}. Style wanted: {s} Common English words written in {n} letters are fine.

Find only REAL problems: a wrong meaning, a wrong or missing number, a missing or added fact, a wrong maths word, a sentence a student would not understand when hearing it once, a sentence that sounds like word-for-word English, a jump between written and spoken style, a digit where people say a word ("1 name" instead of the {n} word for one), a spelling mistake. Do not change a line that is already good.

For each line with a real problem write exactly:
FIX 1.3V | the problem in a few English words | the complete corrected {n} line
If there is no problem at all, write NO FIX, and on the next line write CHECKED: and one English sentence of 20 to 30 words that names the lines you compared most carefully and why they are right.
The very last line is only the word DONE

'''+'\n'.join(f'{k} EN: {e}\n{k} {lg.upper()}: {d[k]}' for k,e in L)
def parse_f(R,keys):return {m[0]:(m[1].strip(),m[2].strip()) for m in re.findall(r'FIX\s*(\d+\.(?:N|\d+[VB]))\s*\|([^|\n]*)\|\s*(.+)',clean(R)) if m[0] in keys}
