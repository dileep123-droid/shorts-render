# GK questions of the scripts: Meta writes the moving explanation (whole code) for every question
import re,json,subprocess,os
STYLE='''You are a master of moving picture books and write canvas code for a learning app for Indian exam students. Write the moving explanation for ONE question. Plain JavaScript, no libraries, no images, no Math.random, nothing remembered between calls.
Give exactly two things: const STEPS=[["short title","one short simple sentence"],...] with 4 to 6 steps, and function draw(c,i,p,ms){...}.
c is a 2D canvas context, the picture is 360 wide and 330 high. i = step number from 0. p goes from 0 to 1 while the step runs; at p=1 everything lies still and is right. ms = clock for small endless movement (waves, flags, breathing). draw paints the whole picture new, only from i, p and ms.
Also draw(c,101,p,ms), draw(c,102,p,ms), draw(c,103,p,ms): the student chose wrong answer 1, 2 or 3. Show in one small moving picture where the chosen thing really belongs (its own fact), and beside it the right answer with its fact.

What makes it good:
1. A small film about THIS fact: every step has its own large action by the real things of the story. Things fall with gravity and bounce, roll, pour, sail, grow, open, are built, march, burn, flow. Not only fading. Two steps never look alike.
2. Teach in depth: when, where, who, why, what came of it, as far as the facts below say it. Only these facts, no other dates or numbers.
3. Rich colours, soft light and shadow, a real Indian place as background, things with volume. Common people: brown skin, daily Indian clothes, use FX.person.
4. The last step shows the right answer large and complete, with its words in a label.
5. Labels: only with H.label, at most 5 in one picture, each at a free place, none on another, none over a face. At least 13 px.
Never draw: the lions of Ashoka or the State Emblem, signs of political parties, logos, the face of a person who really lived (show a framed name plate, a crown, a pen, a spinning wheel or another thing instead), gods as cartoons, blood or dead people. Never draw an own outline of India or of a state: use H.india.

Ready helpers (all pure functions, use them):
H.india(c,x,y,w,{hi:["Bihar"],p,rivers:["Ganga"],rp}) true map of India, w wide (at most 280), 1.13 w high; hi = lit states (new spelling: Odisha, Uttarakhand, Telangana, Jammu & Kashmir, Ladakh ...; rivers known: Ganga Yamuna Brahmaputra Indus Chenab Jhelum Ravi Beas Sutlej Chambal Betwa Son Gandak Ghaghra Mahanadi Godavari Krishna Kaveri Tungabhadra Bhima Narmada Tapi Mahi Pennar Indravati Brahmani), p = they rise, rp = rivers run. H.at(lon,lat,x,y,w) -> [x,y] of a place on this map. H.pin(c,lon,lat,x,y,w,"Patna",p,{side:"l" or "r",dy}) pin falls on the place and shows its name. Use the map when the question is about places; give the true longitude and latitude. For places outside India draw no map.
H.label(c,"text",x,y,{to:[x,y],s:size,a:0..1,col,back}) name on a dark plate, optional thin line to the thing.
PHY.fall(p,e) 0..1 falling with bounce; PHY.toss(p,x0,y0,x1,y1,h) -> {x,y}; PHY.spring(p); PHY.swing(p,angle); PHY.drive(p); PHY.slide(p); PHY.turn(p,i,n,w) part of the step for thing i of n; PHY.shadow(c,x,y,w,h); PHY.bits(c,x,y,p,{n,k:colour}).
FX.person(c,x,y,h,who,{act,p,look,mood,flip},ms) feet at x,y, h high; who: man woman boy girl oldman oldwoman farmer farmerwoman teacher student officeman officewoman shopkeeper soldier police doctor engineer mason potter boatman fisherman scientist dancer musician; act: stand walk run point wave hold carry sit think cheer count push pull; mood: happy proud curious surprised sad. Scenes before 1900: never soldier, police, officeman, officewoman, student, doctor, engineer (they wear today's clothes); never man, mason, shopkeeper, boy, girl either; use farmer, farmerwoman, oldman, oldwoman, potter, boatman, and show armies by flags, tents, horses, cannons, shields.
FX.burst(c,x,y,p,{r}); FX.glint(c,x,y,p,r); FX.dust(c,x,y,p,r); FX.splash(c,x,y,p,{size}); FX.water(c,x,y,w,h,level,ms); FX.river(c,x,y,w,h,ms); FX.rain(c,x,y,w,h,ms); FX.boat(c,x,y,len,ms); FX.train(c,x,y,len,dist,ms); FX.clock(c,x,y,r,hour); FX.arrow(c,x0,y0,x1,y1,p); FX.scale(c,x,y,w,left,right,p).
Two faults happen often, avoid them: (1) a number that is not finite (NaN) in a canvas call: give every helper all its numbers, clamp values before Math.sqrt and before a radius, never divide by 0, never read past the end of a list; (2) the same i, p, ms must always give the same picture: no let or list outside draw may be changed inside draw.
Keep the code under 11000 signs.'''
END='\nDo not make a picture. Write the code in one code block of at most 4 very long lines, no // comments. After it write the word DONE'
def facts(it):
    r=f"\nQuestion: {it['q']}\nRight answer: {it['a']}\nWhy: {it['y']}\n"+''.join(f"Wrong answer {n+1}: {w[0]} - {w[1]}\n" for n,w in enumerate(it['w']))
    return r+f"Topic: {it['topic']}\nFacts from the lesson: {it['facts']}\n"
