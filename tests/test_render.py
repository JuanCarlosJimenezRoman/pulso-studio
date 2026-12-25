import unittest,tempfile,threading,subprocess,shutil
from pathlib import Path
import numpy as np
from app.analysis import analyze_samples,RATE
from app.render import Renderer,render_video,ASSETS

SETTINGS=dict(style="anime",accent="#f5abbd",width=720,fps=24,visualizer="bars",motion=45,
              sensitivity=1,particles=True,grade=True,title_card=True,progress=True,
              title="Prueba",artist="Pulso",start=0,duration=1)
class RenderTests(unittest.TestCase):
    def test_shapes(self):
        renderer=Renderer(ASSETS/"anime.jpg",SETTINGS)
        low={"energy":0,"bass":0,"beat":0,"bands":[0]*32,"wave":[0]*40}
        high={"energy":1,"bass":1,"beat":1,"bands":[.9]*32,"wave":[.7,-.7]*20}
        a=np.asarray(renderer.frame(.5,low,.5))
        b=np.asarray(renderer.frame(.5,high,.5))
        self.assertEqual(a.shape,(1280,720,3))
        self.assertGreater(float(np.abs(a.astype(float)-b).mean()),.1)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg requerido")
    def test_export_silent_clip(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);wav=root/"silence.wav";out=root/"out.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anullsrc=r=22050:cl=mono","-t","1",str(wav)],check=True)
            f=analyze_samples(np.zeros(RATE,dtype=np.float32))
            render_video(ASSETS/"anime.jpg",wav,f,SETTINGS,out,lambda _:None,threading.Event())
            import json
            meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(out)]))
            video=next(s for s in meta["streams"] if s["codec_type"]=="video")
            audio=next(s for s in meta["streams"] if s["codec_type"]=="audio")
            self.assertEqual((video["width"],video["height"]),(720,1280))
            self.assertEqual(video["codec_name"],"h264")
            self.assertEqual(audio["codec_name"],"aac")
            self.assertAlmostEqual(float(meta["format"]["duration"]),1,places=1)
if __name__=="__main__":
    unittest.main()
