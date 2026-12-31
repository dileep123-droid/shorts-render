import re
LANG={'te': ('Telugu', 'ఀ-౿', 'Everyday spoken Telugu as a friendly teacher in Andhra Pradesh or Telangana speaks. Not bookish (granthika) Telugu.'), 'hi': ('Hindi', 'ऀ-ॿ', 'Everyday spoken Hindi as a friendly teacher in Delhi or Patna speaks. Not Sanskrit-heavy Hindi. Always say "aap".'), 'ta': ('Tamil', '\u0b80-\u0bff', 'Everyday spoken Tamil (pechu Tamil) as a good Tamil teacher on YouTube speaks, in every line. Never change to written Tamil.'), 'kn': ('Kannada', 'ಀ-\u0cff', 'Everyday spoken Kannada as a friendly teacher in Bengaluru or Mysuru speaks. Not old literary Kannada.'), 'ml': ('Malayalam', 'ഀ-ൿ', 'Everyday spoken Malayalam as a friendly teacher in Kerala speaks. Not stiff written Malayalam.')}
WH={'w':'Below are the words of a teaching drawing on a phone: titles, orders for the finger, questions, hints, short explanations and small labels. Lines of 25 letters or fewer stand INSIDE the drawing, so their translation must be just as short.','p':'Below are practice questions with a picture: question, options, hint, steps of the explanation, and what went wrong in a wrong option.'}
def rules(lg):
    n,_,s=LANG[lg]
    return f"""- {s} Questions and options: clear and exact, like a good exam paper in {n}.
- Very easy words and short sentences for a student who does not know the method. Say the MEANING, never the shape of the English sentence. The same polite form everywhere.
- Maths words that students hear in class (average, percent, speed, profit, ratio, cube) are welcome in {n} letters. No rare bookish words.
- Everything in curly brackets, like {{a}} or {{sum}}, is filled with a number later: keep each one exactly, the same number of times, and place it so that the sentence is right for any number.
- Every number, sign, unit and formula stays exactly as it is, in digits. Names of people in {n} letters. Option letters A B C D, names of points and code letters stay English.
- Every fact stays the same. Add nothing, leave nothing out."""
num=lambda L:'\n'.join(f'{i}: {e}' for i,(k,e) in enumerate(L,1))
def p_make(it):
    n=LANG[it['lg']][0]
    return f"""Translate from English into {n} for exam students who read on a phone. Do not search the internet. {WH[it['k']]} Topic: {it['topic']}.

Rules
{rules(it['lg'])}

Write one line for every line below: the same number, a colon, and the {n} text. Nothing else. After the last line write only the word DONE

"""+num(it['L'])
def p_check(it,c):
    n=LANG[it['lg']][0]
    return f"""You are a {n} teacher of maths and reasoning, and {n} is your mother tongue. {WH[it['k']]} Somebody else translated them. Topic: {it['topic']}. Do not search the internet.

Rules they had to follow
{rules(it['lg'])}

Find only REAL problems: a wrong meaning, a wrong or missing number or curly bracket, a wrong maths word, a line a student would not understand, a line that sounds like word-for-word English, a mixed polite form, a spelling mistake, a short label that became long. Do not change a line that is already good.

For each line with a real problem write exactly:
FIX 12 | the problem in a few English words | the complete corrected {n} line
If there is no problem at all, write NO FIX, and on the next line write CHECKED: and one English sentence of 20 to 30 words that names the lines you compared most carefully and why they are right.
The very last line is only the word DONE

"""+'\n'.join(f'{i} EN: {e}\n{i} {it["lg"].upper()}: {c[k]}' for i,(k,e) in enumerate(it['L'],1))
clean=lambda R:re.sub(r'\*\*|`|\u200e|\u200f','',R).replace('\\{','{').replace('\\}','}').replace('\\_','_').replace('\u00a0',' ')
def parse_m(R,L):
    d={}
    for l in clean(R).split('\n'):
        m=re.match(r'\s*(\d+)\s*[:|.)]\s*(.+)',l)
        if m and 1<=int(m[1])<=len(L) and L[int(m[1])-1][0] not in d:d[L[int(m[1])-1][0]]=m[2].strip()
    return d
def parse_c(R,L):
    R=clean(R);return {L[int(a)-1][0]:(b.strip(),c.strip()) for a,b,c in re.findall(r'FIX\s*(\d+)\s*\|([^|\n]*)\|\s*(.+)',R) if 1<=int(a)<=len(L)},bool(re.search(r'NO FIX|FIX\s*\d+\s*\|',R))
dg=lambda s:sorted(re.findall(r'\d+(?:\.\d+)?',re.sub(r'\{\w+\}','',s)))
def fault(e,t,lg):
    if not t:return 'missing'
    if sorted(re.findall(r'\{\w+\}',e))!=sorted(re.findall(r'\{\w+\}',t)):return 'brackets'
    if dg(e)!=dg(t):return 'numbers'
    if re.search('['+''.join(x[1] for g,x in LANG.items() if g!=lg)+']',t):return 'other script'
    w=re.findall('[A-Za-z]{4,}',re.sub(r'\{\w+\}','',e))
    if len(w)>1 and len(re.findall(f'[{LANG[lg][1]}]',t))<3:return 'not translated'
    if len(t)>2.6*len(e)+12:return 'length'
    return ''
def test(L,d,lg):return [(k,f) for k,e in L if (f:=fault(e,d.get(k),lg))]
