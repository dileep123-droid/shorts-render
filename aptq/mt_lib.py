import re
LANG={'te': ('Telugu', 'ఀ-౿', 'Everyday spoken Telugu as a friendly teacher in Andhra Pradesh or Telangana speaks. Not bookish (granthika) Telugu.'), 'hi': ('Hindi', 'ऀ-ॿ', 'Everyday spoken Hindi as a friendly teacher in Delhi or Patna speaks. Not Sanskrit-heavy Hindi. Always say "aap".'), 'ta': ('Tamil', '\u0b80-\u0bff', 'Everyday spoken Tamil (pechu Tamil) as a good Tamil teacher on YouTube speaks, in every line. Never change to written Tamil.'), 'kn': ('Kannada', 'ಀ-\u0cff', 'Everyday spoken Kannada as a friendly teacher in Bengaluru or Mysuru speaks. Not old literary Kannada.'), 'ml': ('Malayalam', 'ഀ-ൿ', 'Everyday spoken Malayalam as a friendly teacher in Kerala speaks. Not stiff written Malayalam.')}
WH='These are the texts of drawings that explain exam questions step by step: first short LABELS that stand on the drawing, then the sentences that a teacher says while the labels light up, and notes about typical mistakes.'
def rules(lg):
    n,_,s=LANG[lg]
    return f"""- {s}
- Two versions. NORMAL: the way students really talk today; common English words (speed, ratio, percent, average, profit) are fine, always written in {n} letters. PURE: no English word at all, not even in {n} letters; use the easy {n} word of the school books.
- Very easy words and short sentences. Say the MEANING, never the shape of the English sentence. The same polite form everywhere.
- A label stays very short, and a sentence uses the same words as its labels.
- Every number, sign, formula, unit (km/h, cm, kg, %), point or angle name (ABC, x, DT) and every answer stays exactly as it is, in digits 0-9. A number written as a word may stay a word.
- If the line is about English letters, codes or English example words, keep those letters and words in English.
- Names of people: in {n} letters, always the same spelling.
- Every fact stays the same. Add nothing, leave nothing out."""
num=lambda L:'\n'.join(f"{i}{' (label)' if k[0]=='a' else ''}: {e}" for i,(k,e) in enumerate(L,1))
def p_make(it):
    n=LANG[it['lg']][0]
    return f"""Translate from English into {n} for exam students who read on a phone. Do not search the internet. {WH} Topic: {it['topic']}.

Rules
{rules(it['lg'])}

Write for every line below its number, a colon, and the NORMAL {n} text. If that text has any English word in it (also one written in {n} letters), write right after it one more line with the same number and the letter P, a colon, and the PURE {n} text, like this:
7: normal text
7P: pure text
If the normal text has no English word, write no P line. Do not write the word label. Nothing else. After the last line write only the word DONE

"""+num(it['L'])
def p_check(it,c):
    n=LANG[it['lg']][0];T=[]
    for i,(k,e) in enumerate(it['L'],1):
        T.append(f"{i} EN: {e}\n{i} {it['lg'].upper()}: {c[k]}"+(f"\n{i}P PURE: {c[k+'P']}" if k+'P' in c else ''))
    return f"""You are a {n} teacher of mathematics and reasoning for exam students, and {n} is your mother tongue. {WH} Somebody else translated them. Topic: {it['topic']}. Do not search the internet.

Rules they had to follow
{rules(it['lg'])}
A P line is only there when the normal line has an English word.

Find only REAL problems: a wrong meaning, a wrong or missing number, a wrong school word, a line a student would not understand, a line that sounds like word-for-word English, a mixed polite form, a spelling mistake, a short label that became long, an English word in a P line, a missing P line. Do not change a line that is already good.

For each line with a real problem write exactly:
FIX 12 | the problem in a few English words | the complete corrected {n} line
or, for the pure line:
FIX 12P | the problem in a few English words | the complete corrected pure {n} line
If there is no problem at all, write NO FIX, and on the next line write CHECKED: and one English sentence of 20 to 30 words that names the lines you compared most carefully and why they are right.
The very last line is only the word DONE

"""+'\n'.join(T)
clean=lambda R:re.sub(r'\*\*|`|\u200e|\u200f','',R).replace('\\{','{').replace('\\}','}').replace('\\_','_').replace('\u00a0',' ')
def parse_m(R,L):
    d={}
    for l in clean(R).split('\n'):
        m=re.match(r'\s*(\d+)\s*(P?)\s*(?:\((?:label|P)\))?\s*[:|.)]\s*(.+)',l)
        if m and 1<=int(m[1])<=len(L):
            k=L[int(m[1])-1][0]+m[2]
            if k not in d:d[k]=re.sub(r'^\(label\)\s*','',m[3]).strip()
    return d
