// World-space scenery is always drawn behind the chimney, trajectory and fighters.
const ink='#211947',sun='#ffda42',snow='#fff6e2',rose='#ff5069',mint='#53f1d5';
function label(s,x,y,size,col=snow,width=600){
  const mirror=ctx.getTransform().a<0;
  if(mirror){ctx.save();ctx.scale(-1,1);x=-x}
  ctx.font='900 '+size+'px '+LEG;ctx.textAlign='center';ctx.textBaseline='middle';
  ctx.lineJoin='round';ctx.lineWidth=Math.max(2,size*.14);ctx.strokeStyle=ink;
  ctx.strokeText(s,x,y,width);ctx.fillStyle=col;ctx.fillText(s,x,y,width);
  if(mirror)ctx.restore();
}
function local(x,y,scale,fn,angle=0){
  ctx.save();ctx.translate(x,y);ctx.scale(scale,scale);ctx.rotate(angle);fn();ctx.restore();
}
function face(x,y,r,col,sleep=false){
  circ(x,y,r+2,ink);circ(x,y,r,col);
  for(const d of [-1,1]){
    const a=x+d*r*.4;
    if(sleep)stroke(ink,3,a-4,y,a+4,y);
    else ell(a,y,2.7,4,ink);
  }
  stroke(ink,2,x-3,y+r*.46,x+3,y+r*.46);
}
function crowd(x,y,n,t,mode){
  for(let i=0;i<n;i++)local(x+46*i,y+4*Math.sin(i+t*3),1,()=>{
    const asleep=mode==='sleep'&&t>i*.45;
    rrect(-22,8,44,48,12,ink);
    rrect(-20,10,40,43,11,['#424888','#446dc2','#b74f75'][i%3]);
    stroke(snow,4,-8,16,0,27,8,16);
    circ(0,32,2,sun);circ(0,40,2,sun);
    face(0,0,19,['#f8b07d','#b97351','#ffd9b0'][i%3],asleep);
    const hair=['#442441','#2c2144','#794236'][i%3];
    ell(-4,-16,17,7,hair,-.26);ell(12,-12,10,5,hair,.6);
    if(i%2===0){
      for(const d of [-1,1]){
        ctx.strokeStyle=ink;ctx.lineWidth=1.5;ctx.beginPath();ctx.arc(d*8,0,6,0,7);ctx.stroke();
      }
      stroke(ink,2,-2,0,2,0);
    }
    if(asleep)label('z',8,-30,24);
    if(mode==='snow'){circ(0,-14,16,rose);rrect(-21,-14,42,8,3,snow);circ(0,-30,6,snow)}
    if(mode==='press'){
      rrect(-20,10,42,22,5,ink);circ(0,22,10,'#84d6ed');circ(0,22,6,ink);
      if(Math.sin(t*2+i)>.95)star(12,8,8,sun);
    }
    if(mode==='hall')label('?',0,-31,24,sun);
    if(mode==='tea')cup(6,18+9*Math.sin(t*3+i),t);
  });
}
function cup(x,y,t){
  local(x,y,1,()=>{
    circ(11,0,7,snow);circ(11,0,4,ink);rrect(-11,-7,24,19,6,snow);ell(1,-7,12,4,'#a55327');steam(1,-11,t);
  });
}
function steam(x,y,t){
  for(let i=0;i<5;i++){
    const a=(i/5+t*.54)%1;
    circ(x+6*Math.sin(10*a),y-a*55,4+a*6,'rgba(255,255,255,'+(.7*(1-a))+')');
  }
}
function bird(x,y,t,kind='pigeon'){
  const duck=kind==='duck',gull=kind==='gull',col=duck?sun:gull?snow:'#8295bc';
  local(x,y,1,()=>{
    ell(0,0,24,15,col);circ(14,-15,13,col);circ(18,-18,3,ink);
    ell(29,-11,8,4,'#f88523');ell(-6,-4,18,8,duck?'#f5a619':'#485c85',.65*Math.sin(t*8));
    if(gull){rrect(21,-7,24,10,5,'#e97934');stroke('#ffc150',4,24,-8,43,-8)}
  },.14*Math.sin(t*3));
}
function ufo(x,y,t){
  local(x,y,1,()=>{
    ctx.fillStyle='#abff8f44';ctx.beginPath();ctx.moveTo(-28,8);ctx.lineTo(-110,220);ctx.lineTo(110,220);ctx.lineTo(28,8);ctx.fill();
    circ(0,-10,40,'#b0eaffaf');face(0,-16,21,'#b2ef70');ell(0,6,83,23,'#5746b8');ell(0,0,84,17,'#a1a6ff');
    for(let j=-2;j<=2;j++)circ(j*28,5,6,j===Math.floor(t*5)%5-2?snow:sun);
  },.12*Math.sin(t*4));
}
function papers(t){
  for(let i=0;i<8;i++)local((i*247+t*66)%1700-50,315+i*42+25*Math.sin(t+i),1,()=>{
    rrect(-11,-16,22,32,2,snow);for(let j=-1;j<2;j++)stroke('#8a99b9',2,-7,j*6,6,j*6);
  },i+t);
}
function ambient(id,t){
  const drift=(t*75)%1900-150;
  if(id==='city'){
    for(let i=0;i<3;i++){
      const x=(i*623+t*16)%2000-170;
      ell(x,236+i*65,118,20,'#fff4');ell(x+12,225+i*65,61,26,'#fff3');
      bird((t*115+i*60)%1800-90,405+i*29+12*Math.sin(t+i),t+i);
    }
    crowd(54,683,2,t);rrect(16,715,112,45,6,'#302451');
    for(let i=0;i<4;i++)rrect(26+i*25,725,13,23,2,Math.sin(t+i*4)>.2?sun:'#69518d');
  }else if(id==='hall'){
    papers(t);crowd(412,699,4,t,'hall');crowd(1120,705,3,t,'press');
  }else if(id==='moon'){
    papers(t*.5);if(t%16<6)ufo(190+(t%16)*205,326+40*Math.sin(t),t);
    for(let i=0;i<3;i++)face(1050+i*63,743+10*Math.sin(i+t*2),25,mint);
  }else if(id==='world'){
    crowd(370,703,4,t,'press');crowd(1130,703,3,t,'press');
    rrect(970,601,210,44,6,ink);label(Math.sin(t)>.2?'LIVE • SUMMIT':'DEBATE • 24/7',1075,624,24,mint);
  }else if(id==='chai'){
    crowd(410,705,2,t);steam(299,458,t);
    local(drift,705+2*Math.sin(10*t),1,()=>{
      rrect(-76,-45,145,75,19,'#008965');rrect(-78,-61,140,47,16,sun);
      rrect(-62,-51,77,32,7,ink);rrect(24,-51,29,32,5,'#70d9ed');circ(62,4,8,snow);
      for(const x of [-48,43]){circ(x,32,18,ink);circ(x,32,9,'#8da2bb')}
    });
    local(1700-(t*39)%1900,712,1,()=>{
      for(let i=-1;i<=1;i+=2)stroke(snow,11,30*i,4,30*i+6*Math.sin(t*5+i),40);
      ell(0,0,50,26,snow);ell(11,-6,19,15,ink);
      for(const i of [-1,1])stroke('#dca166',7,-43+i*14,-22,-43+i*21,-45);
      face(-43,-11,23,snow);ell(-46,0,17,10,'#ffb7be');
    });
  }else{
    bird(drift,355+36*Math.sin(t),t,'gull');
    for(let i=0;i<3;i++)local(440+i*329,734+7*Math.sin(i+t*6),1,()=>{
      for(const d of [-1,1]){stroke(rose,6,0,0,d*31,-13);circ(d*31,-14,10,rose)}
      face(0,0,19,'#ff7848');
    },.35*Math.sin(t*6+i));
    local(1050+140*Math.sin(t),702-80*Math.abs(Math.sin(t*2)),1,()=>{
      circ(0,0,35,snow);ell(0,0,17,35,rose);circ(0,0,9,sun);
    },t*2);
  }
}
function confetti(t,col){
  for(let i=0;i<48;i++)local((i*197+40*Math.sin(i+t*2)+100)%1600,115+(i*103+t*180)%630,1,()=>{
    rrect(0,0,8,15,3,col||[sun,mint,rose,snow][i%4]);
  },t*4+i);
}
function sign(x,y,txt,w=330,color=sun){
  rrect(x-w/2,y-26,w,52,10,ink);rrect(x-w/2+4,y-22,w-8,44,7,color);
  ctx.fillStyle=ink;ctx.textAlign='center';ctx.textBaseline='middle';ctx.font='900 27px '+LEG;ctx.fillText(txt,x,y,w-20);
}
function judge(t,bear){
  local(1120,614+9*Math.sin(t*2),1,()=>{
    const fur=bear?'#bf733e':'#e89e4d';
    for(const d of [-1,1]){
      if(bear){circ(65*d,-64,33,ink);circ(65*d,-64,30,fur)}
      else{ctx.fillStyle=fur;ctx.beginPath();ctx.moveTo(82*d,-105);ctx.lineTo(86*d,-12);ctx.lineTo(9*d,-57);ctx.fill()}
    }
    face(0,0,90,fur,!bear);ell(0,29,37,23,'#ffdc9a');ell(0,18,14,9,ink);
    if(bear){
      for(const d of [-1,1]){
        ell(d*66,112,30,39,fur,d*.28);
        circ(d*36,-4,8,ink);circ(d*38,-7,3,snow);
      }
      rrect(-45,82,90,78,16,'#29326a');
      stroke(snow,16,-24,90,0,114,24,90);
      stroke(rose,17,0,92,0,135);rrect(-13,83,26,17,5,rose);
      sign(-150,-78,'6 / 10',122);
    }
    else for(const d of [-1,1])for(let i=0;i<3;i++)stroke(ink,3,d*35,23+i*6,d*106,12+16*i);
  });
}
const CHAOS={
  pigeons(t){for(let i=0;i<14;i++)bird(340+i*71,739-10*Math.abs(Math.sin(t*4+i)),i+t)},
  disco(t){
    for(let i=0;i<5;i++)local(180+i*315,80,1,()=>{
      ctx.fillStyle=['#ff56b644','#42fcef44','#ffdb5144'][i%3];ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(-125,840);ctx.lineTo(125,840);ctx.fill();
    },Math.sin(t*3+i)*.45);
    circ(800,259,50,'#b8edff');for(let i=-2;i<=2;i++)stroke('#746ad0',4,760,259+i*14,840,259+i*14);
  },
  alien(t){ufo(800+405*Math.sin(t*1.5),315,t);sign(1150,552,'IQ SCAN • RETRY',241,mint)},
  cat(t){judge(t,false)},
  early(t){confetti(t);sign(440,502,'WE WON!  ...RIGHT?');sign(1160,502,'WE ALSO WON!')},
  meme(t){ctx.fillStyle='#bf26f02b';ctx.fillRect(0,0,W,GROUND);for(let i=0;i<4;i++)label(['WOW','SUCH AIM','VERY WIND','MUCH SKILL'][i],i%2?1130:470,350+Math.floor(i/2)*160+18*Math.sin(t+i),48,[mint,sun,rose,snow][i])},
  news(t){crowd(390,704,5,t,'press');sign(1115,600,'BREAKING • LIVE',270,rose)},
  rainbow(t){for(let i=0;i<6;i++){ctx.beginPath();ctx.strokeStyle=['#ff5677','#ffa552',sun,mint,'#5781ff','#aa61fb'][i];ctx.lineWidth=26;ctx.arc(800,760,550-i*26,Math.PI,2*Math.PI);ctx.stroke()}},
  ducks(t){for(let i=0;i<14;i++)bird(t*480-i*62-30,740+6*Math.sin(5*t+i),t+i,'duck')},
  sleep(t){crowd(340,706,8,t,'sleep');crowd(929,706,8,t,'sleep')},
  luxury(t){confetti(t,sun);for(const x of [460,1140]){rrect(x-110,388,220,343,18,sun);rrect(x-96,400,192,320,8,'#74296a');label('DELUXE',x,492,44,sun);star(x,607,51,sun)}},
  press(t){crowd(930,703,7,t,'press');for(let i=0;i<4;i++){stroke(ink,10,470,760,405+44*i,657);circ(405+i*44,655,18,i%2?rose:ink)}sign(470,578,'CONFIDENCE '+Math.min(999,Math.floor(t*520))+'%')},
  potato(t){
    rrect(944,576,300,185,20,ink);sign(1094,618,'SPUD EXCHANGE',275,mint);
    for(let i=0;i<4;i++){ell(986+59*i,698,23,34,'#d49b58',t+i);circ(985+i*59,690,4,'#7b4628')}
    for(let i=0;i<15;i++){const p=(i*.23+t*.64)%1;star(1100+Math.sin(i*11)*190*p,574-p*320,12,sun)}
  },
  parade(t){for(let i=0;i<3;i++){const x=1600-510*t+i*348;crowd(x,706,6,t*2);sign(x+114,630,['MORE SNACKS','VOTE FOR NAPS','FREE WI-FI'][i],253,mint)}},
  tea(t){rrect(379,580,230,180,9,'#99462b');for(let i=0;i<8;i++)rrect(367+32*i,564,33,49,6,i%2?rose:snow);label('CHAI',490,654,43);for(let i=0;i<3;i++)steam(450+i*42,555,t+i);crowd(949,698,6,t,'tea')},
  ribbon(t){confetti(t,'#ff9ab1');sign(800,315,'GRAND OPENING • THE CHIMNEY',512);for(let i=0;i<2;i++)rrect(346+525*i,683,383,23,5,rose);label('✂',690,680,62)},
  snow(t){confetti(t,snow);crowd(389,704,6,t,'snow');for(let i=0;i<10;i++)label('❄',972+i*33,718+15*Math.sin(i+t),33,'#c9fbff')},
  bear(t){judge(t,true)}
};
function stage(now){
  const id=st.map,evt=st.event,age=5-(eventUntil-now)/1000;
  const t=reduceMotion.matches?3:(now-started)/1000;
  ctx.save();if(view.flip){ctx.translate(W,0);ctx.scale(-1,1)}
  if(!evt)ambient(id,t);
  else if(age>=0&&age<5&&CHAOS[evt]){
    ctx.globalAlpha=Math.min(1,age*4,(5-age)*3)*.92;
    CHAOS[evt](reduceMotion.matches?2.8:age);
  }
  ctx.restore();
}

