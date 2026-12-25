import unittest,tempfile,zipfile,io,json
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from app.analysis import estimate_bpm
from app.lyrics import active_lyric,normalize_lyrics
from app.encoder import select_encoder,encoder_args
from app.comfy import build_workflow,generate
from app.projects import write_project,read_project
from app.render import Renderer,ASSETS

class FeaturesV02(unittest.TestCase):
    def test_tempo_estimate(self):
        flux=np.zeros(30*16);flux[::15]=1
        self.assertAlmostEqual(estimate_bpm(flux)["bpm"],120,places=1)
        self.assertIsNone(estimate_bpm(np.zeros(30*16)))
    def test_lyrics_absolute_times_and_clear(self):
        lines=normalize_lyrics([{"time":10,"text":"Línea B"},{"time":5,"text":"Línea A"},{"time":12,"text":""}])
        self.assertEqual(active_lyric(lines,4.99),"")
        self.assertEqual(active_lyric(lines,5),"Línea A")
        self.assertEqual(active_lyric(lines,11),"Línea B")
        self.assertEqual(active_lyric(lines,12),"")
    def test_encoder_fallback(self):
        with patch("app.encoder.nvenc_available",return_value=False):
            self.assertEqual(select_encoder("auto"),"libx264")
            self.assertEqual(select_encoder("nvidia"),"libx264")
        with patch("app.encoder.nvenc_available",return_value=True):
            self.assertEqual(select_encoder("auto"),"h264_nvenc")
            self.assertEqual(select_encoder("cpu"),"libx264")
        self.assertIn("h264_nvenc",encoder_args("h264_nvenc"))
    def test_comfy_workflow_and_mock_exchange(self):
        graph=build_workflow("anime","Paisaje original","example.safetensors",123)
        self.assertEqual(graph["1"]["inputs"]["ckpt_name"],"example.safetensors")
        self.assertEqual(graph["4"]["inputs"]["height"],896)
        self.assertIn("Paisaje original",graph["2"]["inputs"]["text"])
        def fake_call(path,payload=None,**kwargs):
            if path.startswith("/object_info"):return json.dumps({"CheckpointLoaderSimple":{"input":{"required":{"ckpt_name":[["example.safetensors"]]}}}}).encode()
            if path=="/prompt":
                self.assertEqual(payload["prompt"]["5"]["inputs"]["seed"],123)
                return b'{"prompt_id":"pid"}'
            if path=="/history/pid":return b'{"pid":{"outputs":{"7":{"images":[{"filename":"out.png","subfolder":"","type":"output"}]}}}}'
            if path.startswith("/view?"):return b"test-image"
            self.fail(path)
        with patch("app.comfy.call",side_effect=fake_call):
            result,seed=generate("anime","Paisaje original","example.safetensors",123)
            self.assertEqual((result,seed),(b"test-image",123))
    def test_project_roundtrip_and_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);source=r/"audio";source.write_bytes(b"test")
            output=r/"project.pulso";target=r/"restore";target.mkdir()
            write_project(output,{"audio_id":"old","cover_id":"old","title":"Mi proyecto"},source,"audio.wav",ASSETS/"anime.jpg",ASSETS/"night.jpg")
            manifest=read_project(output,target)
            self.assertEqual(manifest["settings"],{"title":"Mi proyecto"})
            self.assertEqual((target/"audio.bin").read_bytes(),b"test")
            self.assertTrue((target/"cover.jpg").exists())
            bad=r/"bad.pulso"
            with zipfile.ZipFile(bad,"w") as z:
                z.writestr("manifest.json","{}");z.writestr("audio.bin","x");z.writestr("../outside","unsafe")
            with self.assertRaises(ValueError):read_project(bad,target)
            self.assertFalse((r/"outside").exists())
    def test_cover_and_lyrics_render(self):
        settings=dict(style="anime",accent="#f5abbd",width=720,fps=24,visualizer="bars",motion=0,sensitivity=1,particles=False,grade=False,title_card=True,progress=False,title="Test",artist="",start=0,duration=10,show_lyrics=True,lyrics=[{"time":5,"text":"Línea de prueba original"}])
        feat={"energy":0,"bass":0,"beat":0,"bands":[0]*32,"wave":[0]*40}
        renderer=Renderer(ASSETS/"anime.jpg",settings,ASSETS/"night.jpg")
        before=np.asarray(renderer.frame(0,feat,0,4))
        after=np.asarray(renderer.frame(0,feat,0,5))
        self.assertGreater(float(np.abs(after[820:925].astype(float)-before[820:925]).mean()),.1)
        standard=Renderer(ASSETS/"anime.jpg",settings)
        original=np.asarray(standard.frame(0,feat,0,4))
        self.assertGreater(float(np.abs(original[932:1006,60:134].astype(float)-before[932:1006,60:134]).mean()),.1)
