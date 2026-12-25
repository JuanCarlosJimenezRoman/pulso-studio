"""Detect usable hardware encoding, not simply the presence of a listed encoder."""
from functools import lru_cache
import shutil
import subprocess

@lru_cache(maxsize=1)
def nvenc_available():
    if not shutil.which("ffmpeg"):return False
    try:
        r=subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","color=c=black:s=128x128:r=24",
                          "-frames:v","1","-c:v","h264_nvenc","-pix_fmt","yuv420p","-f","null","-"],
                         capture_output=True,timeout=12)
        return r.returncode==0
    except (OSError,subprocess.SubprocessError):return False

def select_encoder(preference):
    if preference in ("auto","nvidia") and nvenc_available():return "h264_nvenc"
    return "libx264"

def encoder_args(codec):
    if codec=="h264_nvenc":
        return ["-c:v","h264_nvenc","-preset","p4","-rc","vbr","-cq","20","-b:v","0"]
    return ["-c:v","libx264","-preset","veryfast","-crf","19"]
