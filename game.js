const $=i=>document.getElementById(i),cv=$('c'),g=cv.getContext('2d'),W=cv.width,H=cv.height,TAU=Math.PI*2;
const R=(a,b)=>a+Math.random()*(b-a),C=(v,a,b)=>Math.max(a,Math.min(b,v));
const ld=(k,d)=>{try{const v=localStorage.getItem(k);return v===null?d:v}catch(e){return d}};
const sv=(k,v)=>{try{localStorage.setItem(k,v)}catch(e){}};
let scores=[],me=null,best=0,muted=ld('stardriftMute','0')==='1',starting=false,editing=false;
const cid=(()=>{let v=ld('stardriftCid','');if(!v){v=Math.random().toString(36).slice(2)+Date.now().toString(36);sv('stardriftCid',v)}return v})();
async function api(path,body){
  try{
    const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,cid})}:{headers:{'X-Cid':cid}});
    return await r.json();
  }catch(e){return null}
}
function setLive(n){
  const t=n===null?'Server offline':n+' online';
  E.live.textContent=E.live2.textContent=t;
  E.live.className=E.live2.className=n===null?'live off':'live';
}
function applyState(s){
  if(!s){setLive(null);return}
  if(s.error)return;
  setLive(s.online);
  scores=s.scores||[];me=s.me||null;
  if(me){
    name=me.name;best=me.best;E.chg.hidden=false;
    if(!editing){E.pn.value=me.name;E.pn.readOnly=true}
    E.hint.textContent='One pilot name per PC. You can change it any time.';
  }
  renderScores();
}
const E={sc:$('sc'),bs:$('bs'),mu:$('mu'),bar:$('bar'),hp:$('hp'),fx:$('fx'),ov:$('ov'),ot:$('ot'),od:$('od'),os:$('os'),pn:$('pn'),hint:$('hint'),chg:$('chg'),live:$('live'),live2:$('live2'),go:$('go'),sl:$('sl'),snd:$('snd')};
const PU={s:{c:'#3df5c8',l:'S',n:'Shield'},m:{c:'#ff4dd2',l:'M',n:'Magnet'},w:{c:'#7fb2ff',l:'T',n:'Slow time'}};

// ---------- sound ----------
let ac;
function sfx(f,d=.12,t='sine',v=.07,s=0){
  if(muted)return;
  try{
    ac=ac||new(window.AudioContext||window.webkitAudioContext)();
    const n=ac.currentTime,o=ac.createOscillator(),a=ac.createGain();
    o.type=t;o.frequency.setValueAtTime(f,n);
    if(s)o.frequency.exponentialRampToValueAtTime(Math.max(30,f+s),n+d);
    a.gain.setValueAtTime(v,n);a.gain.exponentialRampToValueAtTime(.001,n+d);
    o.connect(a);a.connect(ac.destination);o.start();o.stop(n+d);
  }catch(e){}
}

// ---------- state ----------
const ship={x:W/2,y:H-120,tx:W/2,ty:H-120,tilt:0};
let S,hz=[],st=[],pu=[],bh=[],pt=[],pop=[],bg=[];
let running=false,paused=false,over=false,name='GUEST',keys={};
for(let i=0;i<110;i++)bg.push({x:R(0,W),y:R(0,H),z:i%3});

function reset(){
  S={score:0,lives:3,t:0,combo:0,comboT:0,inv:0,shield:0,magnet:0,slow:0,shake:0,level:1,stars:0,near:0,tH:1,tS:.5,tP:9,tB:0};
  hz=[];st=[];pu=[];bh=[];pt=[];pop=[];
  ship.x=ship.tx=W/2;ship.y=ship.ty=H-120;
}
reset();
const mu=()=>C(1+Math.floor(S.combo/5),1,8);

