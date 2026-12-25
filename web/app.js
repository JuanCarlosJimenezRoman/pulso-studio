import {render, featureAt, ZERO} from './renderer.js';
import {parseLrc, asLrc, markNext} from './lyrics.js';
const $=id=>document.getElementById(id);
const state={presets:[],style:'anime',audio:null,image:null,img:null,features:null,start:0,duration:18,visualizer:'bars',sensitivity:1,motion:45,accent:'#f5abbd',particles:true,grade:true,title_card:true,progress:true,title:'',artist:'',width:1080,fps:30,job:null,batch:null,cover:null,coverImg:null,lyrics:[],show_lyrics:true,encoder:'auto',loadingAudio:false,loadingArtwork:false,loadingCover:false,projectBusy:false,aiBusy:false};
const audio=$('audioPlayer'),canvas=$('previewCanvas'),ctx=canvas.getContext('2d',{alpha:false}),timeline=$('timeline'),tctx=timeline.getContext('2d');
const toNum=x=>Number(x);
const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
let toastTimer,artVersion=0,coverVersion=0,pollTimer=null,exporting=false,activeBatchJobs=[];
const fmt=(t,decimal=true)=>{t=Math.max(0,t||0);const min=Math.floor(t/60),sec=Math.floor(t%60);return String(min).padStart(2,'0')+':'+String(sec).padStart(2,'0')+(decimal?'.'+Math.floor((t%1)*10):'');};
function toast(text){$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,4500);}
function status(id,text,kind='') {const e=$(id);e.hidden=!text;e.textContent=text;e.className='media-status '+kind;}
async function api(path,options={}){const res=await fetch(path,options);if(!res.ok){let message;try{const j=await res.json();message=typeof j.detail==='string'?j.detail:JSON.stringify(j.detail);}catch{}throw new Error(message||'Error de conexión ('+res.status+')');}return res.json();}
async function upload(path,file){const data=new FormData();data.append('file',file);return api(path,{method:'POST',body:data});}
function currentPreset(){return state.presets.find(p=>p.id===state.style);}
function setExportEnabled(){
  const busy=state.loadingAudio||state.loadingArtwork||state.loadingCover||state.projectBusy||state.aiBusy||exporting;
  const disabled=!state.audio||!state.img||busy||state.duration<1||!healthOk;
  $('exportButton').disabled=disabled;$('batchButton').disabled=disabled;$('saveProject').disabled=disabled;
  $('openProject').disabled=busy;
}
function settingsPayload(){
  const {style,title,artist,accent,visualizer,sensitivity,motion,particles,title_card,progress,grade,start,duration,width,fps,lyrics,show_lyrics,encoder}=state;
  return {audio_id:state.audio?.id,image_id:state.image?.id||null,cover_id:state.cover?.id||null,style,title,artist,accent,visualizer,sensitivity,motion,particles,title_card,progress,grade,start,duration,width,fps,lyrics,show_lyrics,encoder};
}
function audioDescription(data){
  const tempo=data.features.tempo;
  return 'Duración: '+fmt(data.features.duration,false)+(tempo?' · ≈ '+tempo.bpm+' BPM':' · BPM no determinado');
}
let healthOk=false;
async function init(){
  try{
    const [health,presets]=await Promise.all([api('/api/health'),api('/api/presets')]);healthOk=health.ffmpeg;
    $('healthText').textContent=healthOk?'Procesamiento local':'FFmpeg no encontrado';
    if(!healthOk)toast('Instala FFmpeg para analizar y exportar audio.');
    state.presets=presets; buildStyles(); await setStyle('anime');
    api('/api/encoders').then(d=>{$('encoderHint').textContent=d.nvidia?'NVIDIA NVENC disponible.':'NVENC no disponible; la exportación usará CPU.';}).catch(()=>{$('encoderHint').textContent='Se verificará el codificador al exportar.';});
    document.fonts.ready.then(()=>drawFrame(performance.now()));
  }catch(e){toast('No se pudo iniciar: '+e.message);}
}
function buildStyles(){
  const box=$('styleGrid');box.replaceChildren();
  for(const p of state.presets){
    const btn=document.createElement('button');btn.className='style-button';btn.type='button';btn.dataset.style=p.id;
    btn.setAttribute('aria-pressed','false');
    const img=document.createElement('img');img.src=p.url;img.alt='';img.loading='eager';
    const title=document.createElement('span');title.textContent=p.name;btn.append(img,title);btn.onclick=()=>setStyle(p.id);box.append(btn);
  }
}
async function setStyle(id){
  state.style=id;const p=currentPreset();if(!p)return;
  state.accent=p.accent;$('accent').value=p.accent;
  document.querySelectorAll('.style-button').forEach(b=>{let selected=b.dataset.style===id;b.classList.toggle('selected',selected);b.setAttribute('aria-pressed',String(selected));});
  $('styleHint').textContent=state.image?'Tu imagen se conserva; el estilo cambia el color y las partículas.':'Selecciona un fondo original o sube tu propia imagen.';
  if(!state.image)await loadArtwork(p.url);
}
async function loadArtwork(url){
  const version=++artVersion;state.loadingArtwork=true;setExportEnabled();$('artLoading').hidden=false;$('artLoading').textContent='Cargando fondo…';
  const img=new Image();img.src=url;
  try{await img.decode();if(version!==artVersion)return;state.img=img;$('artLoading').hidden=true;state.loadingArtwork=false;setExportEnabled();}
  catch{if(version===artVersion){state.img=null;state.loadingArtwork=false;$('artLoading').textContent='No se pudo cargar el fondo.';toast('No se pudo cargar la imagen.');setExportEnabled();}}
}
async function loadAudio(file){
  if(!file||state.loadingAudio||state.projectBusy||exporting)return;
  if(file.size>150*1024*1024){toast('El audio supera 150 MB.');return;}
  const prev=state.audio;state.loadingAudio=true;audio.pause();$('audioLabel').textContent='Analizando canción…';status('audioStatus','Extrayendo frecuencias y forma de onda…');setExportEnabled();
  try{
    const data=await upload('/api/audio',file);state.audio=data;state.features=data.features;
    audio.src=data.url;audio.load();
    state.start=0;state.duration=Math.min(18,Math.floor(data.features.duration*100)/100);
    $('audioLabel').textContent=data.name;$('audioDetail').textContent=audioDescription(data);
    if(!$('titleInput').value.trim()||$('titleInput').value===prev?.name.replace(/\.[^.]+$/,'')){
      state.title=data.name.replace(/\.[^.]+$/,'').slice(0,120);$('titleInput').value=state.title;
    }
    status('audioStatus','Audio analizado. Visualizador listo.','ok');syncClip();updateControls();
  }catch(e){status('audioStatus',e.message,'error');$('audioLabel').textContent=prev?.name||'Cargar canción';}
  finally{state.loadingAudio=false;setExportEnabled();$('audioInput').value='';}
}
async function loadImage(file){
  if(!file||exporting||state.projectBusy||state.aiBusy)return;
  if(file.size>24*1024*1024){toast('La imagen supera 24 MB.');return;}
  state.loadingArtwork=true;setExportEnabled();status('imageStatus','Importando imagen…');$('imageLabel').textContent='Cargando…';
  try{const data=await upload('/api/image',file);state.image=data;await loadArtwork(data.url);$('imageLabel').textContent=data.name;$('removeImage').hidden=false;status('imageStatus','Imagen lista.','ok');$('styleHint').textContent='Tu imagen se conserva; el estilo cambia el color y las partículas.';}
  catch(e){status('imageStatus',e.message,'error');$('imageLabel').textContent=state.image?.name||'Subir imagen';}
  finally{state.loadingArtwork=false;setExportEnabled();$('imageInput').value='';}
}
function wireDrop(inputId,dropId,fn){
  const input=$(inputId),drop=$(dropId);input.addEventListener('change',()=>fn(input.files[0]));
  ['dragenter','dragover'].forEach(type=>drop.addEventListener(type,e=>{e.preventDefault();drop.classList.add('drag');}));
  ['dragleave','drop'].forEach(type=>drop.addEventListener(type,e=>{e.preventDefault();drop.classList.remove('drag');}));
  drop.addEventListener('drop',e=>fn(e.dataTransfer.files[0]));
  drop.tabIndex=0;drop.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();input.click();}});
}
wireDrop('audioInput','audioDrop',loadAudio);wireDrop('imageInput','imageDrop',loadImage);
async function useCover(data){
  const version=++coverVersion;state.loadingCover=true;setExportEnabled();
  const img=new Image();img.src=data.url;
  try{await img.decode();if(version!==coverVersion)return;state.cover=data;state.coverImg=img;$('coverLabel').textContent=data.name;$('removeCover').hidden=false;status('coverStatus','Portada lista.','ok');}
  finally{if(version===coverVersion){state.loadingCover=false;setExportEnabled();}}
}
async function loadCover(file){
  if(!file||exporting||state.projectBusy)return;
  if(file.size>24*1024*1024){toast('La portada supera 24 MB.');return;}
  state.loadingCover=true;setExportEnabled();status('coverStatus','Importando portada…');
  try{await useCover(await upload('/api/image',file));}catch(e){status('coverStatus',e.message,'error');}
  finally{state.loadingCover=false;setExportEnabled();$('coverInput').value='';}
}
wireDrop('coverInput','coverDrop',loadCover);
$('removeCover').onclick=()=>{coverVersion++;state.cover=null;state.coverImg=null;state.loadingCover=false;$('coverLabel').textContent='Portada independiente';$('removeCover').hidden=true;status('coverStatus','');setExportEnabled();};

