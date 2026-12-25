import {PARTICLES} from './particles.js';
import {activeLyric} from './lyrics.js';
export const ZERO={energy:0,bass:0,beat:0,bands:Array(32).fill(0),wave:Array(40).fill(0)};
export function featureAt(features,t){
  if(!features?.energy?.length)return ZERO;
  const i=Math.min(features.energy.length-1,Math.max(0,Math.floor(t*features.fps)));
  return {energy:features.energy[i],bass:features.bass[i],beat:features.beat[i],bands:features.bands[i],wave:features.wave[i]};
}
const clamp=(v,min=0,max=1)=>Math.max(min,Math.min(max,v));
const color=(hex,a=1)=>`rgba(${parseInt(hex.slice(1,3),16)},${parseInt(hex.slice(3,5),16)},${parseInt(hex.slice(5,7),16)},${a})`;
function rounded(ctx,x,y,w,h,r,c){if(w<=0||h<=0)return;ctx.fillStyle=c;ctx.beginPath();ctx.roundRect(x,y,w,h,Math.min(r,h/2,w/2));ctx.fill();}
function cover(ctx,img,x,y,w,h,zoom=1){
  const ratio=Math.max(w/img.width,h/img.height)*zoom,cw=w/ratio,ch=h/ratio;
  ctx.drawImage(img,(img.width-cw)/2,(img.height-ch)/2,cw,ch,x,y,w,h);
}
function fitText(ctx,text,x,y,width,size,bold,color){
  const min=size*.68;
  ctx.font=`${bold?'700':'400'} ${size}px Inter, sans-serif`;
  while(ctx.measureText(text).width>width&&size>min){size--;ctx.font=`${bold?'700':'400'} ${size}px Inter,sans-serif`;}
  if(ctx.measureText(text).width>width){while(text&&ctx.measureText(text+'…').width>width)text=text.slice(0,-1);text+='…';}
  ctx.fillStyle=color;ctx.textBaseline='top';ctx.fillText(text,x,y);
}
export function render(ctx,img,preset,s,t,feat,fraction,absoluteTime=0,coverImg=null) {
  const w=720,h=1280;ctx.clearRect(0,0,w,h);
  if(!img?.naturalWidth){ctx.fillStyle='#15151e';ctx.fillRect(0,0,w,h);return;}
  const strength=s.sensitivity,bass=clamp(feat.bass*strength),beat=clamp(feat.beat*strength),m=s.motion/100;
  const zoom=1+.045*m*(.5-.5*Math.cos(t*.45))+.025*m*bass;
  cover(ctx,img,0,0,w,h,zoom);
  if(s.grade){ctx.fillStyle=color(preset.tint,19/255);ctx.fillRect(0,0,w,h);}
  const col=s.accent;
  if(s.particles){
    for(const [x,y,v,r,p] of PARTICLES){
      const typ=preset.particle;
      const xx=(((x+t*(typ==='rain'?-.016:(.012+.013*v))+.018*Math.sin(t*.52+p*6.28))%1.12+1.12)%1.12-.06)*w;
      const yy=(((y+t*(.012+.025*v)*(typ==='rain'?4:1)+.012*Math.sin(t*.6+r*6.28))%1.1+1.1)%1.1-.05)*h;
      if(yy>h*.87)continue;
      const rr=(1.4+3.2*r)*(1+.5*beat),alpha=(65+100*p)*(.8+.2*beat)/255;
      ctx.fillStyle=color(col,alpha);ctx.strokeStyle=color(col,alpha);
      if(typ==='rain'){ctx.beginPath();ctx.moveTo(xx,yy);ctx.lineTo(xx-8,yy+30+30*r);ctx.lineWidth=1.2;ctx.stroke();}
      else if(typ==='petals'){ctx.beginPath();ctx.ellipse(xx,yy,rr*2,rr*.65,t*(.6+v)+p*Math.PI*2,0,Math.PI*2);ctx.fill();}
      else {ctx.fillStyle=color(col,12/255);ctx.beginPath();ctx.arc(xx,yy,rr*2,0,Math.PI*2);ctx.fill();ctx.fillStyle=color(col,alpha);ctx.beginPath();ctx.arc(xx,yy,rr,0,Math.PI*2);ctx.fill();}
    }
  }
  // Smooth scrim; same placement used by the deterministic MP4 render.
  const g=ctx.createLinearGradient(0,h*.52,0,h);
  g.addColorStop(0,'rgba(4,7,14,0)');g.addColorStop(.5,'rgba(4,7,14,.33)');g.addColorStop(1,'rgba(4,7,14,.81)');ctx.fillStyle=g;ctx.fillRect(0,h*.52,w,h*.48);
  if(s.title_card){
    const x=60,y=932;
    ctx.save();ctx.beginPath();ctx.roundRect(x,y,74,74,12);ctx.clip();
    cover(ctx,coverImg?.naturalWidth?coverImg:img,x,y,74,74);ctx.restore();
    ctx.beginPath();ctx.roundRect(x,y,74,74,12);ctx.strokeStyle='rgba(255,255,255,.24)';ctx.lineWidth=1;ctx.stroke();
    fitText(ctx,s.title.trim()||'Mi canción',x+93,y+3,485,34,true,'#fbf7ff');
    if(s.artist.trim())fitText(ctx,s.artist.trim(),x+93,y+47,480,20,false,'#e1deed');
  }
  ctx.strokeStyle=color(col,.9);ctx.fillStyle=color(col,.9);
  if(s.visualizer==='bars'){
    const x0=60,x1=660,y=1118,step=(x1-x0)/feat.bands.length;
    feat.bands.forEach((v,i)=>{const height=3+82*clamp(v*strength);rounded(ctx,x0+i*step,y-height,step*.57,height,2,color(col,.9));});
  }else if(s.visualizer==='wave'){
    ctx.beginPath();ctx.lineWidth=2.7;ctx.lineJoin='round';ctx.lineCap='round';
    feat.wave.forEach((v,i)=>{const x=60+i*600/(feat.wave.length-1),y=1078-43*clamp(v*strength,-1,1);i?ctx.lineTo(x,y):ctx.moveTo(x,y);});ctx.stroke();
  }else if(s.visualizer==='ring'){
    const x=360,y=715,r=105+13*bass;
    ctx.strokeStyle=color(col,.35);ctx.lineWidth=2;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.stroke();
    const vals=[...feat.bands,...feat.bands];ctx.strokeStyle=color(col,.9);ctx.lineWidth=3;ctx.lineCap='round';
    vals.forEach((v,i)=>{const a=-Math.PI/2+Math.PI*2*i/vals.length,reach=r+4+55*clamp(v*strength);ctx.beginPath();ctx.moveTo(x+r*Math.cos(a),y+r*Math.sin(a));ctx.lineTo(x+reach*Math.cos(a),y+reach*Math.sin(a));ctx.stroke();});
  }
  if(s.show_lyrics&&s.lyrics?.length){
    const lyric=activeLyric(s.lyrics,absoluteTime);
    if(lyric){
      let size=28,lines=[];
      const wrap=()=>{
        ctx.font=`700 ${size}px Inter,sans-serif`;
        let curr='';const out=[];
        for(let word of lyric.split(/\s+/)){
          const candidate=(curr+' '+word).trim();
          if(ctx.measureText(candidate).width<=590){curr=candidate;continue;}
          if(curr)out.push(curr);curr='';
          while(word&&ctx.measureText(word).width>590){let end=1;while(end<word.length&&ctx.measureText(word.slice(0,end+1)).width<=590)end++;out.push(word.slice(0,end));word=word.slice(end);}
          curr=word;
        }
        if(curr)out.push(curr);return out;
      };
      lines=wrap();while(lines.length>2&&size>18){size--;lines=wrap();}lines=lines.slice(0,3);
      const step=size+5,top=820+Math.max(0,(105-lines.length*step)/2);
      rounded(ctx,42,top-5,636,Math.min(105,lines.length*step+10),10,'rgba(4,6,13,.63)');
      ctx.fillStyle='#fff';ctx.textBaseline='top';ctx.textAlign='center';lines.forEach((line,i)=>ctx.fillText(line,360,top+i*step));ctx.textAlign='left';
    }
  }
  if(s.progress){const end=60+600*clamp(fraction);rounded(ctx,60,1150,600,4,2,'rgba(255,255,255,.25)');rounded(ctx,60,1150,end-60,4,2,color(col,.94));ctx.fillStyle=col;ctx.beginPath();ctx.arc(end,1152,4,0,Math.PI*2);ctx.fill();}
}