// ---------- spawning ----------
function spawnHazard(d){
  const comet=Math.random()<.55,a=R(-.35,.35),sp=(comet?R(240,340):R(110,200))*(.8+.18*d);
  hz.push({k:comet?'c':'r',x:R(20,W-20),y:-50,vx:Math.sin(a)*sp,vy:Math.cos(a)*sp,r:comet?R(9,15):R(18,32),rot:0,vr:R(-2,2),seed:R(0,9),near:0});
}
function spawnStars(){
  const n=Math.random()<.45?1:6,cx=R(80,W-80),amp=R(30,90),ph=R(0,6);
  for(let i=0;i<n;i++)st.push({x:C(cx+(n>1?Math.sin(i*.9+ph)*amp:0),16,W-16),y:-20-i*46,tw:R(0,6)});
}
const spawnPU=()=>pu.push({t:'smw'[Math.floor(Math.random()*3)],x:R(40,W-40),y:-30,ph:0});
const spawnBH=()=>bh.push({x:R(110,W-110),y:-80,r:20,pull:170,a:0});

// ---------- effects ----------
function burst(x,y,c,n){for(let i=0;i<n;i++)pt.push({x,y,vx:R(-190,190),vy:R(-190,190),l:R(.3,.7),m:.7,c,s:R(2,4)})}
const say=(x,y,t,c,big)=>pop.push({x,y,t,c,l:1,big});

function hit(){
  if(S.shield>0){S.shield=0;S.inv=.5;burst(ship.x,ship.y,'#3df5c8',20);sfx(320,.25,'triangle',.1,-160);say(ship.x,ship.y-30,'Shield broken','#3df5c8');return}
  S.lives--;S.combo=0;S.comboT=0;S.inv=1.6;S.shake=14;
  burst(ship.x,ship.y,'#ff4d6d',26);burst(ship.x,ship.y,'#ffb347',14);sfx(130,.4,'sawtooth',.13,-90);
  if(S.lives<=0)endGame();
}

