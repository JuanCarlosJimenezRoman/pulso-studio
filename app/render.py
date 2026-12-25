"""Render de cada fotograma por tiempo absoluto de audio y composición H.264/AAC con FFmpeg."""
from __future__ import annotations
from pathlib import Path
import math, random, subprocess, threading
from PIL import Image, ImageDraw, ImageFont, ImageColor, ImageOps
from .analysis import feature_at
from .presets import PRESETS
from .lyrics import active_lyric
from .encoder import encoder_args, select_encoder

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "web" / "assets"

def font(size, bold=False):
    candidates = [
        ASSETS / ("Inter-Bold.ttf" if bold else "Inter-Regular.ttf"),
        Path("C:/Windows/Fonts") / ("arialbd.ttf" if bold else "arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu") / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
    ]
    for path in candidates:
        if path.exists():return ImageFont.truetype(str(path),size)
    return ImageFont.load_default(size=size)

def rgb(hex_color): return ImageColor.getrgb(hex_color)
def with_alpha(color, a): return (*rgb(color),int(a))
def cover(image, w, h): return ImageOps.fit(image,(w,h),method=Image.Resampling.LANCZOS)

def particles(seed=132):
    # Independent, deterministic distribution; no random changes between frames.
    r=random.Random(seed)
    return [(r.random(),r.random(),r.random(),r.random(),r.random()) for _ in range(35)]