$('connectAI').onclick=async()=>{
  $('connectAI').disabled=true;status('aiStatus','Conectando a ComfyUI…');
  try{const data=await api('/api/comfy/models');const select=$('aiCheckpoint');select.replaceChildren();for(const m of data.models){const opt=document.createElement('option');opt.value=m;opt.textContent=m;select.append(opt);}
    $('aiControls').hidden=!data.available||!data.models.length;
    status('aiStatus',!data.available?data.detail:data.models.length?'Conectado · '+data.models.length+' modelos':'ComfyUI conectado, pero no tiene checkpoints.',data.available&&data.models.length?'ok':'error');
  }catch(e){status('aiStatus',e.message,'error');}
  finally{$('connectAI').disabled=false;}
};
$('generateAI').onclick=async()=>{
  const prompt=$('aiPrompt').value.trim(),checkpoint=$('aiCheckpoint').value;
  if(prompt.length<3){toast('Describe la imagen que quieres generar.');return;}
  if(state.aiBusy||exporting||state.projectBusy)return;
  state.aiBusy=true;setExportEnabled();$('generateAI').disabled=true;$('connectAI').disabled=true;status('aiStatus','Generando en ComfyUI local… Puede tardar varios minutos.');
  try{const data=await api('/api/comfy/generate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({style:state.style,prompt,checkpoint})});
    state.image=data;await loadArtwork(data.url);$('imageLabel').textContent=data.name;$('removeImage').hidden=false;status('imageStatus','Imagen generada.','ok');status('aiStatus','Imagen lista. Semilla: '+data.seed,'ok');$('styleHint').textContent='Tu imagen generada se conserva al cambiar el estilo.';
  }catch(e){status('aiStatus',e.message,'error');}
  finally{state.aiBusy=false;setExportEnabled();$('generateAI').disabled=false;$('connectAI').disabled=false;}
};
$('removeImage').onclick=async()=>{state.image=null;$('imageLabel').textContent='Subir imagen';$('removeImage').hidden=true;status('imageStatus','');await setStyle(state.style);};

function syncClip(){
  const max=state.features?.duration||18;
  // Subsecond audio is previewable, but cannot be exported as a one-second clip.
  const min=Math.min(max,1);
  state.start=clamp(state.start,0,Math.max(0,max-min));
  state.duration=clamp(state.duration,min,Math.max(min,Math.min(300,max-state.start)));
  state.start=+state.start.toFixed(2);state.duration=Math.floor(state.duration*100)/100;
  $('startInput').value=state.start;$('startInput').max=Math.max(0,max-min).toFixed(2);
  $('durationInput').value=state.duration;$('durationInput').max=Math.min(300,max-state.start).toFixed(2);
  $('seekInput').max=max;$('endTime').textContent=fmt(max);
  $('clipHint').textContent=state.audio?`Fragmento: ${fmt(state.start,false)} – ${fmt(state.start+state.duration,false)} · ${state.duration} s`:'Carga una canción para recortar el fragmento.';
  setExportEnabled();updateBatchHint();drawTimeline();
}
function updateControls(){
  const enabled=!!state.audio;
  for(const id of ['playButton','seekInput','muteButton','startInput','durationInput','usePlayhead','markLyric'])$(id).disabled=!enabled;
  $('timelineText').textContent=enabled?'Fragmento seleccionado':'Sin canción';
  $('timelineEnd').textContent=fmt(state.features?.duration||0,false);
  drawTimeline();
}
$('startInput').onchange=e=>{if(!state.audio)return;state.start=Number(e.target.value)||0;syncClip();seekTo(state.start);};
$('durationInput').onchange=e=>{if(!state.audio)return;state.duration=Number(e.target.value)||1;syncClip();};
$('usePlayhead').onclick=()=>{state.start=audio.currentTime;syncClip();seekTo(state.start);};
const seekTo=t=>{if(state.audio){audio.currentTime=clamp(t,0,state.features.duration);$('seekInput').value=audio.currentTime;drawTimeline();}};
$('seekInput').oninput=e=>seekTo(+e.target.value);
$('playButton').onclick=async()=>{if(!state.audio)return;if(!audio.paused){audio.pause();return;}if(audio.currentTime<state.start||audio.currentTime>=state.start+state.duration-.02)seekTo(state.start);try{await audio.play();}catch(e){toast('No se pudo reproducir el audio: '+e.message);}};
$('muteButton').onclick=()=>{audio.muted=!audio.muted;$('muteButton').textContent=audio.muted?'🔇':'🔊';$('muteButton').setAttribute('aria-label',audio.muted?'Activar sonido de vista previa':'Silenciar vista previa');};
audio.addEventListener('play',()=>{$('playButton').textContent='Ⅱ';$('playButton').setAttribute('aria-label','Pausar');});
audio.addEventListener('pause',()=>{$('playButton').textContent='▶';$('playButton').setAttribute('aria-label','Reproducir fragmento');});
audio.addEventListener('ended',()=>{$('playButton').textContent='▶';});
audio.addEventListener('error',()=>{if(state.audio)toast('El navegador no pudo reproducir el audio. Recarga la canción.');});
audio.addEventListener('loadedmetadata',()=>{seekTo(state.start);});
$('vizGrid').addEventListener('click',e=>{const b=e.target.closest('[data-viz]');if(!b)return;state.visualizer=b.dataset.viz;document.querySelectorAll('.viz').forEach(x=>{const is=x===b;x.classList.toggle('active',is);x.setAttribute('aria-pressed',String(is));});});
for(const [id,key] of [['particles','particles'],['grade','grade'],['titleCard','title_card'],['progress','progress'],['showLyrics','show_lyrics']])$(id).onchange=e=>state[key]=e.target.checked;
for(const [id,key] of [['titleInput','title'],['artistInput','artist'],['accent','accent']])$(id).oninput=e=>state[key]=e.target.value;
$('sensitivity').oninput=e=>{state.sensitivity=+e.target.value;$('sensitivityValue').textContent=state.sensitivity.toFixed(1)+'×';};
$('motion').oninput=e=>{state.motion=+e.target.value;$('motionValue').textContent=state.motion+'%';};
$('resolution').onchange=e=>{state.width=+e.target.value;$('previewQuality').textContent=state.width+'p';};
$('fps').onchange=e=>state.fps=+e.target.value;
$('encoder').onchange=e=>state.encoder=e.target.value;

function updateLyrics(){
  state.lyrics=parseLrc($('lyricsInput').value);
  const text=state.lyrics.length?state.lyrics.length+' marcas temporales · tiempo de la canción':'Pega líneas o marca sus tiempos al reproducir.';
  status('lyricsStatus',text,state.lyrics.length?'ok':'');
}
$('lyricsInput').oninput=updateLyrics;
$('loadLrc').onclick=()=>$('lrcInput').click();
$('lrcInput').onchange=async e=>{
  const f=e.target.files[0];if(!f)return;
  try{if(f.size>100000)throw new Error('El archivo LRC es demasiado grande.');$('lyricsInput').value=(await f.text()).slice(0,40000);updateLyrics();}catch(err){toast(err.message);}finally{e.target.value='';}
};
$('markLyric').onclick=()=>{
  if(!state.audio)return;
  const updated=markNext($('lyricsInput').value,audio.currentTime);
  if(updated===null){toast('Escribe una línea sin timestamp para marcarla.');return;}
  $('lyricsInput').value=updated;updateLyrics();
};

function downloadable(blob,name){
  const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);
}
$('saveProject').onclick=async()=>{
  if(!state.audio||state.projectBusy)return;
  syncClip();if(state.duration<1)return;
  state.projectBusy=true;setExportEnabled();status('projectStatus','Empaquetando audio, imágenes y configuración…');
  try{const res=await fetch('/api/project/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(settingsPayload())});
    if(!res.ok){const j=await res.json();throw new Error(typeof j.detail==='string'?j.detail:'No se pudo guardar el proyecto.');}
    downloadable(await res.blob(),'Proyecto_Pulso.pulso');status('projectStatus','Proyecto preparado para descargar.','ok');
  }catch(e){status('projectStatus',e.message,'error');}
  finally{state.projectBusy=false;setExportEnabled();}
};
$('openProject').onclick=()=>$('projectInput').click();
$('projectInput').onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  if(state.projectBusy||exporting)return;
  if(file.size>200*1024*1024){toast('El proyecto supera 200 MB.');return;}
  state.projectBusy=true;setExportEnabled();audio.pause();status('projectStatus','Abriendo proyecto y analizando audio…');
  try{
    const data=await upload('/api/project/open',file);
    const cfg=data.settings;state.audio=data.audio;state.features=data.audio.features;state.image=data.image;
    state.cover=null;state.coverImg=null;$('coverLabel').textContent='Portada independiente';$('removeCover').hidden=true;status('coverStatus','');
    Object.assign(state,cfg);
    // Preserve the actual media records; settings contain server IDs separately.
    state.audio=data.audio;state.image=data.image;
    audio.src=data.audio.url;audio.load();$('audioLabel').textContent=data.audio.name;$('audioDetail').textContent=audioDescription(data.audio);
    status('audioStatus','Audio analizado. Visualizador listo.','ok');
    await setStyle(cfg.style);state.accent=cfg.accent;$('accent').value=cfg.accent;
    if(data.image){await loadArtwork(data.image.url);$('imageLabel').textContent=data.image.name;$('removeImage').hidden=false;status('imageStatus','Imagen restaurada.','ok');}
    else{$('imageLabel').textContent='Subir imagen';$('removeImage').hidden=true;status('imageStatus','');}
    if(data.cover)await useCover(data.cover);
    $('titleInput').value=cfg.title;$('artistInput').value=cfg.artist;$('sensitivity').value=cfg.sensitivity;$('sensitivityValue').textContent=cfg.sensitivity.toFixed(1)+'×';
    $('motion').value=cfg.motion;$('motionValue').textContent=cfg.motion+'%';$('resolution').value=cfg.width;$('previewQuality').textContent=cfg.width+'p';$('fps').value=cfg.fps;$('encoder').value=cfg.encoder;
    for(const [id,key] of [['particles','particles'],['grade','grade'],['titleCard','title_card'],['progress','progress'],['showLyrics','show_lyrics']])$(id).checked=cfg[key];
    document.querySelectorAll('.viz').forEach(x=>{const on=x.dataset.viz===cfg.visualizer;x.classList.toggle('active',on);x.setAttribute('aria-pressed',String(on));});
    $('lyricsInput').value=asLrc(cfg.lyrics||[]);updateLyrics();syncClip();updateControls();status('projectStatus','Proyecto restaurado.','ok');
  }catch(err){status('projectStatus',err.message,'error');}
  finally{state.projectBusy=false;setExportEnabled();e.target.value='';}
};
function buildBatch(){
  const clips=[];if(!state.audio||state.duration<1)return clips;
  const payload=settingsPayload(),count=clamp(Math.floor(Number($('batchCount').value)||1),1,12),total=state.features.duration;
  for(let i=0;i<count;i++){
    const start=+(state.start+i*state.duration).toFixed(2),duration=Math.floor(Math.min(state.duration,total-start)*100)/100;
    if(duration<1)break;clips.push({...payload,start,duration});
  }
  return clips;
}
function updateBatchHint(){
  const clips=buildBatch();$('batchHint').textContent=clips.length?`${clips.length} clip(s) desde ${fmt(clips[0].start,false)} – ${fmt(clips.at(-1).start+clips.at(-1).duration,false)}.`:'Carga una canción para dividirla.';
}
$('batchCount').oninput=updateBatchHint;