// ---------- update ----------
function update(rd){
  const dt=rd*(S.slow>0?.5:1),d=Math.min(1+S.t/30,3);
  S.t+=dt;S.score+=dt*3;
  S.comboT-=rd;if(S.comboT<=0)S.combo=0;
  S.inv-=rd;S.magnet-=rd;S.slow-=rd;S.shake=Math.max(0,S.shake-rd*30);

  const sp=520*rd;
  if(keys.ArrowLeft||keys.a)ship.tx-=sp;if(keys.ArrowRight||keys.d)ship.tx+=sp;
  if(keys.ArrowUp||keys.w)ship.ty-=sp;if(keys.ArrowDown||keys.s)ship.ty+=sp;

  for(const b of bh){
    const dx=b.x-ship.x,dy=b.y-ship.y,dd=Math.hypot(dx,dy);
    if(dd<b.pull&&dd>1){const f=(1-dd/b.pull)*230*dt;ship.x+=dx/dd*f;ship.y+=dy/dd*f;ship.tx+=dx/dd*f;ship.ty+=dy/dd*f}
  }
  ship.tx=C(ship.tx,22,W-22);ship.ty=C(ship.ty,90,H-36);
  const k=Math.min(1,14*rd);
  ship.tilt=C((ship.tx-ship.x)*.012,-.45,.45);
  ship.x+=(ship.tx-ship.x)*k;ship.y+=(ship.ty-ship.y)*k;

  if((S.tH-=dt)<=0){spawnHazard(d);S.tH=R(.6,1.1)/d}
  if((S.tS-=dt)<=0){spawnStars();S.tS=R(1.4,2.4)}
  if((S.tP-=dt)<=0){spawnPU();S.tP=R(12,18)}
  if(S.t>20&&(S.tB-=dt)<=0){spawnBH();S.tB=R(14,22)}

  for(let i=bh.length-1;i>=0;i--){
    const b=bh[i];b.y+=55*dt;b.a+=dt*2;
    if(Math.hypot(b.x-ship.x,b.y-ship.y)<b.r+6&&S.inv<=0)hit();
    if(b.y>H+120)bh.splice(i,1);
  }
  for(let i=hz.length-1;i>=0;i--){
    const h=hz[i];h.x+=h.vx*dt;h.y+=h.vy*dt;h.rot+=h.vr*dt;
    const dd=Math.hypot(h.x-ship.x,h.y-ship.y);let dead=false;
    if(dd<h.r+11&&S.inv<=0){burst(h.x,h.y,'#ffb36b',14);hit();dead=true}
    else if(!h.near&&dd<h.r+28&&dd>h.r+11&&S.inv<=0){
      h.near=1;S.near++;const b=25*mu();S.score+=b;S.comboT=Math.max(S.comboT,1.2);
      say(ship.x,ship.y-34,'Close call +'+b,'#ffffff');sfx(880,.08,'square',.04);
    }
    if(dead||h.y>H+70||h.x<-70||h.x>W+70)hz.splice(i,1);
  }
  for(let i=st.length-1;i>=0;i--){
    const s=st[i];s.y+=(140+S.level*8)*dt;
    let dd=Math.hypot(s.x-ship.x,s.y-ship.y);
    if(S.magnet>0&&dd<190&&dd>1){s.x+=(ship.x-s.x)/dd*430*dt;s.y+=(ship.y-s.y)/dd*430*dt;dd=Math.hypot(s.x-ship.x,s.y-ship.y)}
    let eaten=false;for(const b of bh)if(Math.hypot(b.x-s.x,b.y-s.y)<b.r){eaten=true;burst(s.x,s.y,'#b36bff',4)}
    if(dd<24){
      S.combo++;S.comboT=2.6;S.stars++;const v=10*mu();S.score+=v;
      say(s.x,s.y-10,'+'+v,'#ffd75e');burst(s.x,s.y,'#ffd75e',7);sfx(520+Math.min(S.combo,20)*35,.1,'triangle',.08);eaten=true;
    }
    if(eaten||s.y>H+30)st.splice(i,1);
  }
  for(let i=pu.length-1;i>=0;i--){
    const p=pu[i];p.y+=110*dt;p.ph+=dt*4;
    if(Math.hypot(p.x-ship.x,p.y-ship.y)<30){
      const o=PU[p.t];
      if(p.t==='s')S.shield=1;else if(p.t==='m')S.magnet=8;else S.slow=5;
      say(p.x,p.y-20,o.n,o.c);burst(p.x,p.y,o.c,16);sfx(440,.3,'sine',.1,500);pu.splice(i,1);
    }else if(p.y>H+30)pu.splice(i,1);
  }

  const lv=1+Math.floor(S.t/25);
  if(lv>S.level){S.level=lv;S.score+=100;say(W/2,H/3,'Sector '+lv,'#ff8a3d',1);sfx(300,.5,'sawtooth',.06,600)}

  if(pt.length<500)pt.push({x:ship.x+R(-3,3),y:ship.y+16,vx:R(-25,25),vy:R(140,240),l:.3,m:.3,c:Math.random()<.5?'#ffb347':'#ff6b35',s:R(2,4)});
  for(let i=pt.length-1;i>=0;i--){const p=pt[i];p.x+=p.vx*rd;p.y+=p.vy*rd;if((p.l-=rd)<=0)pt.splice(i,1)}
  for(let i=pop.length-1;i>=0;i--){const p=pop[i];p.y-=40*rd;if((p.l-=rd*1.1)<=0)pop.splice(i,1)}
}

// ---------- drawing ----------
function drawBg(dt){
  const hue=((S.level*47)%360);
  g.fillStyle='#070614';g.fillRect(0,0,W,H);
  let q=g.createRadialGradient(W*.75,H*.25,0,W*.75,H*.25,380);
  q.addColorStop(0,`hsla(${hue},70%,35%,.25)`);q.addColorStop(1,'transparent');g.fillStyle=q;g.fillRect(0,0,W,H);
  q=g.createRadialGradient(W*.15,H*.85,0,W*.15,H*.85,340);
  q.addColorStop(0,`hsla(${hue+70},70%,30%,.2)`);q.addColorStop(1,'transparent');g.fillStyle=q;g.fillRect(0,0,W,H);
  for(const s of bg){
    const v=[25,60,130][s.z]*(1+S.level*.08);
    s.y+=v*dt;if(s.y>H){s.y=-4;s.x=R(0,W)}
    g.fillStyle=`rgba(236,234,255,${.25+s.z*.28})`;
    g.fillRect(s.x,s.y,s.z+1,s.z===2?v*.05+2:s.z+1);
  }
}
function starP(cx,cy,o,i,rot){g.beginPath();for(let k=0;k<10;k++){const r=k%2?i:o,a=rot+k*Math.PI/5-Math.PI/2;g.lineTo(cx+Math.cos(a)*r,cy+Math.sin(a)*r)}g.closePath()}

