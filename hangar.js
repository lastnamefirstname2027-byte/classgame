const tabs=[...document.querySelectorAll('nav button')];
for(const tab of tabs)tab.onclick=()=>{
  for(const b of tabs){
    b.setAttribute('aria-pressed',b===tab);
    $(b.dataset.view).hidden=b!==tab;
  }
  if(tab.dataset.view==='ranking')loadBest();
  document.querySelector('.pages').scrollTop=0;
};
$('guide').onclick=()=>$('controls').showModal();
$('tomenu').addEventListener('click',()=>tabs[0].click());
$('play').addEventListener('click',()=>{$('mix').open=false});
document.addEventListener('pointerdown',e=>{
  if(!$('mix').contains(e.target))$('mix').open=false
});
let nextPaint=0;
function garagePreview(now){
  if(now<nextPaint)return;
  nextPaint=now+33;
  const g=$('prev').getContext('2d'),[base,shade]=PAL[myCol];
  const time=$('lite').checked?0:now/1000;
  const edge='#0b1015',metal='#404d56',light='#7a898c';
  function path(points){
    g.beginPath();
    for(let i=0;i<points.length;i+=2)g.lineTo(points[i],points[i+1]);
    g.closePath();
  }
  function plate(c,points,stroke=3){
    path(points);g.fillStyle=c;g.fill();
    if(stroke){g.lineWidth=stroke;g.strokeStyle=edge;g.stroke()}
  }
  function paintPlate(c,points){
    plate(c,points);
    if(!look[0])return;
    g.save();g.clip();
    g.fillStyle=['','#20381b88','#e6faff99','#11172177','#ffaa5099'][look[0]];
    g.translate(280,200);g.rotate(-.6);
    for(let i=-10;i<12;i++){
      if(look[0]>2)g.fillRect(31*i,-300,11,600);
      else for(let j=-5;j<6;j++)g.fillRect(i*42+20*Math.cos(j),j*55+30*Math.sin(i*5+j),36,26)
    }
    g.restore()
  }
  function oval(x,y,w,h,c){
    g.beginPath();g.ellipse(x,y,w,h,0,0,Math.PI*2);g.fillStyle=c;g.fill()
  }
  function line(c,w,...pts){
    g.beginPath();for(let i=0;i<pts.length;i+=2)g.lineTo(pts[i],pts[i+1]);
    g.lineWidth=w;g.strokeStyle=c;g.stroke()
  }
  function track(x,y){
    g.save();g.translate(x,y);g.transform(1,.19,0,1,0,0);
    plate(metal,[-8,12,15,-14,68,-45,323,-45,346,-21,341,17,297,55,37,53]);
    plate(edge,[-7,11,10,-14,284,-14,307,3,298,38,277,59,26,57,3,38]);
    for(let i=0;i<22;i++){
      line(metal,8,20+i*12,51,29+i*12,51);
      line('#172126',2,27+i*12,46,27+i*12,58)
    }
    for(let i=0;i<6;i++){
      const x=25+49*i;
      for(const [s,c] of [[24,'#080e14'],[21,light],[18,metal],[12,'#212d37'],[6,light],[3,edge]])oval(x,19,s,s*1.13,c)
    }
    for(let i=0;i<4;i++)line('#22303b',6,302-i*3,i*11,342-i*2,i*11-25);
    g.restore()
  }
  g.setTransform(2,0,0,2,0,0);g.clearRect(0,0,640,390);g.lineJoin='round';
  // Rotating calibration marks and the two tread assemblies.
  g.save();g.translate(311,276);g.scale(1,.36);
  for(let i=0;i<3;i++){
    g.strokeStyle=i===1?base+'aa':'#475552';g.lineWidth=i===1?4:2;
    g.setLineDash([[2,9],[84,330],[]][i]);g.lineDashOffset=time*42;
    g.beginPath();g.arc(0,0,282-i*14,0,7);g.stroke()
  }
  g.restore();
  oval(309,279,222,55,'#070b0fbb');
  track(184,165);
  plate('#293640',[100,195,264,139,501,186,492,258,363,306,111,255]);
  track(92,216);
  paintPlate(shade,[66,173,379,226,408,256,377,280,70,216]);
  paintPlate(base,[65,174,209,109,470,143,538,201,389,255]);
  paintPlate(shade,[389,255,538,201,524,245,392,294]);
  plate('#0003',[389,255,538,201,524,245,392,294],0);
  plate(metal,[398,231,475,202,502,209,418,241]);
  for(let i=0;i<6;i++)line(edge,4,417+i*12,228-i*4.5,431+i*12,230-i*4.5);
  for(let i=0;i<5;i++){
    const x=79+i*58,y=185+i*10;
    plate(shade,[x,y,x+53,y+9,x+53,y+37,x,y+27],2);
    line('#ffffff55',2,x+2,y+2,x+50,y+10);
    for(const d of [7,45])oval(x+d,y+8+d*.17,2,2,edge)
  }
  for(let i=0;i<2;i++){
    const x=412+i*94,y=264-i*34;
    oval(x,y,13,12,edge);oval(x,y,9,8,'#ffc45b');oval(x-2,y-2,5,4,'#fff9bb')
  }
  line('#ffffffaa',3,75,173,382,228,406,250);
  // Suspended turret, range finder and cannon.
  g.save();g.translate(0,Math.sin(time*2)*2);
  oval(260,174,120,35,'#101820');
  line(edge,6,176,117,147,20);line(light,2,176,117,147,20);
  if(look[4]){
    const c=['','#f1f5fc','#ff7848','#41bee5'][look[4]];
    plate(c,[148,22,90,14+4*Math.sin(time*4),98,48,158,54],2);
    line(edge,5,104,31,146,37)
  }
  paintPlate(shade,[136,104,235,64,357,83,393,141,375,172,290,207,154,181,132,154]);
  paintPlate(base,[136,104,235,64,357,83,290,126]);
  paintPlate(base,[136,104,290,126,308,166,290,207,154,181,132,154]);
  line('#ffffff88',3,140,105,290,127,354,85);
  for(const [y,c] of [[92,edge],[87,shade],[82,base]])oval(233,y,52,17,c);
  line(edge,8,207,80,207,71,237,74,237,84);
  for(let i=0;i<4;i++)line('#0009',5,155+i*8,131+i*1.4,158+i*8,155+i*1.4);
  g.save();g.translate(241,161);g.transform(1,.16,0,.92,0,0);
  oval(0,0,33,33,'#0003');
  if(myDec)decal(g,32,myDec,'#fff');
  else{g.font='900 33px Bahnschrift,Arial';g.textAlign='center';g.fillStyle='#ffffffd9';g.fillText('01',0,12)}
  g.restore();
  g.translate(352,135);g.rotate(-.18+.065*Math.sin(time*.8));
  for(let [x,w,h,c] of [[-17,70,39,shade],[44,154,17,metal],[35,38,26,base],[76,14,22,light],[178,22,24,shade],[197,49,30,base]]){
    plate(c,[x,-h,x+w,-h,x+w,h,x,h],3);
    line('#ffffff50',4,x+3,-h*.64,x+w-3,-h*.64);
    line('#0004',h*.46,x+2,h*.68,x+w-2,h*.68)
  }
  oval(246,0,13,31,edge);oval(246,0,10,27,light);oval(247,0,8,22,'#101721');
  g.restore()
}
