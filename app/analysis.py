"""Análisis temporal del audio subido; las mismas características alimentan preview y exportación."""
from __future__ import annotations
import subprocess
from pathlib import Path
import numpy as np

RATE = 22050
FEATURE_FPS = 30
BANDS = 32
WAVE_POINTS = 40
MAX_AUDIO_SECONDS = 900


def decode_audio(path: Path) -> np.ndarray:
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vn",
         "-t", str(MAX_AUDIO_SECONDS + 1), "-ac", "1", "-ar", str(RATE),
         "-f", "f32le", "pipe:1"],
        capture_output=True, check=True, timeout=120,
    )
    samples = np.frombuffer(result.stdout, dtype="<f4").copy()
    if not len(samples):
        raise ValueError("El archivo no contiene audio.")
    if len(samples) > MAX_AUDIO_SECONDS * RATE:
        raise ValueError("La canción supera el límite de 15 minutos.")
    return samples


def estimate_bpm(flux: np.ndarray, fps: int = FEATURE_FPS) -> dict | None:
    """Autocorrelation of onsets; a tempo candidate, not a beat grid."""
    x=np.asarray(flux,dtype=float)
    if len(x)<fps*8 or np.max(x,initial=0)<.003 or np.count_nonzero(x>np.max(x)*.18)<5:return None
    x=np.maximum(0,x-np.percentile(x,55));x-=x.mean()
    lo=max(2,round(fps*60/200));hi=min(len(x)//3,round(fps*60/60))
    scores=[]
    for lag in range(lo,hi+1):
        a,b=x[:-lag],x[lag:]
        score=float(np.dot(a,b)/(np.linalg.norm(a)*np.linalg.norm(b)+1e-12))
        scores.append((lag,score))
    if not scores:return None
    best=max(v for _,v in scores)
    if best<.18:return None
    # Prefer earliest strong peak; alternate half/double time can still be plausible.
    peaks=[(lag,v) for i,(lag,v) in enumerate(scores)
           if v>=best*.92 and (i==0 or v>=scores[i-1][1]) and (i==len(scores)-1 or v>=scores[i+1][1])]
    lag,score=min(peaks,key=lambda p:p[0]) if peaks else max(scores,key=lambda p:p[1])
    return {"bpm":round(60*fps/lag,1),"confidence":round(max(0,min(1,score)),2)}


def analyze_samples(samples: np.ndarray, rate: int = RATE, fps: int = FEATURE_FPS) -> dict:
    samples = np.nan_to_num(np.asarray(samples, dtype=np.float32))
    duration = len(samples) / rate
    n = max(1, int(np.ceil(duration * fps)))
    fft_size = 2048
    window = np.hanning(fft_size).astype(np.float32)
    pad = np.pad(samples, (fft_size // 2, fft_size))
    freqs = np.fft.rfftfreq(fft_size, 1 / rate)
    edges = np.geomspace(35, min(rate * .48, 10000), BANDS + 1)
    masks = [np.flatnonzero((freqs >= a) & (freqs < b)) for a, b in zip(edges[:-1], edges[1:])]
    # Low frequencies sometimes share an FFT bin; choose the nearest rather than an empty band.
    masks = [m if len(m) else np.array([np.argmin(np.abs(freqs - np.sqrt(a*b)))])
             for m, a, b in zip(masks, edges[:-1], edges[1:])]
    spectrum = np.zeros((n, BANDS), np.float32)
    wave = np.zeros((n, WAVE_POINTS), np.float32)
    rms = np.zeros(n, np.float32)
    hop = max(1, int(rate / fps))
    for i in range(n):
        center = min(len(samples)-1, round((i + .5) * rate / fps))
        chunk = pad[center:center+fft_size]
        mag = np.abs(np.fft.rfft(chunk * window)) / (window.sum() / 2)
        spectrum[i] = [np.max(mag[m]) for m in masks]
        rms[i] = np.sqrt(np.mean(chunk**2))
        segment = pad[center+fft_size//2-hop//2:center+fft_size//2+hop//2]
        if len(segment):
            indices = np.linspace(0, len(segment)-1, WAVE_POINTS).astype(int)
            wave[i] = segment[indices]
    rms_reference = max(.005, float(np.percentile(rms, 95)))
    energy = np.clip(rms / rms_reference, 0, 1)
    ref = max(.004, float(np.percentile(spectrum, 99.5)))
    db = 20 * np.log10(np.maximum(spectrum, 1e-8) / ref)
    bands = np.clip((db+52)/52, 0, 1) * np.clip(energy[:,None]*3, 0, 1)
    wave = np.clip(wave / max(.01, float(np.percentile(np.abs(samples), 98))), -1, 1)
    bass = bands[:, :8].mean(axis=1)
    # Onset strength: positive spectral flux, with an absolute floor for silence.
    flux = np.maximum(0, np.diff(bands, axis=0, prepend=bands[:1])).mean(axis=1)
    positive = flux[flux>0]
    onset_ref = max(.025, float(np.percentile(positive, 93)) if len(positive) else .025)
    beat = np.clip(flux / onset_ref, 0, 1) * np.clip(energy*4,0,1)
    # Attack/release smoothing makes the effect feel musical without hiding transients.
    for i in range(1,n):
        bands[i] = np.maximum(bands[i], bands[i-1]*.64)
        beat[i] = max(beat[i], beat[i-1]*.54)
    tempo = estimate_bpm(flux,fps)
    timeline = [round(float(x.max()),3) for x in np.array_split(energy,min(180,n))]
    return {
        "duration": round(duration, 5), "fps": fps, "bandCount": BANDS, "tempo":tempo,
        "energy": np.round(energy,3).tolist(), "bass": np.round(bass,3).tolist(),
        "beat": np.round(beat,3).tolist(), "bands": np.round(bands,3).tolist(),
        "wave": np.round(wave,3).tolist(), "timeline": timeline,
    }


def feature_at(features: dict, second: float) -> dict:
    i = min(len(features["energy"])-1, max(0, int(second * features["fps"])))
    return {k:features[k][i] for k in ("energy","bass","beat","bands","wave")}
