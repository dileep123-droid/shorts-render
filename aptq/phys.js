// PHY: real movement as pure functions of p (0..1 = how far the step is). Same p = same picture, so Back, Next, Stop and the finger keep working.
const PHY=(()=>{const {sin,cos,min,max,sqrt,abs,exp,PI,floor}=Math,cl=v=>v<0?0:v>1?1:v,rnd=i=>{const x=sin(i*127.1+11.7)*43758.5453;return x-floor(x)};
const P={
 // part of the step: when several things move one after another. i of n, each takes `w` of the step (0..1)
 turn(p,i,n,w=.4){const s=n>1?(1-w)*i/(n-1):0;return cl((p-s)/w)},
 // free fall and bounce: 0 = held up, 1 = lying on the ground. e = bounciness (stone .15, wood .3, rubber .6), n bounces
 fall(p,e=.35,n=3){p=cl(p);if(p>=1)return 1;let T=1,s=1;for(let i=0;i<n;i++){s*=e;T+=2*s}let t=p*T;if(t<1)return t*t;t-=1;let v=e;for(let i=0;i<n;i++){if(t<2*v){return 1-(v*v-(t-v)*(t-v))}t-=2*v;v*=e}return 1},
 // squash of a soft thing when it lands: scale {x,y} for the same p, e, n as fall
 squash(p,e=.35,n=3,k=.18){p=cl(p);let T=1,s=1;for(let i=0;i<n;i++){s*=e;T+=2*s}const t=p*T-1,q=t<0||p>=1?0:exp(-t*7)*cos(t*22)*k;return{x:1+q,y:1-q}},
 // thrown from (x0,y0) to (x1,y1), top of the path h px above the higher end -> {x,y,a} a = direction of flight
 toss(p,x0,y0,x1,y1,h=40){p=cl(p);const top=min(y0,y1)-h,u=sqrt(y0-top),d=sqrt(y1-top),T=u+d,t=p*T,y=top+(t-u)*(t-u);return{x:x0+(x1-x0)*p,y,a:Math.atan2(2*(t-u),(x1-x0)/T)}},
 // spring: goes from 0 to 1, passes over and swings back. n swings, k = how fast it calms
 spring(p,n=2.5,k=5){p=cl(p);return p>=1?1:1-exp(-k*p)*cos(2*PI*n*p)*(1-p)},
 // pendulum / hanging lamp / scale pointer that comes to rest at 0: angle for start angle a
 swing(p,a=.5,n=3,k=3.2){p=cl(p);return p>=1?0:a*exp(-k*p)*cos(2*PI*n*p)*(1-p*p)},
 // pan scale or seesaw: from tilt a to tilt b, with swinging
 tilt(p,a,b,n=2){return a+(b-a)*P.spring(p,n,4)},
 // cart, train, bus: speeds up, runs, brakes (constant acceleration u and braking d parts of the time)
 drive(p,u=.25,d=.3){p=cl(p);const v=1/(1-(u+d)/2);return p<u?v*p*p/(2*u):p<1-d?v*(p-u/2):1-v*(1-p)*(1-p)/(2*d)},
 // thing pushed over the floor, stopped by friction
 slide(p){p=cl(p);return 1-(1-p)*(1-p)},
 // rolling down a slope (starts slowly)
 slope(p){p=cl(p);return p*p},
 // turning of a wheel of radius r that has rolled the way s (no slipping)
 roll:(s,r)=>s/r,
 // meshed gear: angle of gear 2 when gear 1 (za teeth) has turned a, gear 2 has zb teeth
 gear:(a,za,zb)=>-a*za/zb,
 // water: level left (1..0) when a tank empties through a hole at the bottom (fast first, slow later)
 drain(p){p=cl(p);return(1-p)*(1-p)},
 // width of a falling water stream y px under the tap (gets thinner), w at the tap
 stream:(y,w=8)=>w/sqrt(sqrt(1+max(0,y)/18)),
 // surface of water while pouring: height offset at place u (0..1), calm at p=0 and p=1
 wave(u,ms,p,a=3){return a*sin(cl(p)*PI)*(sin(u*9+ms/140)*.6+sin(u*17-ms/95)*.4)},
 // domino / falling plank: angle 0..end (starts slowly, bounces once)
 topple(p,end=PI/2){return end*P.fall(p,.22,2)},
 // card turned over: {s,back} s = width factor, back = second side visible
 flip(p){const a=P.slide(cl(p))*PI;return{s:max(.02,abs(cos(a))),back:a>PI/2}},
 // sag of a rope/shelf under load w (0..1), len px
 sag:(w,len)=>len*.09*w,
 // small drops / sawdust / chips that fly from (x,y) at the moment p goes 0..1. o:{n,k colour,v speed,g,seed,r}
 bits(c,x,y,p,o={}){if(!(p>0&&p<1))return;const n=o.n||10,v=o.v||60,g=o.g||190,t=p*.9;c.save();c.globalAlpha*=1-p*p;c.fillStyle=o.k||'#e8d3a8';for(let i=0;i<n;i++){const a=-PI*(.12+.76*rnd(i+(o.seed||0))),s=v*(.5+.7*rnd(i*3+1+(o.seed||0)));c.beginPath();c.arc(x+cos(a)*s*t,y+sin(a)*s*t+g*t*t/2,(o.r||2)*(.6+.7*rnd(i*5+2)),0,2*PI);c.fill()}c.restore()},
 // shadow on the floor: smaller and lighter while the thing is h px above it
 shadow(c,x,y,w,h=0){const q=1/(1+max(0,h)/70);c.save();c.globalAlpha*=.36*q;c.fillStyle='#120818';c.beginPath();c.ellipse(x,y,max(1,w*(.55+.45*q)),max(1,w*.17*q),0,0,2*PI);c.fill();c.restore()},rnd,cl};
return P})();

// Meta sometimes writes FX.name for a PHY helper (or the other way round): both names work
if(typeof FX!=='undefined'){for(const k in PHY)if(!(k in FX))FX[k]=PHY[k];for(const k in FX)if(!(k in PHY))PHY[k]=FX[k]}
