"""ffmpeg route: renders the spec straight to MP4 with no Adobe app. Used for approval
previews (fast, low-res) and as the fully automatic fallback (full-res).
"""
from __future__ import annotations

import os
import subprocess
from typing import Dict

from ..spec import FORMATS, EditSpec


def _run(args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(" ".join(args[:6]) + " ...\n" + r.stderr[-1500:])


def render(spec: EditSpec, fmt: str, caption_files: Dict, out_path: str, work_dir: str,
           scale: float = 1.0, preset: str = "veryfast", crf: int = 20) -> str:
    W, H = FORMATS[fmt]
    W, H = int(W * scale) // 2 * 2, int(H * scale) // 2 * 2
    fps = spec.fps
    os.makedirs(work_dir, exist_ok=True)
    fill = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps},format=yuv420p,setsar=1"
    segs = []
    for n, s in enumerate(spec.shots):
        p = os.path.join(work_dir, f"seg{n:04d}.mp4")
        dur = s.end - s.start
        if not os.path.exists(p):
            if s.clip is None:
                img = caption_files.get("extras", {}).get(f"{fmt}_endcard")
                if img:
                    _run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", img, "-t", f"{dur:.3f}", "-vf",
                          f"scale={W}:{H},fps={fps},format=yuv420p,setsar=1", "-c:v", "libx264", "-preset", preset, "-crf", str(crf), p])
                else:
                    _run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r={fps}", "-t", f"{dur:.3f}",
                          "-vf", "format=yuv420p,setsar=1", "-c:v", "libx264", "-preset", preset, p])
            else:
                c = spec.clip(s.clip)
                _run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s.src_in:.3f}", "-i", c.path, "-t", f"{dur:.3f}", "-an",
                      "-vf", fill, "-c:v", "libx264", "-preset", preset, "-crf", str(crf), p])
        segs.append(p)
    lst = os.path.join(work_dir, "segs.txt")
    open(lst, "w").write("\n".join(f"file '{p}'" for p in segs))
    base = os.path.join(work_dir, "base.mp4")
    _run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", base])
    # overlay track: captions (+ letterbox for 16x9) as timed PNG concat with alpha
    from PIL import Image
    blank = os.path.join(work_dir, "blank.png")
    Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(blank)
    lb = caption_files.get("extras", {}).get("16x9_letterbox") if fmt == "16x9" else None
    lbim = Image.open(lb).convert("RGBA").resize((W, H)) if lb else None

    def prep(src, k):
        p = os.path.join(work_dir, f"ov_{k}.png")
        im = Image.open(src).convert("RGBA").resize((W, H)) if src else Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if lbim is not None:
            im.alpha_composite(lbim)
        im.save(p)
        return p

    blank2 = prep(None, "blank")
    lines, t = [], 0.0
    for i, c in enumerate(spec.captions):
        if c.start > t:
            lines += [f"file '{blank2}'", f"duration {c.start - t:.3f}"]
        lines += [f"file '{prep(caption_files[fmt][i], i)}'", f"duration {c.end - c.start:.3f}"]
        t = c.end
    lines += [f"file '{blank2}'", f"duration {max(1.0, spec.duration - t + 1):.3f}", f"file '{blank2}'"]
    ovl = os.path.join(work_dir, "overlay.txt")
    open(ovl, "w").write("\n".join(lines))
    capv = os.path.join(work_dir, "overlay.mov")
    _run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", ovl, "-vf", f"fps={fps},format=rgba",
          "-t", f"{spec.duration:.3f}", "-c:v", "qtrle", capv])
    # audio mix
    ins, filt, labels = [], [], []
    vo_iv = spec.vo_intervals()
    for k, a in enumerate(spec.audio):
        c = spec.clip(a.clip)
        ins += ["-i", c.path]
        g = 10 ** (a.gain_db / 20)
        chain = f"[{k + 2}:a]atrim={a.src_in:.3f}:{a.src_out:.3f},asetpts=PTS-STARTPTS"
        if a.role != "vo" and a.duck_under_vo_db:
            lo = 10 ** ((a.gain_db + a.duck_under_vo_db) / 20)
            cond = "+".join(f"between(t+{a.start:.3f},{va - 0.3:.3f},{vb + 0.5:.3f})" for va, vb in vo_iv) or "0"
            chain += f",volume='if({cond},{lo:.4f},{g:.4f})':eval=frame"
        elif g != 1:
            chain += f",volume={g:.4f}"
        ms = int(a.start * 1000)
        chain += f",adelay={ms}|{ms}[a{k}]"
        filt.append(chain)
        labels.append(f"[a{k}]")
    filt.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,alimiter=limit=0.95[aout]")
    fc = ";".join(filt) + ";[0:v][1:v]overlay=0:0[v]"
    _run(["ffmpeg", "-v", "error", "-y", "-i", base, "-i", capv, *ins, "-filter_complex", fc, "-map", "[v]", "-map", "[aout]",
          "-t", f"{spec.duration:.3f}", "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-c:a", "aac", "-b:a", "192k",
          "-movflags", "+faststart", out_path])
    return out_path