function drawShip(){
  if(S.inv>0&&Math.floor(S.inv*14)%2)return;
  g.save();g.translate(ship.x,ship.y);g.rotate(ship.tilt);
  if(S.shield>0){g.fillStyle='rgba(61,245,200,.12)';g.strokeStyle='rgba(61,245,200,.85)';g.lineWidth=2;g.beginPath();g.arc(0,0,31,0,TAU);g.fill();g.stroke()}
  const fl=12+Math.random()*12;
  g.fillStyle='#ff8a3d';g.beginPath();g.moveTo(-6,14);g.lineTo(6,14);g.lineTo(0,14+fl+8);g.fill();
  g.fillStyle='#fff3b0';g.beginPath();g.moveTo(-3,14);g.lineTo(3,14);g.lineTo(0,14+fl);g.fill();
  g.fillStyle='#ff4d6d';
  g.beginPath();g.moveTo(-8,2);g.lineTo(-19,19);g.lineTo(-7,14);g.fill();
  g.beginPath();g.moveTo(8,2);g.lineTo(19,19);g.lineTo(7,14);g.fill();
  g.fillStyle='#eceaff';g.beginPath();g.moveTo(0,-23);g.quadraticCurveTo(12,-6,8,14);g.lineTo(-8,14);g.quadraticCurveTo(-12,-6,0,-23);g.fill();
  g.fillStyle='#ff4d6d';g.beginPath();g.moveTo(0,-23);g.quadraticCurveTo(5,-17,6,-12);g.lineTo(-6,-12);g.quadraticCurveTo(-5,-17,0,-23);g.fill();
  g.fillStyle='#3a86ff';g.strokeStyle='#8d89b8';g.lineWidth=1.5;g.beginPath();g.arc(0,0,4.5,0,TAU);g.fill();g.stroke();
  g.restore();
}

