from __future__ import annotations
import asyncio, re, shutil, subprocess, tempfile, threading, uuid, zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI, File, HTTPException, UploadFile, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field, field_validator, ValidationError
from PIL import Image, ImageOps, UnidentifiedImageError
from .analysis import decode_audio, analyze_samples
from .presets import PRESETS
from .render import render_video
from .lyrics import normalize_lyrics
from .encoder import nvenc_available, select_encoder
from . import comfy
from .projects import write_project, read_project, MAX_AUDIO, MAX_IMAGE, MAX_PROJECT

ROOT=Path(__file__).resolve().parents[1];WEB=ROOT/"web"
TEMP=tempfile.TemporaryDirectory(prefix="pulso-studio-");RUNTIME=Path(TEMP.name)
AUDIO={};IMAGES={};JOBS={};BATCHES={}
LOCK=threading.Lock();POOL=ThreadPoolExecutor(max_workers=1,thread_name_prefix="video")
GENERATING=threading.Lock()
Image.MAX_IMAGE_PIXELS=32_000_000

@asynccontextmanager
async def lifespan(app):
    yield
    with LOCK:
        for job in JOBS.values():job["cancel"].set()
    POOL.shutdown(wait=True,cancel_futures=True)
    TEMP.cleanup()

app=FastAPI(title="Pulso Studio",version="0.2.0",lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver"])

@app.middleware("http")
async def local_only(request:Request,call_next):
    origin=request.headers.get("origin")
    if origin and not re.fullmatch(r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?",origin):
        return JSONResponse({"detail":"Origen no permitido."},status_code=403)
    if request.url.path.startswith("/api/"):
        length=request.headers.get("content-length")
        if length and length.isdigit() and int(length)>MAX_PROJECT+1024*1024:
            return JSONResponse({"detail":"Archivo demasiado grande."},status_code=413)
    return await call_next(request)

def require_ffmpeg():
    if not shutil.which("ffmpeg"):raise HTTPException(503,"FFmpeg no está disponible. Instálalo y vuelve a iniciar Pulso.")

def new_dir():
    uid=uuid.uuid4().hex;parent=RUNTIME/uid;parent.mkdir();return uid,parent

def safe_name(name,default):
    return Path(str(name or default).replace("\\","/")).name[:180] or default

async def save_upload(upload,path,limit):
    total=0
    with path.open("wb") as out:
        while True:
            data=await upload.read(1024*1024)
            if not data:break
            total+=len(data)
            if total>limit:raise HTTPException(413,"Archivo demasiado grande.")
            out.write(data)
    if not total:raise HTTPException(400,"El archivo está vacío.")

def build_audio(uid,source,parent,name):
    preview=parent/"preview.m4a"
    features=analyze_samples(decode_audio(source))
    subprocess.run(["ffmpeg","-nostdin","-v","error","-y","-i",str(source),"-vn","-c:a","aac","-b:a","160k","-movflags","+faststart",str(preview)],
                   capture_output=True,check=True,timeout=180)
    AUDIO[uid]={"path":source,"preview":preview,"features":features,"name":name}
    return {"id":uid,"name":name,"url":f"/api/audio/{uid}/play","features":features}

def import_image(uid,source,destination,name):
    with Image.open(source) as im:
        im=ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((2160,3840),Image.Resampling.LANCZOS)
        im.save(destination,quality=94)
    IMAGES[uid]=destination
    return {"id":uid,"url":f"/api/image/{uid}","name":name}

@app.get("/api/health")
def health():
    return {"version":"0.2.0","ffmpeg":bool(shutil.which("ffmpeg")),"local":True}

@app.get("/api/encoders")
def encoders():
    return {"cpu":bool(shutil.which("ffmpeg")),"nvidia":nvenc_available()}

@app.get("/api/presets")
def presets():
    return [{"id":key,**value,"url":"/assets/"+value["image"]} for key,value in PRESETS.items()]

@app.post("/api/audio")
async def audio(file:UploadFile=File(...)):
    require_ffmpeg()
    uid,parent=new_dir();source=parent/"source.audio"
    try:
        await save_upload(file,source,MAX_AUDIO)
        return await asyncio.to_thread(build_audio,uid,source,parent,safe_name(file.filename,"Canción"))
    except HTTPException:
        shutil.rmtree(parent,ignore_errors=True);raise
    except ValueError as exc:
        shutil.rmtree(parent,ignore_errors=True);raise HTTPException(400,str(exc))
    except (subprocess.SubprocessError,OSError):
        shutil.rmtree(parent,ignore_errors=True);raise HTTPException(400,"No fue posible leer el audio. Comprueba que sea un archivo válido.")
    finally:await file.close()

@app.get("/api/audio/{uid}/play")
def play_audio(uid:str):
    item=AUDIO.get(uid)
    if not item:raise HTTPException(404,"Audio no encontrado. Vuelve a cargarlo.")
    return FileResponse(item["preview"],media_type="audio/mp4")

@app.post("/api/image")
async def image(file:UploadFile=File(...)):
    uid,parent=new_dir();source=parent/"source";dest=parent/"image.jpg"
    try:
        await save_upload(file,source,MAX_IMAGE)
        data=await asyncio.to_thread(import_image,uid,source,dest,safe_name(file.filename,"Imagen"))
        source.unlink(missing_ok=True);return data
    except HTTPException:
        shutil.rmtree(parent,ignore_errors=True);raise
    except (UnidentifiedImageError,Image.DecompressionBombError,OSError,ValueError):
        shutil.rmtree(parent,ignore_errors=True);raise HTTPException(400,"No se pudo abrir la imagen. Usa JPG, PNG o WebP.")
    finally:await file.close()

@app.get("/api/image/{uid}")
def get_image(uid:str):
    path=IMAGES.get(uid)
    if not path:raise HTTPException(404,"Imagen no encontrada.")
    return FileResponse(path,media_type="image/jpeg")

class LyricLine(BaseModel):
    time:float=Field(ge=0,le=900)
    text:str=Field(max_length=220)

class ExportSettings(BaseModel):
    audio_id:str
    image_id:str|None=None
    cover_id:str|None=None
    style:Literal["anime","neon","night","minimal"]="anime"
    title:str=Field(default="",max_length=120)
    artist:str=Field(default="",max_length=90)
    accent:str=Field(default="#f5abbd",pattern=r"^#[0-9a-fA-F]{6}$")
    visualizer:Literal["bars","wave","ring","none"]="bars"
    sensitivity:float=Field(default=1,ge=.2,le=2.5)
    motion:int=Field(default=45,ge=0,le=100)
    particles:bool=True
    title_card:bool=True
    progress:bool=True
    grade:bool=True
    lyrics:list[LyricLine]=Field(default_factory=list,max_length=500)
    show_lyrics:bool=True
    start:float=Field(default=0,ge=0)
    duration:float=Field(default=18,ge=1,le=300)
    width:Literal[720,1080]=1080
    fps:Literal[24,30]=30
    encoder:Literal["cpu","auto","nvidia"]="auto"

    @field_validator("lyrics")
    @classmethod
    def sort_lyrics(cls,lines):
        return [LyricLine(**l) for l in normalize_lyrics([x.model_dump() for x in lines])]

class BatchSettings(BaseModel):
    clips:list[ExportSettings]=Field(min_length=1,max_length=12)

class AISettings(BaseModel):
    style:Literal["anime","neon","night","minimal"]="anime"
    prompt:str=Field(min_length=3,max_length=750)
    checkpoint:str=Field(min_length=1,max_length=250)
    seed:int|None=Field(default=None,ge=0,le=2**32-1)
    steps:int=Field(default=20,ge=10,le=35)

@app.get("/api/comfy/models")
def comfy_models():
    try:return {"available":True,"models":comfy.get_checkpoints()}
    except (ValueError,KeyError,TypeError):return {"available":False,"models":[],"detail":"ComfyUI no está disponible en el equipo o no expone modelos compatibles."}

@app.post("/api/comfy/generate")
async def comfy_generate(settings:AISettings):
    if not GENERATING.acquire(blocking=False):raise HTTPException(409,"Ya hay una generación en curso.")
    uid,parent=new_dir();raw=parent/"generated.png"
    try:
        def generate_image():
            data,seed=comfy.generate(**settings.model_dump())
            raw.write_bytes(data)
            result=import_image(uid,raw,parent/"image.jpg",f"IA · {settings.style} · {seed}")
            result["seed"]=seed;raw.unlink(missing_ok=True);return result
        return await asyncio.to_thread(generate_image)
    except (ValueError,OSError,KeyError,TypeError,UnidentifiedImageError,Image.DecompressionBombError) as e:
        shutil.rmtree(parent,ignore_errors=True);raise HTTPException(400,str(e)[:400])
    finally:GENERATING.release()

def resolve(settings):
    audio=AUDIO.get(settings.audio_id)
    if not audio:raise HTTPException(404,"Carga un audio antes de exportar.")
    if settings.start+settings.duration>audio["features"]["duration"]+.015:
        raise HTTPException(400,"El fragmento excede la duración de la canción.")
    img=IMAGES.get(settings.image_id) if settings.image_id else WEB/"assets"/PRESETS[settings.style]["image"]
    if not img or not img.exists():raise HTTPException(404,"La imagen ya no está disponible.")
    cover=IMAGES.get(settings.cover_id) if settings.cover_id else None
    if settings.cover_id and not cover:raise HTTPException(404,"La portada ya no está disponible.")
    return audio,img,cover

@app.post("/api/project/save")
def save_project(settings:ExportSettings):
    audio,img,cover=resolve(settings)
    uid,parent=new_dir();out=parent/"proyecto.pulso"
    write_project(out,settings.model_dump(),audio["path"],audio["name"],img if settings.image_id else None,cover)
    return FileResponse(out,media_type="application/zip",filename="Proyecto_Pulso.pulso")

@app.post("/api/project/open")
async def open_project(file:UploadFile=File(...)):
    require_ffmpeg()
    uid,parent=new_dir();archive=parent/"project.pulso"
    created=[]
    try:
        await save_upload(file,archive,MAX_PROJECT)
        manifest=await asyncio.to_thread(read_project,archive,parent)
        # Only import validated settings and server-issued media identifiers.
        base=dict(manifest["settings"]);base.update(audio_id=uid,image_id=None,cover_id=None)
        validated=ExportSettings.model_validate(base)
        result=await asyncio.to_thread(build_audio,uid,parent/"audio.bin",parent,safe_name(manifest.get("audio_name"),"Canción"))
        created.append(uid)
        image_data=cover_data=None
        for filename,key in [("background.jpg","image_id"),("cover.jpg","cover_id")]:
            item=parent/filename
            if item.exists():
                iid,folder=new_dir()
                try:
                    data=await asyncio.to_thread(import_image,iid,item,folder/"image.jpg","Fondo guardado" if key=="image_id" else "Portada guardada")
                except Exception:
                    shutil.rmtree(folder,ignore_errors=True);raise
                created.append(iid)
                setattr(validated,key,iid)
                if key=="image_id":image_data=data
                else:cover_data=data
        resolve(validated)
        archive.unlink(missing_ok=True)
        return {"settings":validated.model_dump(),"audio":result,"image":image_data,"cover":cover_data}
    except (ValueError,ValidationError,HTTPException,OSError,subprocess.SubprocessError,UnidentifiedImageError,Image.DecompressionBombError) as e:
        for iid in created:
            if iid in AUDIO:AUDIO.pop(iid,None)
            if iid in IMAGES:IMAGES.pop(iid,None)
            shutil.rmtree(RUNTIME/iid,ignore_errors=True)
        shutil.rmtree(parent,ignore_errors=True)
        if isinstance(e,HTTPException):raise
        raise HTTPException(400,"No se pudo abrir el proyecto: "+str(e)[:250])
    finally:await file.close()

def job_public(job):
    return {k:v for k,v in job.items() if k in ("id","status","progress","error","download","label","codec","start","duration","fallback")}

def make_jobs(settings_list,batch=False):
    require_ffmpeg()
    media=[resolve(s) for s in settings_list]
    prepared=[]
    with LOCK:
        active=sum(j["status"] in ("queued","rendering") for j in JOBS.values())
        if active+len(settings_list)>12:raise HTTPException(409,"La cola admite hasta 12 exportaciones pendientes.")
        bid=uuid.uuid4().hex if batch else None
        for index,(settings,(audio,img,cover)) in enumerate(zip(settings_list,media),1):
            uid,parent=new_dir();out=parent/"pulso.mp4"
            title=(settings.title.strip() or "Pulso")[:70]
            job={"id":uid,"status":"queued","progress":0,"cancel":threading.Event(),"path":out,
                 "label":f"{title} · {index:02d}" if batch else title,"start":settings.start,"duration":settings.duration,"codec":None}
            JOBS[uid]=job;prepared.append((job,settings,audio,img,cover))
        if bid:BATCHES[bid]=[j["id"] for j,*_ in prepared]
    def run(job,settings,audio,img,cover):
        with LOCK:
            if job["cancel"].is_set():job["status"]="cancelled";return
            job["status"]="rendering"
        def update(x):
            with LOCK:job["progress"]=round(x,4)
        try:
            codec=select_encoder(settings.encoder)
            if job["cancel"].is_set():raise InterruptedError()
            with LOCK:
                job["codec"]=codec
                if settings.encoder=="nvidia" and codec=="libx264":job["fallback"]=True
            try:
                render_video(img,audio["path"],audio["features"],settings.model_dump(),job["path"],update,job["cancel"],cover,codec)
            except InterruptedError:raise
            except Exception:
                if codec!="h264_nvenc" or job["cancel"].is_set():raise
                with LOCK:job.update(codec="libx264",fallback=True,progress=0)
                render_video(img,audio["path"],audio["features"],settings.model_dump(),job["path"],update,job["cancel"],cover,"libx264")
            with LOCK:
                if job["cancel"].is_set():job["path"].unlink(missing_ok=True);job["status"]="cancelled"
                else:job.update(status="done",progress=1,download=f"/api/export/{job['id']}/download")
        except InterruptedError:
            with LOCK:job["status"]="cancelled"
        except Exception as exc:
            with LOCK:job.update(status="error",error=str(exc)[:300] or "Error al exportar.")
    for params in prepared:POOL.submit(run,*params)
    with LOCK:return bid,[job_public(j) for j,*_ in prepared]

@app.post("/api/export")
def export(settings:ExportSettings):
    return make_jobs([settings])[1][0]

@app.post("/api/export/batch")
def export_batch(settings:BatchSettings):
    bid,jobs=make_jobs(settings.clips,batch=True)
    return {"id":bid,"jobs":jobs}

@app.get("/api/export/batch/{bid}")
def batch_status(bid:str):
    with LOCK:
        ids=BATCHES.get(bid)
        if not ids:raise HTTPException(404,"Lote no encontrado.")
        jobs=[job_public(JOBS[uid]) for uid in ids]
    complete=all(j["status"] in ("done","error","cancelled") for j in jobs)
    return {"id":bid,"jobs":jobs,"complete":complete,"download":f"/api/export/batch/{bid}/download" if complete and any(j["status"]=="done" for j in jobs) else None}

@app.get("/api/export/batch/{bid}/download")
def download_batch(bid:str):
    with LOCK:
        ids=BATCHES.get(bid)
        if not ids or any(JOBS[i]["status"] in ("queued","rendering") for i in ids):raise HTTPException(409,"El lote sigue en proceso.")
        completed=[JOBS[i]["path"] for i in ids if JOBS[i]["status"]=="done"]
    if not completed:raise HTTPException(404,"No hay videos terminados.")
    _,folder=new_dir();archive=folder/"Pulso_Lote.zip"
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_STORED) as z:
        for i,path in enumerate(completed,1):z.write(path,f"Pulso_{i:02d}.mp4")
    return FileResponse(archive,media_type="application/zip",filename="Pulso_Lote.zip")

@app.get("/api/export/{uid}")
def status(uid:str):
    with LOCK:
        job=JOBS.get(uid)
        if not job:raise HTTPException(404,"Exportación no encontrada.")
        return job_public(job)

@app.post("/api/export/{uid}/cancel")
def cancel(uid:str):
    with LOCK:
        job=JOBS.get(uid)
        if not job:raise HTTPException(404,"Exportación no encontrada.")
        if job["status"] in ("queued","rendering"):
            job["cancel"].set()
            if job["status"]=="queued":job["status"]="cancelled"
        return job_public(job)

@app.get("/api/export/{uid}/download")
def download(uid:str):
    with LOCK:
        job=JOBS.get(uid)
        if not job or job["status"]!="done":raise HTTPException(404,"El video aún no está listo.")
        path=job["path"]
    return FileResponse(path,media_type="video/mp4",filename="Pulso_Studio.mp4")

app.mount("/",StaticFiles(directory=WEB,html=True),name="web")
if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8765)
