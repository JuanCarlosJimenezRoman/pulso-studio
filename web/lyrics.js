// User-supplied timed lyrics. Multiple timestamps and [offset:ms] supported.
export function parseLrc(input){
 const lines=[];let offset=0;
 const offsetMatch=input.match(/\[offset\s*:\s*([+-]?\d+)\]/i);
 if(offsetMatch)offset=Number(offsetMatch[1])/1000;
 for(const raw of input.split(/\r?\n/)){
   const stamps=[...raw.matchAll(/\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g)];
   const text=raw.replace(/\[\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?\]/g,'').trim().slice(0,220);
   for(const m of stamps){
     const seconds=Number(m[1])*60+Number(m[2])+Number('0.'+(m[3]||'0'))+offset;
     if(Number(m[2])<60&&seconds<=900)lines.push({time:Math.round(Math.max(0,seconds)*1000)/1000,text});
     if(lines.length>=500)return lines.sort((a,b)=>a.time-b.time);
   }
 }
 return lines.sort((a,b)=>a.time-b.time);
}
export function activeLyric(lines,time){
 let lo=0,hi=lines.length;
 while(lo<hi){const mid=(lo+hi)>>1;if(lines[mid].time<=time)lo=mid+1;else hi=mid;}
 return lo?lines[lo-1].text:'';
}
export function timestamp(time){
 const t=Math.max(0,Math.round(time*100));
 return '['+String(Math.floor(t/6000)).padStart(2,'0')+':'+String(Math.floor(t/100)%60).padStart(2,'0')+'.'+String(t%100).padStart(2,'0')+']';
}
export function asLrc(lines){return lines.map(l=>timestamp(l.time)+' '+l.text).join('\n');}
export function markNext(input,time){
 const lines=input.split(/\r?\n/);const idx=lines.findIndex(l=>l.trim()&&!/^\s*\[/.test(l));
 if(idx<0)return null;lines[idx]=timestamp(time)+' '+lines[idx].trim();return lines.join('\n');
}