function render(){
  g.save();
  if(S.shake>0)g.translate(R(-S.shake,S.shake)/2,R(-S.shake,S.shake)/2);
  const tm=performance.now()/1000;
  for(const b of bh){
    g.fillStyle='rgba(179,107,255,.06)';g.beginPath();g.arc(b.x,b.y,b.pull,0,TAU);g.fill();
    for(let i=0;i<4;i++){g.strokeStyle=`hsla(${270+i*15},80%,62%,${.65-i*.13})`;g.lineWidth=3;g.beginPath();g.arc(b.x,b.y,b.r+5+i*9,b.a*(i%2?1:-1)+i,b.a*(i%2?1:-1)+i+3.6);g.stroke()}
    g.fillStyle='#000';g.shadowColor='#b36bff';g.shadowBlur=24;g.beginPath();g.arc(b.x,b.y,b.r,0,TAU);g.fill();g.shadowBlur=0;
  }
  for(const s of st){g.fillStyle='#ffd75e';g.shadowColor='#ffd75e';g.shadowBlur=12;starP(s.x,s.y,13*(1+.12*Math.sin(tm*6+s.tw)),6,tm+s.tw);g.fill();g.shadowBlur=0}
  for(const p of pu){
    const o=PU[p.t],r=17+Math.sin(p.ph)*2;
    g.strokeStyle=o.c;g.fillStyle=o.c+'33';g.lineWidth=2.5;g.shadowColor=o.c;g.shadowBlur=14;
    g.beginPath();g.arc(p.x,p.y,r,0,TAU);g.fill();g.stroke();g.shadowBlur=0;
    g.fillStyle=o.c;g.font='bold 16px sans-serif';g.textAlign='center';g.textBaseline='middle';g.fillText(o.l,p.x,p.y+1);
  }
  for(const h of hz){
    if(h.k==='c'){
      const gr=g.createLinearGradient(h.x,h.y,h.x-h.vx*.22,h.y-h.vy*.22);
      gr.addColorStop(0,'rgba(143,211,255,.85)');gr.addColorStop(1,'rgba(143,211,255,0)');
      g.strokeStyle=gr;g.lineWidth=h.r*1.5;g.lineCap='round';g.beginPath();g.moveTo(h.x,h.y);g.lineTo(h.x-h.vx*.22,h.y-h.vy*.22);g.stroke();
      g.fillStyle='#e6f6ff';g.shadowColor='#8fd3ff';g.shadowBlur=16;g.beginPath();g.arc(h.x,h.y,h.r,0,TAU);g.fill();g.shadowBlur=0;
    }else{
      g.save();g.translate(h.x,h.y);g.rotate(h.rot);g.fillStyle='#4a4670';g.strokeStyle='#8d89b8';g.lineWidth=2;g.beginPath();
      for(let i=0;i<9;i++){const a=i/9*TAU,r=h.r*(.8+.2*Math.sin(h.seed+i*2.3));g.lineTo(Math.cos(a)*r,Math.sin(a)*r)}
      g.closePath();g.fill();g.stroke();g.restore();
    }
  }
  for(const p of pt){g.globalAlpha=Math.max(0,p.l/p.m);g.fillStyle=p.c;g.fillRect(p.x,p.y,p.s,p.s)}
  g.globalAlpha=1;
  if(!over)drawShip();
  g.textAlign='center';g.textBaseline='middle';
  for(const p of pop){g.globalAlpha=Math.max(0,p.l);g.fillStyle=p.c;g.font=(p.big?'bold 34px':'bold 15px')+' "Trebuchet MS",sans-serif';g.fillText(p.t,p.x,p.y)}
  g.globalAlpha=1;g.restore();
  if(S.slow>0){g.fillStyle='rgba(120,170,255,.09)';g.fillRect(0,0,W,H)}
  if(paused){g.fillStyle='rgba(7,6,20,.7)';g.fillRect(0,0,W,H);g.fillStyle='#eceaff';g.font='bold 40px "Trebuchet MS",sans-serif';g.textAlign='center';g.fillText('Paused',W/2,H/2-10);g.font='16px sans-serif';g.fillStyle='#8d89b8';g.fillText('Press P or click to resume',W/2,H/2+28)}
}

// ---------- HUD & scoreboard ----------
function setH(el,v,prop='textContent'){if(el._v!==v){el._v=v;el[prop]=v}}
function hud(){
  setH(E.sc,String(Math.floor(S.score)));
  setH(E.bs,`${name}, best ${Math.max(best,Math.floor(S.score))}`);
  setH(E.mu,'x'+mu());
  E.bar.style.width=(C(S.comboT/2.6,0,1)*100)+'%';
  setH(E.hp,'<span>♥</span>'.repeat(S.lives)+'<span class="off">♥</span>'.repeat(3-S.lives),'innerHTML');
  let f='';
  if(S.shield>0)f+=`<span style="color:${PU.s.c}">Shield ready</span>`;
  if(S.magnet>0)f+=`<span style="color:${PU.m.c}">Magnet ${Math.ceil(S.magnet)}s</span>`;
  if(S.slow>0)f+=`<span style="color:${PU.w.c}">Slow time ${Math.ceil(S.slow)}s</span>`;
  setH(E.fx,f,'innerHTML');
}
function renderScores(){
  E.sl.innerHTML='';
  if(!scores.length){const li=document.createElement('li');li.className='empty';li.textContent='No flights yet';E.sl.appendChild(li);return}
  scores.forEach((e,i)=>{
    const li=document.createElement('li'),a=document.createElement('span'),b=document.createElement('span');
    if(e.me)li.className='me';
    a.textContent=`${i+1}. ${e.n}`;b.textContent=String(e.s);li.append(a,b);E.sl.appendChild(li);
  });
}
function syncSound(){E.snd.textContent=muted?'Sound off':'Sound on'}

