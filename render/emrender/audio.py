"""Music + voiceover analysis: beat grid, seamless music shortening, VO phrase timing, transcription."""
from __future__ import annotations

import json
import os
import re
import subprocess
from typing import List, Optional, Tuple

import numpy as np


def probe_duration(path: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


# ---------------------------------------------------------------- music
def analyse_music(path: str, sr: int = 22050) -> dict:
    """Beat times, tempo, hard stops (silences) and loudness per second."""
    import librosa
    y, sr = librosa.load(path, sr=sr)
    tempo, bf = librosa.beat.beat_track(y=y, sr=sr)
    beats = librosa.frames_to_time(bf, sr=sr)
    rms = librosa.feature.rms(y=y, hop_length=512)[0]
    t = librosa.frames_to_time(np.arange(len(rms)), sr=sr)
    quiet = t[rms < 0.01 * rms.max()]
    stops = []
    if len(quiet):
        for g in np.split(quiet, np.where(np.diff(quiet) > 0.1)[0] + 1):
            if len(g) and 0.5 < g[0] < len(y) / sr - 1 and g[-1] - g[0] >= 0.15:
                stops.append((round(float(g[0]), 2), round(float(g[-1]), 2)))
    end_audible = float(t[np.where(rms > 0.02 * rms.max())[0][-1]]) if (rms > 0.02 * rms.max()).any() else len(y) / sr
    return {"tempo": float(np.atleast_1d(tempo)[0]), "beats": [round(float(b), 4) for b in beats],
            "stops": stops, "duration": len(y) / sr, "end_audible": round(end_audible, 2),
            "_features": (y, sr, bf)}


def find_splice(path: str, target: float, tol: float = 5.0, window: int = 8, analysis: Optional[dict] = None):
    """Shorten a track to ~target seconds by jumping from beat A to a later beat B that sounds the same.

    Keeps the intro and the natural ending. Returns dict(a, b, total, score) or None if the track
    is already short enough.
    """
    import librosa
    an = analysis or analyse_music(path)
    y, sr, bf = an["_features"]
    end = an["end_audible"]
    if end <= target + tol:
        return None
    bt = librosa.frames_to_time(bf, sr=sr)
    C = librosa.feature.chroma_cqt(y=y, sr=sr)
    M = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13)
    F = np.vstack([librosa.util.normalize(librosa.util.sync(C, bf), axis=0),
                   librosa.util.normalize(librosa.util.sync(M, bf), axis=0)])
    n = F.shape[1]
    best = None
    for i in range(window, n - window):
        for j in range(i + 1, n - window):
            total = bt[i] + (end - bt[j])
            if not (target - tol <= total <= target + tol):
                continue
            a, b = F[:, i - window:i + window], F[:, j - window:j + window]
            s = float(np.mean(np.sum(a * b, axis=0) / (np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0) + 1e-9)))
            s -= abs(total - target) * 0.002          # prefer closer to target
            if best is None or s > best["score"]:
                best = {"a": round(float(bt[i]), 3), "b": round(float(bt[j]), 3), "total": round(float(total), 2), "score": round(s, 4)}
    return best


