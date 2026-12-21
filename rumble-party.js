// Cosmetic IDs correspond to the server's validated character and reaction slots.
const CAST = [
  {title:'CEO of Confidence', bio:'Declares victory during the coin toss.', stats:[100,18,89],
   moves:['Big Gesture','Tremendous Thumbs-Up','Smug Face','Victory Dance'],
   lines:['Nobody does rooftops better.','Tremendous. Absolutely tremendous.','I meant to do that.',"We're winning, probably.","Many people are saying I'm amazing.",'Best rooftop in history.'],
   events:['luxury','press'], tempo:5, bounce:3},
  {title:'The Unpredictable Optimist', bio:'Has a plan. Just needs to remember it.', stats:[76,21,99],
   moves:['Deep Thinking','Friendly Wave','Confused Shrug','Big Smile'],
   lines:['Khatam? Abhi toh shuru hua hai.','Trust the process.','Wait, let me explain.','Aapko samajh nahi aaya.','Interesting development.','Everything is under control. Maybe.'],
   events:['potato','parade'], tempo:3, bounce:2},
  {title:'The Grand Showman', bio:'Cuts a ribbon before every throw.', stats:[94,63,72],
   moves:['Namaste','Meditation','Chai Time','Slow Clap'],
   lines:['Mitron, interesting situation hai.','Chai pe discuss karte hain.','Masterstroke loading...','Patience, my friend.','Yeh toh trailer tha.','Abhi picture baaki hai.'],
   events:['tea','ribbon'], tempo:2, bounce:1},
  {title:'Final Boss of Seriousness', bio:'Smiled once. The minutes are classified.', stats:[91,100,38],
   moves:['Stone Face','Check Time','Unimpressed','Boss Mode'],
   lines:['Interesting.','Calculated.','I am not impressed.','Is that all?','This meeting could have been an email.','My patience is limited.'],
   events:['snow','bear'], tempo:1.5, bounce:.5}
];
const EVENTS = {
  pigeons:'Pigeon Parliament',disco:'Disco Rooftop',alien:'Alien Inspection',cat:'Cat Supervisor',
  early:'Premature Celebration',meme:'Meme Dimension',news:'Breaking News',rainbow:'Rainbow World',
  ducks:'Duck Convention',sleep:'Bored Audience',luxury:'Luxury Renovation',press:'Tremendous Press Conference',
  potato:'Potato Economics',parade:'Unexpected Yatra',tea:'National Chai Break',ribbon:'Grand Inauguration',
  snow:'Siberian Holiday',bear:'Unexpected Bear Summit'
};
const MAPS = {
  city:{name:'Classic Rooftop',tag:'The pigeons have front-row seats.',src:'city',color:'#6050bb'},
  hall:{name:'Parliament of Chaos',tag:'Order! Who threw the sink?',src:'venues',cell:0,color:'#914133'},
  chai:{name:'Chai Pe Charcha',tag:'Strong tea. Weak arguments.',src:'chai',color:'#bb5536'},
  moon:{name:'Intergalactic Summit',tag:'Same gravity. Fewer witnesses.',src:'venues',cell:1,color:'#353871'},
  world:{name:'World Summit',tag:'Six translators. Zero agreement.',src:'venues',cell:2,color:'#2267a9'},
  beach:{name:'Emergency Vacation',tag:'Out of office. Still throwing.',src:'venues',cell:3,color:'#088eae'},
  random:{name:'Random Map',tag:'Let the committee decide.',color:'#763ada'}
};
const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)');
const scenes={};
let vote='city',remap=null;
try{const id=localStorage.getItem('rumbleMap');if(Object.hasOwn(MAPS,id))vote=id}catch{}
function scenery(g,id,w,h){
  const {src,cell,color}=MAPS[id],img=scenes[src];
  if(img?.naturalWidth){
    const sw=img.naturalWidth/(cell==null?1:2)-4,sh=img.naturalHeight/(cell==null?1:2)-4;
    const scale=Math.max(w/sw,h/sh),x=(cell%2||0)*(sw+4)+2,y=(cell>=2?sh+4:0)+2;
    g.drawImage(img,x+(sw-w/scale)/2,y+(sh-h/scale)/2,w/scale,h/scale,0,0,w,h);
    return;
  }
  const grad=g.createLinearGradient(0,0,w*.3,h);
  grad.addColorStop(0,color);grad.addColorStop(1,id==='random'?'#ea57ad':'#ffbb82');
  g.fillStyle=grad;g.fillRect(0,0,w,h);
  g.fillStyle='#fff9';g.beginPath();g.arc(w*.72,h*.35,h*.12,0,7);g.fill();
  for(let i=0;i<18;i++){
    g.fillStyle='#29246066';g.fillRect(w*i/18,h*(.55+.25*Math.cos(i*7.6)),w/19,h);
  }
  if(id==='random'){g.fillStyle='white';g.font='italic 900 '+h*.76+'px Arial';g.fillText('?',w*.32,h*.79)}
}
function previewMaps(){
  document.querySelectorAll('[data-map] canvas').forEach(c=>scenery(c.getContext('2d'),c.parentElement.dataset.map,c.width,c.height));
}
function selectMap(id){
  vote=id;
  try{localStorage.setItem('rumbleMap',id)}catch{}
  $('mapTag').textContent=MAPS[id].name+'  ·  '+MAPS[id].tag;
  for(const b of $('maps').children)b.setAttribute('aria-pressed',b.dataset.map===id);
}
function setupMaps(){
  for(const [id,m] of Object.entries(MAPS)){
    const b=document.createElement('button');
    b.dataset.map=id;b.title=m.tag;b.onclick=()=>selectMap(id);
    b.innerHTML='<canvas width="300" height="155"></canvas>'+m.name;
    $('maps').append(b);
    $('remap').add(new Option(m.name,id));
  }
  $('remap').onchange=()=>{remap=$('remap').value||null};
  for(const key of ['city','chai','venues']){
    const img=scenes[key]=new Image();
    img.onload=previewMaps;img.src='/rumble-'+key+'.png';
  }
  selectMap(vote);previewMaps();
}
function profile(k){
  const c=CAST[k];
  $('signature').textContent='“'+c.lines[0]+'”';
  $('bio').innerHTML='<b>'+c.bio+'</b><div class="stats">'+c.stats.map((n,i)=>
    '<label>'+['Confidence','Seriousness','Chaos'][i]+' <meter value="'+n+'" max="100"></meter> '+n+'</label>').join('')+
    '</div><strong>Emotes</strong> '+c.moves.join(' · ')+'<br><strong>Exclusive events</strong> '+
    c.events.map(id=>EVENTS[id]).join(' · ')+'<br><small>Fictional parody · All stats are just for laughs.</small>';
}
let motion=[null,null],reactions=[],eventUntil=0,started=0,finished=0,headline=null,lastNews=-Infinity,nextReact=0;
function resetParty(now){
  started=now;finished=eventUntil=nextReact=0;lastNews=-Infinity;headline=null;
  flights=[];parts=[];pops=[];bubbles=[];ghosts=[null,null];reactions=[null,null];
  throwAt=[-Infinity,-Infinity];hurtAt=[-Infinity,-Infinity];oppAim=banner=lastPower=null;
  shake=0;aim=45;charging=false;sel.clear();keys={};lastTurnKey=lastAimSent=leftMsg='';
  remap=null;$('remap').value='';$('remap').disabled=false;
  $('reactions').hidden=true;$('react').setAttribute('aria-expanded','false');
  $('announce').textContent='';
  motion=[null,null];
  $('arena').style.animation='none';
  $('arena').getBoundingClientRect();
  $('arena').style.animation='';
  buildReactions();
}
function buildReactions(){
  const c=CAST[st.ps[me].critter];
  $('reactions').replaceChildren();
  for(const [type,choices] of [['emote',c.moves],['taunt',c.lines]]){
    choices.forEach((line,i)=>{
      const b=document.createElement('button');b.textContent=line;
      if(type==='emote')b.title='Shift + '+(i+1);
      b.onclick=()=>react(type,i);
      $('reactions').append(b);
    });
  }
}
function react(type,i){
  if(!st||!['aim','flight'].includes(st.phase)||performance.now()<nextReact)return;
  send({t:type,i});closeReactions();
}
function closeReactions(){
  $('reactions').hidden=true;$('react').setAttribute('aria-expanded','false');
}
function toggleReactions(){
  if(charging||performance.now()<nextReact||!st||!['aim','flight'].includes(st.phase))return;
  $('reactions').hidden=!$('reactions').hidden;
  $('react').setAttribute('aria-expanded',!$('reactions').hidden);
}
function pose(side,state,now,ms=1450){
  reactions[side]={state,t:now,until:now+ms};
}
function receivedReaction(m,now){
  const c=CAST[st.ps[m.side].critter],move=m.t==='emote';
  const text=(move?c.moves:c.lines)[m.i];
  if(!text)return;
  if(m.side===me)nextReact=now+2600;
  pose(m.side,move?'move'+m.i:'taunt',now,2200);
  bubbles=bubbles.filter(b=>b.side!==m.side);
  bubbles.push({side:m.side,text,t:now});
  $('announce').textContent=st.ps[m.side].name+' · '+text;
}
function report(text,now){
  if(now-lastNews<11500||st.event||st.phase==='over')return;
  lastNews=now;headline={text,t:now};
}
function comment(f,now){
  const h=f.hit;
  if(h.blocked)report('Local umbrella saves entire administration.',now);
  else if(h.kind==='head')report('Diplomacy has left the chat.',now);
  else if(h.kind==='body')report(h.junk===4?'Emergency committee investigates rubber duck.':'Peace talks have failed successfully.',now);
  else if(h.kind==='brick'){
    pose(f.side,'confused',now);
    report('Chimney requests diplomatic immunity.',now);
  }else{
    pose(f.side,'facepalm',now);pose(1-f.side,'laugh',now);
    report(h.kind==='gone'?'The atmosphere has filed a complaint.':'Experts confirm excessive confidence.',now);
  }
}
function results(){
  const w=st.ps[st.winner],k=w.critter;
  $('ovt').textContent=w.name+' wins!';
  $('ovs').textContent=leftMsg||['A tremendous majority of one.','The process has been trusted.','The victory ribbon is officially open.','The committee notes a slight smile.'][k];
  $('tally').replaceChildren();
  for(const p of st.ps){
    const s=p.stats;
    const award=s.timeouts?'Professional Procrastinator':s.blocks?'Plot Armor':s.bonks?'Minister of Bonks':
      s.bricks?'Certified Civil Engineer':s.reactions?'Supreme Meme Lord':s.hits?'Diplomatic Disaster':s.throws?'Minister of Airspace':'Observer';
    const row=document.createElement('div');
    const title=document.createElement('b');title.textContent=p.name+' · '+award;
    const counts=(...names)=>names.map(name=>s[name]+' '+(s[name]===1?name.slice(0,-1):name)).join(' · ');
    row.append(title,document.createElement('br'),counts('throws','hits','bonks','bricks'),
      document.createElement('br'),counts('blocks','timeouts','reactions'));
    $('tally').append(row);
  }
  $('remap').options[0].textContent='Current · '+MAPS[st.map].name;
}
