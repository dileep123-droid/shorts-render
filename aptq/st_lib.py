import re
LANG={'te': ('Telugu', 'ఀ-౿', 'Everyday spoken Telugu as a friendly teacher in Andhra Pradesh or Telangana speaks. Not bookish (granthika) Telugu.'), 'hi': ('Hindi', 'ऀ-ॿ', 'Everyday spoken Hindi as a friendly teacher in Delhi or Patna speaks. Not Sanskrit-heavy Hindi. Always say "aap".'), 'ta': ('Tamil', '\u0b80-\u0bff', 'Everyday spoken Tamil (pechu Tamil) as a good Tamil teacher on YouTube speaks, in every line. Never change to written Tamil.'), 'kn': ('Kannada', 'ಀ-\u0cff', 'Everyday spoken Kannada as a friendly teacher in Bengaluru or Mysuru speaks. Not old literary Kannada.'), 'ml': ('Malayalam', 'ഀ-ൿ', 'Everyday spoken Malayalam as a friendly teacher in Kerala speaks. Not stiff written Malayalam.')}
LS=['en','te','hi','ta','kn','ml'];NM={'en':'English',**{k:v[0] for k,v in LANG.items()}};NS=4
STY='\n'.join(f'- {NM[k]}: {LANG[k][2]}' for k in LS[1:])
def about(it):
    q='\n'.join(f'Q{i}: {e}' for i,(k,e) in enumerate(it['L'],1));m='\n'.join('- '+x for x in it['more'])
    return f"""The lesson: {it['topic']}
What the student does in the moving drawing: {it['hand']}
Other sentences of the lesson (they show what the drawing contains):
{m}
The question sentence{'s' if len(it['L'])>1 else ''} now (words in curly brackets are filled with numbers or names later):
{q}
Q1 with numbers filled in: {it['show']}
Answer options for it: {' / '.join(it['opts'])}"""
RUL="""Rules for a new story
- The sum stays exactly the same: the same facts, the same meaning of every number, the same thing asked, the same answer for all numbers. Everything in curly brackets stays letter for letter, the same number of times. No new numbers, no numbers left out.
- The things that are counted and their units stay the same, because the drawing and the answer options show them. What changes: who does it (Indian first names from all regions, a grandmother, a farmer, a bus driver, a girl from class 6 ...), why it is done (a wedding, a school day, a harvest, a train journey ...), and the shape of the sentence.
- When a name, a letter or a person of the question also stands in the drawing, in the options or in the other sentences, keep it.
- Places and objects that the question or the other sentences name (a library, a bridge, a shop ...) stay, because they stand in the drawing. Do not turn them into other places.
- The story must fit the drawing. Short: at most 1.6 times as long as the question now. Very easy words, clear like a good exam paper. No hint of the answer.
- Four really different stories, not the same sentence with another name.
- If the question is pure letters, numbers, shapes or logic where a story would confuse, do not force one: write four other clear and lively ways to ask the same thing.
- Write each story first in English, then the same story in natural everyday language, never word for word. The word order must be the normal one of that language, also when numbers or brackets then stand in another order (English '{s} of 10 lilies' is in Telugu '10 లిలీల్లో {s}'):
"""+STY+"""
- Names of people in the letters of that language. Digits, signs and units as they are."""
def keys(it):return [f'{k}|{s}|{l}' for k,_ in it['L'] for s in range(1,NS+1) for l in LS]
def p_make(it):
    return f"""You write short stories for sums in a learning app for Indian exam students. The same drawing is shown again and again, so the question must be told in a new way every time. Do not search the internet.

{about(it)}

{RUL}

Write exactly {len(it['L'])*NS*6} lines, nothing else, in this form (question number, story number, language, text):
Q1 S1 EN | ...
Q1 S1 TE | ...
Q1 S1 HI | ...
Q1 S1 TA | ...
Q1 S1 KN | ...
Q1 S1 ML | ...
Q1 S2 EN | ...
and so on to Q{len(it['L'])} S{NS} ML. After the last line write only the word DONE"""
def lab(it):return {f'{k}|{s}|{l}':f'Q{i} S{s} {l.upper()}' for i,(k,_) in enumerate(it['L'],1) for s in range(1,NS+1) for l in LS}
def p_check(it,c):
    B=lab(it);return f"""You are a strict teacher of maths and reasoning who reads English, Telugu, Hindi, Tamil, Kannada and Malayalam like a mother tongue. Somebody else wrote new stories for a question of a learning app. Do not search the internet.

{about(it)}

{RUL}

The new stories
"""+'\n'.join(f'{B[k]} | {c[k]}' for k in keys(it))+"""

Work the sum out for every story: is it really the same sum with the same answer as the question now? Does it fit the drawing and the options? Then read every language line: same meaning as its English line, natural, no spelling mistake, clear at first reading. Find only REAL problems.
For each line with a real problem write exactly:
FIX Q1 S2 TE | the problem in a few English words | the complete corrected line
When the English line is wrong, correct all six lines of that story. If there is no problem at all, write: NO FIX
The very last line is only the word DONE"""
clean=lambda R:re.sub(r'\*\*|`|\u200e|\u200f','',R).replace('\\{','{').replace('\\}','}').replace('\\_','_').replace('\u00a0',' ')
def parse_m(R,it):
    B={v:k for k,v in lab(it).items()};d={}
    for q,s,l,t in re.findall(r'Q\s*(\d)\s*S\s*(\d)\s*(EN|TE|HI|TA|KN|ML)\s*[|:]\s*(.+)',clean(R)):
        k=B.get(f'Q{q} S{s} {l}')
        if k and k not in d:d[k]=t.strip().strip('|').strip()
    return d
def parse_c(R,it):
    B={v:k for k,v in lab(it).items()};R=clean(R)
    return {B[f'Q{q} S{s} {l}']:(b.strip(),t.strip()) for q,s,l,b,t in re.findall(r'FIX\s*Q\s*(\d)\s*S\s*(\d)\s*(EN|TE|HI|TA|KN|ML)\s*\|([^|\n]*)\|\s*(.+)',R) if f'Q{q} S{s} {l}' in B},bool(re.search(r'NO FIX|FIX\s*Q',R))
br=lambda s:sorted(re.findall(r'\{\w+\}',s));dg=lambda s:sorted(re.findall(r'\d+(?:[.,]\d+)*',re.sub(r'\{\w+\}','',s)))
def fault(it,k,t):
    a,s,l=k.split('|');e=dict(it['L'])[a]
    if not t:return 'missing'
    if br(e)!=br(t):return 'brackets'
    if dg(e)!=dg(t):return 'numbers'
    if len(t)>2.2*len(e)+70:return 'length'
    if l!='en':
        if re.search('['+''.join(x[1] for g,x in LANG.items() if g!=l)+']',t):return 'other script'
        if len(re.findall('[A-Za-z]{4,}',re.sub(r'\{\w+\}','',e)))>2 and len(re.findall(f'[{LANG[l][1]}]',t))<4:return 'not translated'
    elif re.search('['+''.join(x[1] for x in LANG.values())+']',t):return 'other script'
    return ''