def parse_c(R,L):
    R=clean(R);return {L[int(a)-1][0]+p:(b.strip(),c.strip()) for a,p,b,c in re.findall(r'FIX\s*(\d+)\s*(P?)\s*\|([^|\n]*)\|\s*(.+)',R) if 1<=int(a)<=len(L)},bool(re.search(r'NO FIX|FIX\s*\d+\s*P?\s*\|',R))
def clean_p(L,d,lg):   # a faulty pure line is taken out and counted; the normal line stays
    b=[]
    for k,e in L:
        p=k+'P'
        if p in d and (d[p]==d.get(k) or fault(e,d[p],lg)):
            if d[p]!=d.get(k):b.append(p)
            d.pop(p)
    return b
dg=lambda s:sorted(re.findall(r'\d+(?:\.\d+)?',re.sub(r'\{\w+\}','',s)))
_U={w:i for i,w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split())}
_U.update({w:(i+2)*10 for i,w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split())})
_U.update(dict(first=1,second=2,third=3,fifth=5,eighth=8,ninth=9,twelfth=12,half=2,double=2,twice=2,once=1,single=1,both=2,dozen=12,quarter=4));_U.update({w+'th':v for w,v in list(_U.items()) if w in('four','six','seven','ten','eleven','thirteen','fourteen','fifteen','sixteen','seventeen','eighteen','nineteen')});_U.update({w[:-1]+'ieth':v for w,v in list(_U.items()) if w.endswith('ty')})
_M=dict(hundred=100,thousand=1000,lakh=10**5,lakhs=10**5,million=10**6,crore=10**7,crores=10**7,billion=10**9,hundreds=100,thousands=1000,hundredth=100)
def word_numbers(e):   # every value that the number words of a sentence can mean: "eighty-four" -> 84, "two hundred and six" -> 206, "nineteen forty-seven" -> 1947
    V=set();W=re.findall('[a-z]+|[0-9.,]+',e.lower())
    for i in range(len(W)):
        tot=cur=0;n=0;pair=None
        for w in W[i:i+10]:
            if w in _U:
                v=_U[w]
                if n and cur%100>=10 and v>=10 and cur<100:pair=cur*100+v;V.add(pair)
                elif pair is not None and v<10:V.add(pair+v)
                cur+=v
            elif re.fullmatch(r'[0-9][0-9.,]*',w) and not n:
                try:cur=float(w.replace(',','').rstrip('.'))
                except ValueError:break
            elif w in _M:
                cur=(cur or 1)*_M[w]
                if _M[w]>=1000:tot+=cur;cur=0
            elif w in('and','a') and n:continue
            else:break
            n+=1;V.add(float(tot+cur));V.add(float(cur))
    return V
def same_numbers(e,t):   # digits of the English must all be there; more digits only when a number word of the English has that value
    import collections
    q=lambda s:collections.Counter(float(x.replace(',','')) for x in re.findall(r'\d+(?:,\d+)*(?:\.\d+)?',re.sub(r'\{\w+\}','',s)))
    a,b=q(e),q(t);miss=a-b;more=b-a;V={float(v) for v in word_numbers(e)}
    return not miss and all(x in V for x in more)
