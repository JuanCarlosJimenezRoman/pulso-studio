import io,json,shutil,subprocess,tempfile,time,unittest,wave
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app,WEB

def silence_wav(seconds=2,rate=22050):
    buffer=io.BytesIO()
    with wave.open(buffer,"wb") as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(rate);f.writeframes(b"\x00\x00"*rate*seconds)
    return buffer.getvalue()

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg requerido")
class ApiTest(unittest.TestCase):
    def test_complete_workflow(self):
        with TestClient(app) as c:
            self.assertEqual(c.get("/").status_code,200)
            self.assertIn("Pulso Studio",c.get("/").text)
            self.assertTrue(c.get("/api/health").json()["ffmpeg"])
            presets=c.get("/api/presets").json()
            self.assertEqual(len(presets),4)
            for p in presets:self.assertEqual(c.get(p["url"]).status_code,200)
            self.assertEqual(c.get("/api/health",headers={"Origin":"https://example.org"}).status_code,403)
            invalid=c.post("/api/audio",files={"file":("bad.mp3",b"not audio","audio/mpeg")})
            self.assertEqual(invalid.status_code,400)
            uploaded=c.post("/api/audio",files={"file":("silencio.wav",silence_wav(),"audio/wav")})
            self.assertEqual(uploaded.status_code,200,uploaded.text)
            data=uploaded.json();self.assertAlmostEqual(data["features"]["duration"],2,places=2)
            self.assertEqual(max(data["features"]["energy"]),0)
            response=c.get(data["url"])
            self.assertEqual(response.status_code,200)
            self.assertIn("audio/mp4",response.headers["content-type"])
            image=c.post("/api/image",files={"file":("fondo.jpg",(WEB/"assets"/"night.jpg").read_bytes(),"image/jpeg")})
            self.assertEqual(image.status_code,200,image.text)
            image=image.json()
            self.assertEqual(c.get(image["url"]).status_code,200)
            self.assertEqual(c.post("/api/export",json={"audio_id":data["id"],"start":1.5,"duration":2}).status_code,400)
            config={"audio_id":data["id"],"image_id":image["id"],"style":"night","title":"Prueba de API","artist":"Pulso","width":720,"fps":24,"duration":1,"start":.5,"visualizer":"wave"}
            started=c.post("/api/export",json=config)
            self.assertEqual(started.status_code,200,started.text)
            job=started.json()["id"]
            for _ in range(150):
                status=c.get("/api/export/"+job).json()
                if status["status"] in ("done","error","cancelled"):break
                time.sleep(.15)
            self.assertEqual(status["status"],"done",status)
            downloaded=c.get(status["download"])
            self.assertEqual(downloaded.status_code,200)
            with tempfile.TemporaryDirectory() as root:
                path=Path(root)/"result.mp4";path.write_bytes(downloaded.content)
                m=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)]))
                self.assertEqual({s["codec_type"] for s in m["streams"]},{"audio","video"})
                self.assertAlmostEqual(float(m["format"]["duration"]),1,places=1)
            # A portable project preserves independent cover, settings and user-supplied timed text.
            cfg={**config,"cover_id":image["id"],"lyrics":[{"time":.5,"text":"Prueba propia"}],"show_lyrics":True,"encoder":"cpu"}
            saved=c.post("/api/project/save",json=cfg)
            self.assertEqual(saved.status_code,200,saved.text[:200] if saved.status_code!=200 else "")
            opened=c.post("/api/project/open",files={"file":("test.pulso",saved.content,"application/zip")})
            self.assertEqual(opened.status_code,200,opened.text[:200])
            restored=opened.json()
            self.assertEqual(restored["settings"]["lyrics"][0]["text"],"Prueba propia")
            self.assertIsNotNone(restored["cover"])
            self.assertNotEqual(restored["audio"]["id"],data["id"])
            batch=c.post("/api/export/batch",json={"clips":[{**cfg,"start":0},{**cfg,"start":1}]})
            self.assertEqual(batch.status_code,200,batch.text[:200])
            bid=batch.json()["id"]
            for _ in range(220):
                result=c.get("/api/export/batch/"+bid).json()
                if result["complete"]:break
                time.sleep(.15)
            self.assertTrue(result["complete"],result)
            self.assertEqual([j["status"] for j in result["jobs"]],["done","done"])
            packaged=c.get(result["download"])
            self.assertEqual(packaged.status_code,200)
            import zipfile
            with zipfile.ZipFile(io.BytesIO(packaged.content)) as z:
                self.assertEqual(len(z.namelist()),2)


if __name__=="__main__":
    unittest.main()