function drawTimeline(){
  const rect=timeline.getBoundingClientRect(),dpr=Math.min(window.devicePixelRatio||1,2),w=Math.max(10,Math.round(rect.width*dpr)),h=Math.round(rect.height*dpr);
  if(timeline.width!==w||timeline.height!==h){timeline.width=w;timeline.height=h;}
  tctx.clearRect(0,0,w,h);tctx.fillStyle='#282b36';tctx.fillRect(0,0,w,h);
  const total=state.features?.duration||1;
  if(!state.features){tctx.strokeStyle='#484959';tctx.beginPath();tctx.moveTo(0,h/2);tctx.lineTo(w,h/2);tctx.stroke();return;}
  const start=state.start/total*w,end=(state.start+state.duration)/total*w;
  tctx.fillStyle='#4d4267';tctx.fillRect(start,0,Math.max(1,end-start),h);
  const values=state.features.timeline,step=w/values.length;
  values.forEach((value,i)=>{const x=i*step;const height=2+value*h*.8;tctx.fillStyle=x>=start&&x<=end?'#c4b5fd':'#64687b';tctx.fillRect(x,(h-height)/2,Math.max(1,step*.63),height);});
  tctx.strokeStyle='#d9c9ff';tctx.lineWidth=1.5*dpr;tctx.strokeRect(start+.5,1,Math.max(1,end-start-1),h-2);
  const p=audio.currentTime/total*w;tctx.fillStyle='#ffffff';tctx.fillRect(p,0,1.6*dpr,h);
}
timeline.addEventListener('pointerdown',e=>{if(!state.audio)return;const r=timeline.getBoundingClientRect();seekTo((e.clientX-r.left)/r.width*state.features.duration);});
new ResizeObserver(drawTimeline).observe(timeline);
let lastTimeline=0;
function drawFrame(now){
  const preset=currentPreset();if(preset&&state.img){
    if(!audio.paused&&audio.currentTime>=state.start+state.duration){audio.pause();seekTo(state.start+state.duration);}
    const audioTime=state.audio?audio.currentTime:0;
    const local=state.audio?Math.max(0,audioTime-state.start):now/1000;
    const feat=state.audio?featureAt(state.features,audioTime):ZERO;
    const fraction=state.audio?clamp(local/Math.max(.01,state.duration),0,1):0;
    render(ctx,state.img,preset,state,local,feat,fraction,audioTime,state.coverImg);
    if(state.audio){$('currentTime').textContent=fmt(audioTime);$('seekInput').value=audioTime;}
    if(now-lastTimeline>70){drawTimeline();lastTimeline=now;}
  }
}
function animate(now){drawFrame(now);requestAnimationFrame(animate);}
requestAnimationFrame(animate);
function openExportDialog(batch){
  audio.pause();exporting=true;setExportEnabled();$('exportDialog').showModal();state.job=null;state.batch=null;activeBatchJobs=[];
  $('exportTitle').textContent=batch?'Exportando lote':'Exportando video';
  $('exportMessage').textContent=batch?'Los clips se procesan en orden.':'Renderizando el fragmento con el audio original.';
  $('exportProgress').value=0;$('exportPercent').textContent='0%';$('downloadVideo').hidden=true;$('downloadVideo').textContent=batch?'Descargar ZIP':'Descargar MP4';$('downloadVideo').download=batch?'Pulso_Lote.zip':'Pulso_Studio.mp4';$('batchJobs').hidden=!batch;$('batchJobs').replaceChildren();
  $('cancelExport').hidden=false;$('cancelExport').disabled=true;$('closeDialog').disabled=true;
}
$('exportButton').onclick=async()=>{
  if(exporting||!state.audio)return;syncClip();if(state.duration<1){toast('Selecciona al menos un segundo.');return;}
  openExportDialog(false);
  try{const job=await api('/api/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(settingsPayload())});state.job=job.id;$('cancelExport').disabled=false;pollJob();}
  catch(e){finish('error',e.message);}
};
$('batchButton').onclick=async()=>{
  if(exporting||!state.audio)return;syncClip();const clips=buildBatch();if(!clips.length)return;
  openExportDialog(true);
  try{const batch=await api('/api/export/batch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({clips})});state.batch=batch.id;activeBatchJobs=batch.jobs;$('cancelExport').disabled=false;pollBatch();}
  catch(e){finish('error',e.message);}
};
function codecLabel(j){return j.codec==='h264_nvenc'?'NVIDIA NVENC':j.codec==='libx264'?(j.fallback?'CPU (fallback)':'CPU'):'En espera';}
async function pollJob(){
  try{
    const j=await api('/api/export/'+state.job);$('exportProgress').value=j.progress;$('exportPercent').textContent=Math.round(j.progress*100)+'%';
    if(j.codec)$('exportMessage').textContent='Codificando con '+codecLabel(j)+'.';
    if(j.status==='done'){finish('done','Tu video está listo · '+codecLabel(j),j.download);return;}
    if(j.status==='error'||j.status==='cancelled'){finish(j.status,j.error||'Exportación cancelada.');return;}
    pollTimer=setTimeout(pollJob,650);
  }catch(e){finish('error',e.message);}
}
function drawJobs(jobs){
  const box=$('batchJobs');box.replaceChildren();
  for(const job of jobs){
    const div=document.createElement('div');div.className='batch-job';
    const title=document.createElement('strong');title.textContent=job.label;const time=document.createElement('small');time.textContent=fmt(job.start,false)+' · '+job.duration+' s';
    const detail=document.createElement('small');detail.textContent=( {queued:'En cola',rendering:'Renderizando',done:'Listo',cancelled:'Cancelado',error:'Error'}[job.status]||job.status)+' · '+codecLabel(job);
    if(job.status==='done')detail.className='done';
    if(job.status==='error'){detail.className='failed';detail.title=job.error||'Error';}
    const right=document.createElement(job.download?'a':'small');if(job.download){right.href=job.download;right.download='Pulso_'+job.id.slice(0,6)+'.mp4';right.textContent='Descargar';}else right.textContent=Math.round(job.progress*100)+'%';
    const p=document.createElement('progress');p.max=1;p.value=job.progress;div.append(title,time,detail,right,p);box.append(div);
  }
}
async function pollBatch(){
  try{
    const batch=await api('/api/export/batch/'+state.batch);activeBatchJobs=batch.jobs;drawJobs(batch.jobs);
    const avg=batch.jobs.reduce((a,j)=>a+(j.status==='done'||j.status==='cancelled'||j.status==='error'?1:j.progress),0)/batch.jobs.length;
    $('exportProgress').value=avg;$('exportPercent').textContent=Math.round(avg*100)+'%';
    if(batch.complete){const n=batch.jobs.filter(j=>j.status==='done').length;finish(n?'done':'error',n?`${n} de ${batch.jobs.length} videos terminados.`:'No se completó ningún video.',batch.download,true);return;}
    pollTimer=setTimeout(pollBatch,750);
  }catch(e){finish('error',e.message);}
}
function finish(status,message,download,batch=false){
  clearTimeout(pollTimer);exporting=false;state.job=null;state.batch=null;setExportEnabled();
  $('exportTitle').textContent=status==='done'?(batch?'Lote terminado':'Video listo'):status==='cancelled'?'Exportación cancelada':'No se pudo exportar';
  $('exportMessage').textContent=message;$('cancelExport').hidden=true;$('closeDialog').disabled=false;
  if(download){$('downloadVideo').href=download;$('downloadVideo').hidden=false;$('exportProgress').value=1;$('exportPercent').textContent='100%';}
}
$('cancelExport').onclick=async()=>{
  $('cancelExport').disabled=true;$('exportMessage').textContent='Cancelando las exportaciones pendientes…';
  try{if(state.batch)await Promise.all(activeBatchJobs.filter(j=>['queued','rendering'].includes(j.status)).map(j=>api('/api/export/'+j.id+'/cancel',{method:'POST'})));
    else if(state.job)await api('/api/export/'+state.job+'/cancel',{method:'POST'});
  }catch(e){toast(e.message);$('cancelExport').disabled=false;}
};
$('closeDialog').onclick=()=>$('exportDialog').close();
$('exportDialog').addEventListener('cancel',e=>{if(exporting)e.preventDefault();});
init();