MIL=dict(te='మిలియ',hi='मिलिय',ta='மில்லிய',kn='ಮಿಲಿಯ',ml='മില്യ|മില്ല്യ|മിലിയ|ദശലക്ഷ')
BIL=dict(te='బిలియ',hi='बिलिय|अरब',ta='பில்லிய',kn='ಬಿಲಿಯ',ml='ബില്യ|ബില്ല്യ|ബിലിയ')
LAK=dict(te='లక్ష',hi='लाख',ta='லட்ச|இலட்ச',kn='ಲಕ್ಷ',ml='ലക്ഷ')
TEN=dict(te='పది లక్ష|పదుల లక్ష|దశలక్ష|పదిలక్ష',hi='दस लाख|दसियों लाख|दसों लाख',ta='பத்து லட்ச|பல பத்து|பத்துலட்ச|பத்து இலட்ச',kn='ಹತ್ತು ಲಕ್ಷ|ಹತ್ತಾರು ಲಕ್ಷ|ದಶಲಕ್ಷ',ml='പത്ത് ലക്ഷ|പത്തു ലക്ഷ|പത്തുലക്ഷ|ദശലക്ഷ')
def units(e,t,lg):   # 3 million is not 3 lakh; millions are not lakhs; a word left in English is no translation
    l=e.lower()
    for w,D in(('million',MIL),('billion',BIL)):
        if re.search(r'\d[\d,.]*[ -]'+w,l) and not re.search(D[lg]+'|'+w,t,re.I):return 'unit '+w
    if re.search(r'\bmillions\b',l) and not re.search(r'\blakhs?\b',l) and re.search(LAK[lg],t) and not re.search(MIL[lg]+'|'+TEN[lg],t):return 'unit millions'
    if re.search(r'\b[A-Za-z]?[a-z]{3,}\b',nof(re.sub(r'\{\w+\}','',e))) and not re.search('['+LANG[lg][1]+']',t):return 'not translated'
    return ''
def nof(e):return re.sub(r'(?<![A-Za-z])(?:cosec|sin|cos|tan|cot|sec|csc|sqrt|theta|alpha|beta|log)(?![a-wyz]|x[a-z])',' ',e)   # 2 Jan 2027: formula words stay as they are
EW=[False]
def words_ok(topic):   # letter, code and word questions: an English example word (cat, pen) stays English
    EW[1:]=[bool(re.search(r'Input and Output|Coding-Decoding',topic))]
    EW[0]=bool(re.search(r"Input and Output|Analogy|Classification|Coding-Decoding|matching and sorting|letter|word|dictionar|alphabet|jumbl|vowel|spell",topic,re.I))
def fault(e,t,lg):
    if not t:return 'missing'
    if EW[0] and t.strip().lower()==e.strip().lower() and all(len(x.split())==1 for x in e.split(',')):return ''
    if EW[1:]==[True] and t.strip()==e.strip() and not re.search(r'[.?!]$',e.strip()):return ''   # word-machine rows (pen 42 apple book 30) stay English
    if sorted(re.findall(r'\{\w+\}',e))!=sorted(re.findall(r'\{\w+\}',t)):return 'brackets'
    if not same_numbers(e,t):return 'numbers'
    if u:=units(e,t,lg):return u
    if re.search('['+''.join(x[1] for g,x in LANG.items() if g!=lg)+']',t):return 'other script'
    w=re.findall('[A-Za-z]{4,}',nof(re.sub(r'\{\w+\}','',e)));w=[x for x in w if not x.isupper()]   # puzzle words like SODLIER stay English
    if len(w)>1 and len(re.findall(f'[{LANG[lg][1]}]',t))<3:return 'not translated'
    if len(t)>2.6*len(e)+12:return 'length'
    return ''
def test(L,d,lg):return [(k,f) for k,e in L if (f:=fault(e,d.get(k),lg))]