def sty(it):
    p=it.get('pic')
    if not p:return STYLE
    b=p['box'];s=STYLE.replace('no libraries, no images, no Math.random','no libraries, no Math.random').replace('function draw(c,i,p,ms){...}','function draw(c,i,p,ms,img){...}')
    lab=('True places in the picture (x,y in its pixels): '+'; '.join(f"{n} {x},{y}" for n,x,y in p['parts'])+'. A label with a line must point exactly to its place.\n' if p.get('parts') else 'You do not know where small parts lie: give no label lines to parts of it.\n')
    if p.get('scene'):return s+f'''

THE PICTURE: a finished real looking photo of "{p['name']}" is given to draw as img. It is {p['w']} wide and {p['h']} high, a whole scene without transparent places. Mix it with your code drawing:
- Show it in two or three steps where the real place or thing helps most, with c.drawImage(img,sx,sy,sw,sh,x,y,w,h), never stretched: once as the full place behind the action with a slow camera move (the source rectangle moves or grows a little), or inside a round or framed window that opens, or one part of it large.
- Work on top of it with code so that it lives: arrows, light, a ring round the important place, falling rain, flowing water, a person from behind, numbers, labels on a light plate so that they can be read.
- The other steps and the wrong answers are code drawings. NEVER draw the same scene by code next to the photo.
'''+lab
    return s+f'''

THE PICTURE: a finished real looking picture of "{p['name']}" is given to draw as img. It is {p['w']} wide and {p['h']} high with transparent background; the thing itself fills x {b[0]} to {b[2]} and y {b[1]} to {b[3]} of it, so for standing on the ground its lowest edge y={b[3]} must touch the ground line. Mix it with your code drawing:
- Wherever {p['name']} is seen, in every step where it belongs, draw it with c.drawImage(img,sx,sy,sw,sh,x,y,w,h), large, never stretched, with a soft shadow under it. NEVER draw this thing by code.
- Everything else is code: the place around it, people, map, effects, all movement. Move the picture too: it rises stone by stone (clip), falls and bounces, turns a little, one part is shown large, light runs over it.
- If a step or a wrong answer is about another thing, draw that by code.
'''+('True places in the picture (x,y in its pixels): '+'; '.join(f"{n} {x},{y}" for n,x,y in p['parts'])+'. A label with a line must point exactly to its place.\n' if p.get('parts') else 'You do not know where small parts lie: give no label lines to parts of it.\n')
def p_make(it):return sty(it)+facts(it)+END
def p_fix(it,code,f):return sty(it)+facts(it)+'\nThis code was written for it:\n'+code+'\n\nA test found these faults:\n- '+'\n- '.join(f)+'\nRepair exactly these faults and keep everything else that is good. Give the complete code again.'+END
def p_check(it,r):
    t=' | '.join(f"{a}: {b}" for a,b in r['steps']);x=' ; '.join(r['texts'][:60]);m=' ; '.join(f"{n} = longitude {a}, latitude {b}" for n,a,b in r['pins'][:14])
    return 'You check a moving explanation of an exam question. Compare it strictly with the facts.'+facts(it)+f"\nTexts of its steps: {t}\nLabels in the pictures: {x}\n"+(f"Places on the map: {m}\n" if m else '')+'''
Answer only in this form, one line for each real fault, at most 5 lines:
FAULT | what is wrong | what is right
A fault is: a text that says something false or against the facts, a date, number or name that is not in the facts and is wrong, a label for the wrong thing, a map place more than 60 km from its true position (give the right longitude and latitude), broken English, a text that gives a wrong answer as right. Style and taste are not faults. If nothing is wrong write: FAULT | none | none
At the end write the word DONE'''
BAN=re.compile(r'\b(fetch|XMLHttpRequest|WebSocket|import|require|eval|Function|localStorage|sessionStorage|document|window|globalThis|self|navigator|location|setTimeout|setInterval|requestAnimationFrame|Image|constructor|__proto__|Date|performance)\b')
def code_of(R):
    B=re.findall(r'```[a-zA-Z]*\s*\n?(.*?)```',R,re.S);B=[b for b in B if 'STEPS' in b and 'draw' in b]
    if B:c=max(B,key=len)
    else:
        i=R.rfind('const STEPS');c=R[i:] if i>=0 else ''
        c=re.sub(r'\s*DONE\s*$','',c.strip())
        j=c.rfind('}');c=c[:j+1]
    return c.replace('\u00a0',' ').strip()
def test(it,code):
    if len(code)<900:return dict(f=['no complete code (const STEPS and function draw)'],texts=[],steps=[],pins=[])
    s=re.sub(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'','""',code);m=BAN.search(s)
    if m:return dict(f=[f'the word {m[1]} may not be used in the code'],texts=[],steps=[],pins=[])
    d=os.path.dirname(os.path.abspath(__file__))
    try:p=subprocess.run(['node',os.path.join(d,'test.js')],input=json.dumps(dict(code=code,a=it['a'],w=len(it['w']),pic=it.get('pic'))),capture_output=True,text=True,encoding='utf8',timeout=60,env={'PATH':os.environ.get('PATH',''),'SYSTEMROOT':os.environ.get('SYSTEMROOT','')});return json.loads(p.stdout)
    except Exception as e:return dict(f=['the test could not finish: '+type(e).__name__],texts=[],steps=[],pins=[])
def faults(R):
    L=re.findall(r'^\W*FAULT\s*\|\s*([^|\n]+?)\s*\|\s*([^\n]+)',R.replace('\\|','|'),re.M)
    if not L:return None
    return [f"{a}. Right is: {b.strip(' |')}" for a,b in L if a.strip().lower() not in('none','no fault','what is wrong')]
