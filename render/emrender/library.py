"""Footage library: index a folder, tag clips, find goal moments, make contact sheets.

Tags come from three places, later ones win:
  1. filename rules (RULES below, extend per brand in the job config)
  2. optional vision tagging of contact sheets (any OpenAI-compatible vision endpoint)
  3. a hand-edited ``tags.json`` next to the footage: {"<file name>": {"tags": [...], "exclude": true, "in": 3.2}}
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional

VIDEO_EXT = (".mp4", ".mov", ".mxf", ".m4v")

RULES = [  # (regex on file name, tag)
    (r"goal", "goal"), (r"trophy|lift|winner|podium|award", "trophy"), (r"celebr", "celebration"),
    (r"fan|supporter|crowd|ultras", "fans"), (r"stadium|cityprofile|hostcity|aerial|drone|dji", "stadium"),
    (r"tunnel|walkout|lineup", "tunnel"), (r"ref", "referee"), (r"grassroot|kids|youth|school|hattrick", "grassroots"),
    (r"draw_|ceremony|congress", "ceremony"), (r"sustainab", "sustainability"), (r"women|uwcl|weuro|wucl", "women"),
    (r"training|accessday|shoot", "training"), (r"post[-_ ]?match", "postmatch"), (r"pre[-_ ]?match", "prematch"),
    (r"1sthalf|2ndhalf|_1st_half|_2nd_half|match", "match"),
]
EXCLUDE = [r"^ytdown|^ytmp3|youtube", r"firefly", r"\(1080p\)", r"^download"]   # rights-unclear by default


def ffprobe(path: str) -> dict:
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height,r_frame_rate:format=duration", "-of", "json", path],
                                  capture_output=True, text=True, timeout=60).stdout or "{}")
    st = (j.get("streams") or [{}])[0]
    num, _, den = (st.get("r_frame_rate") or "25/1").partition("/")
    return {"duration": float(j.get("format", {}).get("duration", 0) or 0), "width": st.get("width", 0),
            "height": st.get("height", 0), "fps": round(float(num) / float(den or 1), 3)}


def rule_tags(name: str, rules=RULES) -> List[str]:
    n = name.lower()
    return sorted({t for rx, t in rules if re.search(rx, n)})


def index_folder(folder: str, out_json: Optional[str] = None, workers: int = 6, rules=RULES) -> List[dict]:
    files = sorted(f for f in os.listdir(folder) if f.lower().endswith(VIDEO_EXT) and not f.startswith("._"))

    def one(f):
        p = os.path.join(folder, f)
        try:
            m = ffprobe(p)
        except Exception as e:
            return {"file": f, "path": p, "error": str(e)}
        excl = any(re.search(rx, f.lower()) for rx in EXCLUDE)
        return {"file": f, "path": p, **m, "tags": rule_tags(f, rules), "exclude": excl}

    with ThreadPoolExecutor(workers) as ex:
        items = list(ex.map(one, files))
    tag_file = os.path.join(folder, "tags.json")
    if os.path.exists(tag_file):
        over = json.load(open(tag_file))
        for it in items:
            o = over.get(it["file"])
            if o:
                if "tags" in o:
                    it["tags"] = sorted(set(o["tags"]))
                for k in ("exclude", "in", "goal_at", "note"):
                    if k in o:
                        it[k] = o[k]
    if out_json:
        json.dump(items, open(out_json, "w"), indent=1)
    return items


def goal_moment(path: str, window: float = 3.0) -> Optional[float]:
    """Seconds into the clip where crowd noise rises fastest = just after the ball goes in."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    if not raw:
        return None
    a = np.frombuffer(raw, dtype=np.int16).astype(float)
    e = np.sqrt(np.convolve(a ** 2, np.ones(8000) / 8000, "same"))[::800]
    e = np.convolve(e, np.ones(10) / 10, "same")
    k = int(window * 10)
    if len(e) <= k + 1:
        return None
    d = e[k:] - e[:-k]
    return round((int(np.argmax(d)) + k) / 10.0, 1)


def contact_sheets(items: List[dict], out_dir: str, cols: int = 8, rows: int = 7, w: int = 240) -> List[str]:
    """One mid-frame per clip, labelled with its index, for review or vision tagging."""
    from PIL import Image, ImageDraw
    os.makedirs(out_dir, exist_ok=True)
    h = w * 9 // 16
    thumbs = []
    for i, it in enumerate(items):
        if it.get("error"):
            continue
        tp = os.path.join(out_dir, f"t{i:04d}.jpg")
        if not os.path.exists(tp):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(it["duration"] * 0.5), "-i", it["path"],
                            "-frames:v", "1", "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", tp])
        if os.path.exists(tp):
            thumbs.append((i, tp))
    sheets = []
    per = cols * rows
    for s in range(0, len(thumbs), per):
        im = Image.new("RGB", (cols * w, rows * h), "black")
        d = ImageDraw.Draw(im)
        for n, (i, tp) in enumerate(thumbs[s:s + per]):
            x, y = (n % cols) * w, (n // cols) * h
            im.paste(Image.open(tp).convert("RGB"), (x, y))
            d.rectangle([x, y, x + 34, y + 14], fill="black")
            d.text((x + 3, y + 1), str(i), fill="yellow")
        p = os.path.join(out_dir, f"sheet{s // per:02d}.jpg")
        im.save(p, quality=80)
        sheets.append(p)
    return sheets


def vision_tag(sheet_path: str, index_range: range, vocab: List[str], endpoint: Optional[str] = None,
               api_key: Optional[str] = None, model: Optional[str] = None) -> Dict[int, List[str]]:
    """Ask a vision model to tag each numbered cell of a contact sheet. Optional; needs an
    OpenAI-compatible /chat/completions endpoint (EM_VLM_URL, EM_VLM_KEY, EM_VLM_MODEL)."""
    import base64
    import urllib.request
    endpoint = endpoint or os.environ.get("EM_VLM_URL")
    api_key = api_key or os.environ.get("EM_VLM_KEY")
    model = model or os.environ.get("EM_VLM_MODEL", "gpt-4o-mini")
    if not endpoint:
        return {}
    img = base64.b64encode(open(sheet_path, "rb").read()).decode()
    prompt = ("Each cell is labelled with a yellow number. For every number, return the tags that fit from this list: "
              + ", ".join(vocab) + ". Also add 'text_overlay' if burned-in subtitles or graphics are visible, and "
              "'identifiable_player' if a famous player's face is the subject. Reply as JSON {\"<number>\": [tags]} only.")
    body = {"model": model, "messages": [{"role": "user", "content": [
        {"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + img}}]}],
        "response_format": {"type": "json_object"}}
    req = urllib.request.Request(endpoint.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    txt = json.load(urllib.request.urlopen(req, timeout=120))["choices"][0]["message"]["content"]
    out = {}
    for k, v in json.loads(txt).items():
        if k.isdigit() and int(k) in index_range:
            out[int(k)] = [t for t in v if isinstance(t, str)]
    return out