class Renderer:
    def __init__(self, image_path: Path, settings: dict, cover_path: Path | None = None):
        self.s=settings
        self.w=int(settings["width"]); self.h=round(self.w*16/9)
        self.u=self.w/720
        self.bg=cover(Image.open(image_path).convert("RGB"), self.w, self.h)
        self.cover_img=Image.open(cover_path).convert("RGB") if cover_path else self.bg
        self.lyric_cache={}
        self.preset=PRESETS[settings["style"]]
        self.accent=settings.get("accent") or self.preset["accent"]
        self.seed=particles()
        self.fixed=self.make_overlay()

    def n(self,x): return round(x*self.u)

    def make_overlay(self):
        w,h,u=self.w,self.h,self.u
        layer=Image.new("RGBA",(w,h)); d=ImageDraw.Draw(layer)
        # Smooth lower scrim for legibility independent of original artwork.
        for y in range(int(h*.52),h):
            f=max(0,(y/h-.52)/.48)
            d.line((0,y,w,y),fill=(4,7,14,round(206*f**1.3)))
        if self.s.get("title_card",True):
            x,y=self.n(60),self.n(932)
            thumb=cover(self.cover_img,self.n(74),self.n(74))
            mask=Image.new("L",thumb.size);ImageDraw.Draw(mask).rounded_rectangle((0,0,thumb.width-1,thumb.height-1),radius=self.n(12),fill=255)
            layer.paste(thumb,(x,y),mask)
            title=self.s.get("title","").strip() or "Mi canción"
            artist=self.s.get("artist","").strip()
            tx=x+self.n(93)
            self.fit_text(d,(tx,y+self.n(3)),title,self.n(34),self.n(485),(251,247,255),True)
            if artist:self.fit_text(d,(tx,y+self.n(47)),artist,self.n(20),self.n(480),(225,222,237),False)
            d.rounded_rectangle((x,y,x+thumb.width-1,y+thumb.height-1),radius=self.n(12),outline=(255,255,255,60),width=max(1,self.n(1)))
        return layer

    @staticmethod
    def fit_text(d, xy, text, size, width, color, bold):
        f=font(size,bold); min_size=max(12,round(size*.68))
        while d.textlength(text,font=f)>width and size>min_size:
            size-=1;f=font(size,bold)
        if d.textlength(text,font=f)>width:
            text=text[:max(1,len(text)-1)]
            while text and d.textlength(text+"…",font=f)>width:text=text[:-1]
            text+="…"
        d.text(xy,text,font=f,fill=color)

    def frame(self, local_t:float, feat:dict, fraction:float, absolute_time:float | None=None):
        s,w,h,u=self.s,self.w,self.h,self.u
        strength=s["sensitivity"]
        bass=min(1,feat["bass"]*strength)
        beat=min(1,feat["beat"]*strength)
        motion=s["motion"]/100
        zoom=1+.045*motion*(.5-.5*math.cos(local_t*.45))+.025*motion*bass
        cw,ch=w/zoom,h/zoom
        im=self.bg.transform((w,h), Image.Transform.EXTENT, ((w-cw)/2,(h-ch)/2,(w+cw)/2,(h+ch)/2), Image.Resampling.BICUBIC).convert("RGBA")
        tint=self.preset["tint"]
        if s.get("grade",True):
            grade=Image.new("RGBA",(w,h),with_alpha(tint,19));im=Image.alpha_composite(im,grade)
        if s["particles"]:
            fx=Image.new("RGBA",(w,h));d=ImageDraw.Draw(fx)
            typ=self.preset["particle"]
            for i,(x,y,v,r,p) in enumerate(self.seed):
                xx=((x+(local_t*(.012+.013*v) if typ!="rain" else -.016*local_t)+.018*math.sin(local_t*.52+p*6.28))%1.12-.06)*w
                yy=((y+local_t*(.012+.025*v)*(4 if typ=="rain" else 1)+.012*math.sin(local_t*.6+r*6.28))%1.1-.05)*h
                if yy>h*.87:continue
                rr=self.n(1.4+3.2*r)*(1+.5*beat)
                a=int((65+100*p)*(.8+.2*beat))
                if typ=="rain":
                    d.line((xx,yy,xx-self.n(8),yy+self.n(30+30*r)),fill=with_alpha(self.accent,a),width=max(1,self.n(1.2)))
                elif typ=="petals":
                    ang=local_t*(.6+v)+p*math.tau
                    pts=[(xx+rr*2*math.cos(q)*math.cos(ang)-rr*.65*math.sin(q)*math.sin(ang),yy+rr*2*math.cos(q)*math.sin(ang)+rr*.65*math.sin(q)*math.cos(ang)) for q in [j*math.tau/12 for j in range(12)]]
                    d.polygon(pts,fill=with_alpha(self.accent,a))
                else:
                    d.ellipse((xx-rr*2,yy-rr*2,xx+rr*2,yy+rr*2),fill=with_alpha(self.accent,12))
                    d.ellipse((xx-rr,yy-rr,xx+rr,yy+rr),fill=with_alpha(self.accent,a))
            im=Image.alpha_composite(im,fx)
        im=Image.alpha_composite(im,self.fixed)
        overlay=Image.new("RGBA",(w,h));d=ImageDraw.Draw(overlay)
        if s["visualizer"]!="none":
            self.visualizer(d,feat,strength)
        if s.get("show_lyrics",True) and s.get("lyrics"):
            text=active_lyric(s["lyrics"],absolute_time if absolute_time is not None else local_t+s.get("start",0))
            if text:
                if text not in self.lyric_cache:
                    if len(self.lyric_cache)>=16:self.lyric_cache.pop(next(iter(self.lyric_cache)))
                    self.lyric_cache[text]=self.lyric_overlay(text)
                # Draw lyrics after the visualizer so they remain legible.
                lyric=self.lyric_cache[text];overlay.alpha_composite(lyric,(0,self.n(820)));d=ImageDraw.Draw(overlay)
        if s.get("progress",True):
            x0,x1,y=self.n(60),self.n(660),self.n(1150)
            d.rounded_rectangle((x0,y,x1,y+self.n(4)),radius=self.n(2),fill=(255,255,255,65))
            end=x0+(x1-x0)*max(0,min(1,fraction))
            d.rounded_rectangle((x0,y,end,y+self.n(4)),radius=self.n(2),fill=with_alpha(self.accent,240))
            rr=self.n(4);d.ellipse((end-rr,y+self.n(2)-rr,end+rr,y+self.n(2)+rr),fill=with_alpha(self.accent,255))
        return Image.alpha_composite(im,overlay).convert("RGB")

    def lyric_overlay(self,text):
        n=self.n
        layer=Image.new("RGBA",(self.w,n(105)));d=ImageDraw.Draw(layer)
        width=n(590);size=n(28)
        def wrap(f):
            # Break on whitespace, and wrap unusually long words rather than overflowing.
            lines=[];current=""
            for word in text.split():
                candidate=(current+" "+word).strip()
                if d.textlength(candidate,font=f)<=width:current=candidate;continue
                if current:lines.append(current);current=""
                while word and d.textlength(word,font=f)>width:
                    end=1
                    while end<len(word) and d.textlength(word[:end+1],font=f)<=width:end+=1
                    lines.append(word[:end]);word=word[end:]
                current=word
            if current:lines.append(current)
            return lines
        f=font(size,True);lines=wrap(f)
        while len(lines)>2 and size>n(18):
            size-=1;f=font(size,True);lines=wrap(f)
        lines=lines[:3]
        step=size+n(5)
        top=max(0,(layer.height-len(lines)*step)//2)
        d.rounded_rectangle((n(42),max(0,top-n(5)),self.w-n(42),min(layer.height-1,top+len(lines)*step+n(5))),
                            radius=n(10),fill=(4,6,13,160))
        for i,line in enumerate(lines):
            d.text((self.w/2,top+i*step),line,font=f,anchor="mt",fill=(255,255,255,255),stroke_width=1,stroke_fill=(10,10,20,180))
        return layer

    def visualizer(self,d,feat,strength):
        n=self.n; color=with_alpha(self.accent,230)
        mode=self.s["visualizer"]
        if mode=="bars":
            x0,x1,y=n(60),n(660),n(1118)
            vals=feat["bands"];step=(x1-x0)/len(vals);bw=step*.57
            for i,val in enumerate(vals):
                height=n(3+82*min(1,val*strength))
                x=x0+i*step
                d.rounded_rectangle((x,y-height,x+bw,y),radius=max(1,n(2)),fill=color)
        elif mode=="wave":
            vals=feat["wave"];x0,x1,y=n(60),n(660),n(1078)
            pts=[(x0+i*(x1-x0)/(len(vals)-1),y-n(43)*max(-1,min(1,v*strength))) for i,v in enumerate(vals)]
            d.line(pts,fill=color,width=max(1,n(2.7)),joint="curve")
        elif mode=="ring":
            vals=feat["bands"];x,y=n(360),n(715);radius=n(105+13*min(1,feat["bass"]*strength))
            d.ellipse((x-radius,y-radius,x+radius,y+radius),outline=with_alpha(self.accent,90),width=max(1,n(2)))
            for i,v in enumerate(vals*2):
                a=-math.pi/2+math.tau*i/(len(vals)*2)
                reach=radius+n(4+55*min(1,v*strength))
                d.line((x+radius*math.cos(a),y+radius*math.sin(a),x+reach*math.cos(a),y+reach*math.sin(a)),fill=color,width=max(1,n(3)))

def render_video(image_path: Path, audio_path: Path, features:dict, settings:dict, output:Path, update, cancelled:threading.Event, cover_path:Path|None=None, codec:str|None=None):
    r=Renderer(image_path,settings,cover_path);codec=codec or select_encoder(settings.get("encoder","cpu"));fps=settings["fps"];start=settings["start"];duration=settings["duration"]
    frames=max(1,round(duration*fps)); duration=frames/fps
    output.parent.mkdir(parents=True,exist_ok=True)
    errpath=output.with_suffix(".log")
    cmd=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{r.w}x{r.h}","-r",str(fps),"-i","pipe:0",
         "-ss",str(start),"-i",str(audio_path),"-map","0:v:0","-map","1:a:0","-t",str(duration),
         *encoder_args(codec),"-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart","-threads","4",str(output)]
    with errpath.open("wb") as err:
        process=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=err)
        try:
            for i in range(frames):
                if cancelled.is_set():raise InterruptedError("Exportación cancelada.")
                t=i/fps
                feature=feature_at(features,start+t)
                process.stdin.write(r.frame(t,feature,i/max(1,frames-1),start+t).tobytes())
                if i%max(1,fps//3)==0:update((i+1)/frames*.97)
            process.stdin.close()
            if process.wait(timeout=90):raise RuntimeError("FFmpeg no pudo finalizar: "+errpath.read_text(errors="replace")[-500:])
            update(1)
        except BaseException:
            if process.poll() is None:process.kill()
            process.wait()
            output.unlink(missing_ok=True)
            raise
        finally:
            if process.stdin and not process.stdin.closed:process.stdin.close()
    errpath.unlink(missing_ok=True)