// ---------- flow ----------
async function startGame(){
  if(editing){E.od.textContent='Save your new name first, or press Escape to cancel.';return}
  if(starting)return;starting=true;
  if(!me){
    const nm=E.pn.value.trim();
    if(!nm){E.od.textContent='Enter a pilot name to launch. It stays locked to this PC.';E.pn.focus();starting=false;return}
    const r=await api('/api/register',{name:nm});
    if(!r||r.error){E.od.textContent=r?r.error:'Cannot reach the game server. Is server.py running?';starting=false;return}
    applyState(r);
  }
  starting=false;
  E.pn.blur();reset();over=false;paused=false;running=true;
  E.ov.style.display='none';document.body.classList.add('playing');
  sfx(260,.35,'sawtooth',.06,500);
}
function endGame(){
  running=false;over=true;document.body.classList.remove('playing');
  const sc=Math.floor(S.score),isBest=sc>best;
  if(sc>0)api('/api/score',{score:sc}).then(applyState);
  if(isBest)best=sc;
  sfx(220,.8,'sawtooth',.12,-170);
  E.ot.textContent='Rocket lost';
  E.od.textContent=isBest&&sc>0?'New personal best. Beat it again?':'One more run and you will get further.';
  E.os.innerHTML=`<div><b>${sc}</b>points</div><div><b>${S.stars}</b>stars</div><div><b>${S.near}</b>close calls</div>`;
  E.go.textContent='Fly again';
  setTimeout(()=>{E.ov.style.display='flex'},650);
}
function togglePause(){if(running){paused=!paused}}

E.go.addEventListener('click',startGame);
E.chg.addEventListener('click',async()=>{
  if(!editing){editing=true;E.pn.readOnly=false;E.pn.focus();E.pn.select();E.chg.textContent='Save name';return}
  const r=await api('/api/rename',{name:E.pn.value});
  if(!r||r.error){E.od.textContent=r?r.error:'Cannot reach the game server.';return}
  editing=false;E.chg.textContent='Change name';applyState(r);E.pn.blur();E.od.textContent='Name updated.';
});
E.snd.addEventListener('click',()=>{muted=!muted;sv('stardriftMute',muted?'1':'0');syncSound()});
function aim(e){const r=cv.getBoundingClientRect();ship.tx=(e.clientX-r.left)*W/r.width;ship.ty=(e.clientY-r.top)*H/r.height-(e.pointerType==='touch'?60:0)}
cv.addEventListener('pointermove',aim);
cv.addEventListener('pointerdown',e=>{aim(e);if(paused)paused=false});
window.addEventListener('keydown',e=>{
  if(document.activeElement===E.pn){
    if(e.key==='Enter'){editing?E.chg.click():startGame()}
    else if(e.key==='Escape'&&editing){editing=false;E.pn.value=me.name;E.pn.readOnly=true;E.pn.blur();E.chg.textContent='Change name'}
    return;
  }
  const k=e.key;keys[k]=keys[k.toLowerCase()]=1;
  if(k===' '||k.startsWith('Arrow'))e.preventDefault();
  if(!running&&(k==='Enter'||k===' ')&&E.ov.style.display!=='none')startGame();
  else if(k==='p'||k==='P')togglePause();
  else if(k==='m'||k==='M')E.snd.click();
});
window.addEventListener('keyup',e=>{keys[e.key]=keys[e.key.toLowerCase()]=0});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&running)paused=true});

let last=performance.now();
function loop(now){
  const rd=Math.min((now-last)/1000,.05);last=now;
  if(running&&!paused)update(rd);
  drawBg(paused?0:rd*(S.slow>0?.5:1));
  render();hud();
  requestAnimationFrame(loop);
}
renderScores();syncSound();
api('/api/state').then(applyState);
setInterval(()=>api('/api/state').then(applyState),5000);
requestAnimationFrame(loop);