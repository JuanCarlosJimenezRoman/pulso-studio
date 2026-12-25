"""Optional local ComfyUI integration; never downloads models or sends prompts to hosted services."""
import json, os, time, uuid, secrets
from urllib import request, parse, error
from .presets import PRESETS

STYLE_PROMPTS={
    "anime":"anime-inspired digital painting, hand-painted cinematic landscape, soft color, detailed atmospheric lighting",
    "neon":"cinematic night photography, cyberpunk neon city, violet and cyan palette, reflections, atmospheric depth",
    "night":"cinematic dark photography, blue night, atmospheric clouds, moody dramatic lighting, realistic",
    "minimal":"minimal fine-art landscape photography, warm earth tones, uncluttered composition, subtle textures",
}
NEGATIVE="text, typography, logo, watermark, jpeg artifacts, low quality, deformed"
MAX_IMAGE_BYTES=24*1024*1024

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

OPENER=request.build_opener(request.ProxyHandler({}),NoRedirect())

def base_url():
    port=int(os.environ.get("PULSO_COMFY_PORT","8188"))
    if not 1<=port<=65535:raise ValueError("Puerto ComfyUI inválido.")
    return f"http://127.0.0.1:{port}"

def call(path,payload=None,limit=8*1024*1024,timeout=12):
    url=base_url()+path
    data=json.dumps(payload).encode() if payload is not None else None
    req=request.Request(url,data=data,headers={"Content-Type":"application/json"} if data is not None else {})
    try:
        with OPENER.open(req,timeout=timeout) as response:
            raw=response.read(limit+1)
            if len(raw)>limit:raise ValueError("Respuesta de ComfyUI demasiado grande.")
            return raw
    except error.HTTPError as e:
        try:details=e.read(1200).decode(errors="replace")
        except Exception:details=""
        raise ValueError(f"ComfyUI respondió {e.code}: {details[:400]}") from e
    except (error.URLError,TimeoutError,OSError) as e:raise ValueError("No se pudo conectar a ComfyUI local. Inícialo primero.") from e

def get_checkpoints():
    obj=json.loads(call("/object_info/CheckpointLoaderSimple"))
    models=obj["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
    return [str(m) for m in models if isinstance(m,str)]

def build_workflow(style,prompt,checkpoint,seed,width=512,height=896,steps=20):
    if style not in PRESETS:raise ValueError("Estilo no reconocido.")
    positive=f"{prompt.strip()}, {STYLE_PROMPTS[style]}, beautiful vertical composition, no text, detailed background, dark readable lower area"
    return {
      "1":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":checkpoint}},
      "2":{"class_type":"CLIPTextEncode","inputs":{"text":positive,"clip":["1",1]}},
      "3":{"class_type":"CLIPTextEncode","inputs":{"text":NEGATIVE,"clip":["1",1]}},
      "4":{"class_type":"EmptyLatentImage","inputs":{"width":width,"height":height,"batch_size":1}},
      "5":{"class_type":"KSampler","inputs":{"model":["1",0],"seed":seed,"steps":steps,"cfg":7,
              "sampler_name":"euler","scheduler":"normal","positive":["2",0],"negative":["3",0],
              "latent_image":["4",0],"denoise":1}},
      "6":{"class_type":"VAEDecode","inputs":{"samples":["5",0],"vae":["1",2]}},
      "7":{"class_type":"SaveImage","inputs":{"images":["6",0],"filename_prefix":"Pulso_Studio"}},
    }

def generate(style,prompt,checkpoint,seed=None,steps=20,timeout=720):
    if checkpoint not in get_checkpoints():raise ValueError("El checkpoint seleccionado ya no está disponible.")
    seed=secrets.randbelow(2**32) if seed is None else seed
    graph=build_workflow(style,prompt,checkpoint,seed,steps=steps)
    response=json.loads(call("/prompt",{"prompt":graph,"client_id":str(uuid.uuid4())}))
    pid=response.get("prompt_id")
    if not pid:raise ValueError("ComfyUI rechazó el workflow.")
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        history=json.loads(call("/history/"+parse.quote(str(pid),safe="")))
        record=history.get(pid)
        if record:
            outputs=record.get("outputs",{}).get("7",{}).get("images",[])
            if outputs:
                item=outputs[0]
                params=parse.urlencode({"filename":item["filename"],"subfolder":item.get("subfolder",""),"type":item.get("type","output")})
                return call("/view?"+params,limit=MAX_IMAGE_BYTES,timeout=30),seed
            if record.get("status",{}).get("completed") or record.get("status",{}).get("status_str")=="error":
                raise ValueError("ComfyUI no generó una imagen. Revisa el modelo, memoria y el registro del workflow.")
        time.sleep(1.5)
    raise ValueError("La generación tardó demasiado. Consúltala en la cola de ComfyUI.")