# ---------------------------------------------------------------- voiceover
def speech_segments(path: str, noise_db: int = -38, min_silence: float = 0.3) -> List[Tuple[float, float]]:
    """Phrase boundaries from silences (no model needed)."""
    log = subprocess.run(["ffmpeg", "-i", path, "-af", f"silencedetect=n={noise_db}dB:d={min_silence}", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    ss = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    se = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    dur = probe_duration(path)
    starts = [0.0] + se
    ends = ss + [dur]
    return [(round(a, 2), round(b, 2)) for a, b in zip(starts, ends) if b - a >= 0.25]


def transcribe(path: str, model_dir: Optional[str] = None) -> List[Tuple[float, float, str]]:
    """Phrase-level transcript using sherpa-onnx Whisper (offline). Falls back to empty text.

    model_dir: folder with *-encoder*.onnx, *-decoder*.onnx, *-tokens.txt
    (e.g. sherpa-onnx-whisper-small.en from the k2-fsa/sherpa-onnx GitHub releases).
    """
    segs = speech_segments(path)
    model_dir = model_dir or os.environ.get("EM_WHISPER_DIR", "")
    if not model_dir or not os.path.isdir(model_dir):
        return [(a, b, "") for a, b in segs]
    import glob
    import soundfile as sf
    import sherpa_onnx
    enc = sorted(glob.glob(os.path.join(model_dir, "*encoder*.onnx")))[-1]
    dec = sorted(glob.glob(os.path.join(model_dir, "*decoder*.onnx")))[-1]
    tok = glob.glob(os.path.join(model_dir, "*tokens.txt"))[0]
    rec = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=enc, decoder=dec, tokens=tok, num_threads=4)
    wav = path + ".16k.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", "16000", wav], check=True)
    y, sr = sf.read(wav)
    out = []
    for a, b in segs:
        s = rec.create_stream()
        s.accept_waveform(sr, y[int(max(0, a - 0.05) * sr):int((b + 0.1) * sr)].astype(np.float32))
        rec.decode_stream(s)
        out.append((a, b, s.result.text.strip()))
    try:
        os.remove(wav)
    except OSError:
        pass
    return out


def load_or_transcribe(path: str, cache_json: Optional[str] = None, model_dir: Optional[str] = None,
                       script: Optional[str] = None):
    """Order of preference: a hand-corrected ``<vo>.transcript.json`` next to the file, then a script
    passed in the job (or a ``<vo>.txt`` next to the file) aligned to the speech, then offline Whisper."""
    cache_json = cache_json or os.path.splitext(path)[0] + ".transcript.json"
    if os.path.exists(cache_json):
        return [tuple(x) for x in json.load(open(cache_json))]
    txt = os.path.splitext(path)[0] + ".txt"
    if not script and os.path.exists(txt):
        script = open(txt).read()
    if script:
        return align_script(path, script)
    segs = transcribe(path, model_dir)
    try:
        json.dump(segs, open(cache_json, "w"), indent=1)
    except OSError:
        pass
    return segs


def align_script(path: str, script: str) -> List[Tuple[float, float, str]]:
    """Line up a known script with the speech in a VO file (no transcription model needed).

    Sentences/clauses are spread over the detected speech phrases in proportion to their length,
    so caption timing follows the real pauses. Accurate when the read matches the script.
    """
    segs = speech_segments(path)
    pieces = [p.strip() for p in re.split(r"(?<=[.!?;:,])\s+|\n+", script) if p.strip()]
    if not segs or not pieces:
        return []
    speech = [(a, b) for a, b in segs]
    total_t = sum(b - a for a, b in speech)
    total_c = sum(len(p) for p in pieces)
    # map cumulative character position -> time through the speech segments
    def t_at(frac):
        target = frac * total_t
        acc = 0.0
        for a, b in speech:
            if acc + (b - a) >= target - 1e-9:
                return a + (target - acc)
            acc += b - a
        return speech[-1][1]
    gaps = [(speech[i][1], speech[i + 1][0]) for i in range(len(speech) - 1)]
    out, c = [], 0
    for p in pieces:
        a = t_at(c / total_c)
        c += len(p)
        b = t_at(c / total_c)
        out.append([a, b, p])
    # snap each boundary to the nearest pause when it is close (caption ends as the voice stops)
    for i in range(len(out) - 1):
        bt = out[i][1]
        if not gaps:
            break
        g = min(gaps, key=lambda g: min(abs(bt - g[0]), abs(bt - g[1])))
        if min(abs(bt - g[0]), abs(bt - g[1])) < 1.0 and out[i][0] < g[0] and g[1] < out[i + 1][1]:
            out[i][1], out[i + 1][0] = g[0], g[1]
    return [(round(a, 2), round(b, 2), t) for a, b, t in out]
