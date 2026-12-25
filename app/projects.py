"""Portable project archive with strict entry names; never extracts arbitrary paths."""
import json, zipfile
from pathlib import Path
import shutil

MAX_AUDIO=150*1024*1024
MAX_IMAGE=24*1024*1024
MAX_PROJECT=MAX_AUDIO+2*MAX_IMAGE+2*1024*1024
ALLOWED={"manifest.json","audio.bin","background.jpg","cover.jpg"}
LIMITS={"manifest.json":1024*1024,"audio.bin":MAX_AUDIO,"background.jpg":MAX_IMAGE,"cover.jpg":MAX_IMAGE}

def write_project(destination:Path, settings:dict, audio_path:Path, audio_name:str, image_path:Path|None=None, cover_path:Path|None=None):
    portable={k:v for k,v in settings.items() if k not in ("audio_id","image_id","cover_id")}
    manifest={"schema":1,"settings":portable,"audio_name":audio_name,"has_background":bool(image_path),"has_cover":bool(cover_path)}
    with zipfile.ZipFile(destination,"w",compression=zipfile.ZIP_STORED) as z:
        z.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False))
        z.write(audio_path,"audio.bin")
        if image_path:z.write(image_path,"background.jpg")
        if cover_path:z.write(cover_path,"cover.jpg")

def read_project(source:Path, target:Path):
    try:
        with zipfile.ZipFile(source) as z:
            infos=z.infolist()
            names=[i.filename for i in infos]
            if len(infos)>4 or len(names)!=len(set(names)) or set(names)-ALLOWED or not {"manifest.json","audio.bin"}<=set(names):
                raise ValueError("Estructura de proyecto no válida.")
            for info in infos:
                if info.file_size>LIMITS[info.filename] or info.flag_bits&1:
                    raise ValueError("Un recurso del proyecto supera el límite permitido.")
            manifest=json.loads(z.read("manifest.json"))
            if not isinstance(manifest,dict) or manifest.get("schema")!=1 or not isinstance(manifest.get("settings"),dict):
                raise ValueError("Versión de proyecto no compatible.")
            if bool(manifest.get("has_cover"))!=("cover.jpg" in names) or bool(manifest.get("has_background"))!=("background.jpg" in names):
                raise ValueError("Faltan recursos del proyecto.")
            # Names above are exact, so this never follows an archive-provided directory.
            for name in names:
                if name=="manifest.json":continue
                with z.open(name) as inp,(target/name).open("wb") as out:
                    remaining=LIMITS[name]
                    while True:
                        block=inp.read(min(1024*1024,remaining+1))
                        if not block:break
                        remaining-=len(block)
                        if remaining<0:raise ValueError("Archivo demasiado grande.")
                        out.write(block)
            return manifest
    except (zipfile.BadZipFile,RuntimeError,KeyError,TypeError,json.JSONDecodeError) as e:
        raise ValueError("Archivo .pulso inválido o dañado.") from e