// Reactions use the intact atlas plus short-lived illustrated props.
const MOVES=[
  ['gesture','thumbs','smug','dance'],['think','wave','shrug','smile'],
  ['namaste','meditate','sip','clap'],['stone','watch','unimpressed','boss']
];
const VICTORY=['thumbs','dance','grand','boss'];
function stateFor(side,now){
  const k=st.ps[side].critter,r=reactions[side],left=deadline-now;
  if(st.phase==='over')return st.winner===side?'victory':'defeat';
  if(st.phase==='intro')return 'enter';
  if(now-hurtAt[side]<620)return 'surprise';
  if(now-throwAt[side]<460)return 'throw';
  if(st.phase==='aim'&&st.turn===side){
    if(side===me?charging:oppAim?.charging)return 'charge';
    if(left<3200)return 'panic';
  }
  if(r&&now<r.until)return r.state.startsWith('move')?MOVES[k][+r.state[4]]:r.state;
  if(st.event==='early')return 'premature';
  if(st.event==='disco')return 'dance';
  if(st.phase==='aim'&&st.turn===side&&left<6900)return 'nervous';
  if(st.phase==='aim'&&st.turn!==side&&left<7900)return 'bored';
  if(st.phase==='flight'&&st.turn===side)return k===0?'premature':'confident';
  return 'idle';
}
function glove(x,y,a,thumb=false){
  local(x,y,.86,()=>{
    circ(0,-4,27,ink);circ(0,-4,24,sun);
    rrect(-14,-13,29,30,8,ink);rrect(-11,-11,23,24,6,snow);
    if(thumb){stroke(ink,14,-6,-4,-6,-24);stroke(snow,9,-6,-4,-6,-24)}
    else for(let i=-1;i<=1;i++)rrect(i*8-3,-23+Math.abs(i)*4,7,21,4,snow);
    ell(12,2,6,10,snow,-.5);
  },a);
}
function shades(y){
  for(const d of [-1,1]){
    rrect(d*15-14,y,28,15,6,'#111329');stroke('#86cbea',2,d*15-7,y+8,d*15-2,y+3);
  }
  stroke(ink,4,-30,y+1,30,y+1);
}
function actor(k,state,now,side){
  const calm=reduceMotion.matches,t=calm?1.2:now/1000,beat=Math.sin(t*CAST[k].tempo+side);
  const win=state==='victory',enter=state==='enter';
  let move=win?VICTORY[k]:enter?['gesture','wave','namaste','boss'][k]:
    state==='taunt'?['smug','shrug','sip','unimpressed'][k]:state==='premature'?VICTORY[k]:state;
  let tilt=[.018,.049,.013,.005][k]*beat,y=-Math.abs(beat)*CAST[k].bounce,x=0,zoom=1;
  if(enter){
    const p=Math.min(1,Math.max(0,(now-started)/950));
    x=[-140,-100,0,-60][k]*(1-p)**2;
    y-=[26,58,95,0][k]*(k===2?(1-p)**2:Math.sin(p*Math.PI));
    tilt+=[-.17,.3,0,-.06][k]*(1-p);
  }
  if(move==='charge')tilt=-.115;
  if(move==='throw')tilt=.24*Math.sin(Math.PI*(now-throwAt[side])/460);
  if(move==='surprise'){const f=1-(now-hurtAt[side])/620;tilt=-[.3,.18,.12,.06][k]*f;y-=22*Math.sin(f*Math.PI)}
  if(move==='defeat'){tilt=[-.28,.22,.09,-.09][k];y+=4}
  if(move==='dance'||move==='laugh'){tilt=.11*Math.sin(t*9);y-=Math.abs(Math.sin(t*7))*(move==='dance'?21:8)}
  if(move==='watch'||move==='think'||move==='facepalm')tilt=.12;
  if(move==='confused'||move==='shrug')tilt=.15*Math.sin(t*4);
  if(move==='namaste')tilt=.15*Math.abs(Math.sin(t*2));
  if(move==='meditate'||move==='grand')y-=13+7*beat;
  if(move==='panic'||move==='nervous')x+=Math.sin(t*42)*(move==='panic'?4:1.8);
  if(move==='confident'||move==='smug'||win)zoom=1.04;
  if(calm){x=y=tilt=0;zoom=1}
  // Blend the body transform on state changes, leaving hitboxes and aim fixed.
  const prev=motion[side];
  if(prev&&!calm&&prev.time!==now){
    const mix=Math.exp(-(now-prev.time)/46);
    x+=(prev.x-x)*mix;y+=(prev.y-y)*mix;tilt+=(prev.tilt-tilt)*mix;zoom+=(prev.zoom-zoom)*mix;
  }
  if(prev?.time!==now)motion[side]={time:now,x,y,tilt,zoom};
  local(x,y,zoom,()=>{
    if(win||move==='grand'){
      for(let j=0;j<8;j++){const a=j*Math.PI/4+t*.6;star(90*Math.cos(a),-90+82*Math.sin(a),8,sun)}
    }
    if(k===2&&(win||move==='meditate'||move==='namaste')){
      for(let i=0;i<10;i++)ell(79*Math.sin(i*23+t),-185+((t*64+i*33)%171),6,3,'#ff90c3',t+i);
      stroke(mint,7,-25,-86,-60,-60,-84,-65+10*beat);
    }
    ctx.save();if(k===1||k===2)ctx.scale(-1,1);
    fighter(ctx,k,166);ctx.restore();
    if(move==='gesture'||move==='thumbs'||move==='grand'||move==='shrug'){
      for(const d of [-1,1])glove(d*(73+5*beat),-117-10*beat,d*.36,move==='thumbs');
    }
    if(move==='wave')glove(70,-128,beat*.7);
    if(move==='namaste'||move==='clap'||(win&&k===3)){
      const gap=move==='namaste'?8:9+14*Math.abs(Math.sin(t*4));
      for(const d of [-1,1])glove(d*gap,-72,-d*.24);
    }
    if(move==='sip')cup(25,-90+10*Math.sin(t*3),t);
    if(move==='smug'||move==='boss')shades(-137+(move==='boss'?3:0));
    if(move==='stone'||move==='unimpressed'||(move==='surprise'&&k===3))stroke(ink,4,-21,-136,-9,-139-3*beat);
    if(move==='watch'||(move==='bored'&&k===3)){
      circ(44,-85,18,ink);circ(44,-85,15,snow);stroke(ink,3,44,-95,44,-85,51,-81);
    }
    if(move==='think')glove(18,-84,.35);
    if(move==='facepalm')glove(38,-128,-.8);
    if(move==='confused'||move==='think'||move==='shrug')label('?',48,-165+6*beat,40,sun);
    if(move==='panic'||move==='nervous'||move==='defeat'){
      for(let i=0;i<3;i++)ell(-37-i*6,-130+((t*82+i*17)%48),4,7,'#55eaff',-.36);
    }
    if(move==='surprise'||move==='panic')label(['!!','?!','!','…'][k],47,-158,36,sun);
    if(move==='bored')label('Zzz',37,-177+4*beat,24,snow);
    if(move==='laugh'||move==='smile')label(move==='smile'?'★':'HA!',51,-157+6*beat,29,sun);
    if(k===0&&(move==='gesture'||move==='charge'))for(let i=0;i<3;i++)stroke(sun,3,-23,-157+i*5,-52-7*beat,-165+i*5);
    if(k===3&&(enter||move==='confident'))for(const d of [-1,1])star(d*22,-91+beat*9,6,snow);
    if(move==='defeat')for(let i=0;i<3;i++)star(45*Math.cos(t*3+i*2.1),-174+7*Math.sin(t*3+i*2.1),8,sun);
  },tilt);
}
function nearFlight(x,y,rx,ry){
  return flights.some(f=>f.pos&&Math.abs(x-f.pos[0])<rx&&Math.abs(y-f.pos[1])<ry&&!f.done);
}
function broadcast(now,u){
  const intro=st.phase==='intro',age=5-(eventUntil-now)/1000;
  const mid=CW/2,top=CW<650?131:Math.max(88,95*u);
  if(intro){
    const progress=reduceMotion.matches?1:Math.min(1,(now-started)/450);
    const size=Math.min(CW/12,55),y=CH*.34;
    rrect(0,y-size,CW,size*2,0,'#19153ee6');
    for(const side of [me,1-me]){
      const d=side===me?-1:1;
      label(st.ps[side].name,mid+d*CW*(.25+.4*(1-progress)),y,size*.74,snow,CW*.33);
    }
    label('VS',mid,y,size*1.2,sun);
    label(MAPS[st.map].name,mid,y+size*1.65,size*.62,snow,CW*.89);
    return;
  }
  if(st.phase==='over'||charging)return;
  const event=st.event&&age<2.3,news=st.event==='news'&&age>=2.3?'Committee votes to postpone common sense.':
    !st.event&&headline&&now-headline.t<3400?headline.text:null;
  if(!event&&!news)return;
  const elapsed=event?age:st.event?age-2.3:(now-headline.t)/1000;
  const p=reduceMotion.matches?1:Math.max(0,Math.min(1,elapsed*5));
  const w=Math.min(CW-(CW<650?22:230),530),y=top+12-12*(1-p);
  if(nearFlight(mid,y+17,w/2+12,32))return;
  ctx.save();ctx.globalAlpha=p;
  rrect(mid-w/2,y,w,34,10,ink);
  rrect(mid-w/2,y,88,34,10,event?'#fc9132':'#df2456');
  label(event?'CHAOS':'RUMBLE TV',mid-w/2+44,y+17,15);
  label(event?EVENTS[st.event]:news,mid+44,y+17,17,event?sun:snow,w-106);
  ctx.restore();
}
function podium(now){
  const saved=ctx;
  ctx=$('podium').getContext('2d');
  ctx.setTransform(1,0,0,1,0,0);ctx.clearRect(0,0,440,440);
  ctx.translate(220,417);ctx.scale(1.85,1.85);
  ell(0,0,65,8,'#141238');actor(st.ps[st.winner].critter,'victory',now,st.winner);
  ctx=saved;
}
