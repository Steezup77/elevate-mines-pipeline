"""Caption chunking (VO text -> on-screen chunks) and transparent PNG rendering."""
from __future__ import annotations

import math
import os
from typing import List, Tuple

from .spec import FORMATS, Caption, EditSpec

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FONT = os.path.join(HERE, "..", "assets", "Montserrat.ttf")


def chunk_text(text: str, maxc: int = 38, upper: bool = True) -> List[List[str]]:
    """Split a sentence into on-screen chunks of <= ~maxc chars, each 1-2 balanced lines."""
    words = (text.upper() if upper else text).split()
    if not words:
        return []
    total = len(" ".join(words))
    n = max(1, math.ceil(total / maxc))
    target = total / n
    out, cur = [], []
    for w in words:
        if cur and len(" ".join(cur + [w])) > target * 1.12 and len(out) < n - 1:
            out.append(cur)
            cur = [w]
        else:
            cur.append(w)
    out.append(cur)
    # merge tiny chunks (<12 chars) into a neighbour
    j = len(out) - 1
    while j >= 0 and len(out) > 1:
        if len(" ".join(out[j])) < 12:
            k = j + 1 if j + 1 < len(out) else j - 1
            a, b = min(j, k), max(j, k)
            out[a] = out[a] + out[b]
            del out[b]
        j -= 1
    res = []
    for c in out:
        t = " ".join(c)
        if len(t) <= 16 or len(c) == 1:
            res.append([t])
            continue
        best = None
        for k in range(1, len(c)):
            a, b = " ".join(c[:k]), " ".join(c[k:])
            sc = max(len(a), len(b))
            if best is None or sc < best[0]:
                best = (sc, [a, b])
        res.append(best[1])
    return res


def captions_from_segments(segments: List[Tuple[float, float, str]], offset: float,
                           badge_until: float = 0.0, upper: bool = True) -> List[Caption]:
    """segments: (start, end, text) relative to the VO file; offset = VO start on timeline."""
    caps = []
    for a, b, txt in segments:
        ch = chunk_text(txt, upper=upper)
        tot = sum(len(" ".join(c)) for c in ch) or 1
        t = a
        for c in ch:
            d = (b - a) * len(" ".join(c)) / tot
            caps.append(Caption(start=offset + t, end=offset + t + d, lines=c))
            t += d
    return caps


def finalize(caps: List[Caption], badge_until: float = 0.0, hold_gap: float = 0.6) -> List[Caption]:
    caps = sorted(caps, key=lambda c: c.start)
    for i, c in enumerate(caps):
        nx = caps[i + 1].start if i + 1 < len(caps) else c.end + 0.4
        c.end = nx if nx - c.end < hold_gap else c.end + 0.25
        c.badge = c.start < badge_until
    return caps


def _font(path: str, size: int, weight: str):
    from PIL import ImageFont
    f = ImageFont.truetype(path, size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


def render_png(lines: List[str], fmt: str, style, out_path: str, badge_img=None, tracking: int = 2):
    from PIL import Image, ImageDraw, ImageFilter
    W, H = FORMATS[fmt]
    sz = style.caption_size.get(fmt, 56)
    cy = int(H * style.caption_center_y.get(fmt, 0.55))
    f = _font(style.font_file or DEFAULT_FONT, sz, style.weight)
    lh = int(sz * 1.08)
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(txt)
    top = cy - lh * len(lines) // 2
    for k, line in enumerate(lines):
        widths = [d.textlength(ch, font=f) for ch in line]
        x = (W - (sum(widths) + tracking * (len(line) - 1))) / 2
        y = top + k * lh
        for ch, wd in zip(line, widths):
            d.text((x, y), ch, font=f, fill=(255, 255, 255, 255))
            x += wd + tracking
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shadow.putalpha(txt.getchannel("A").point(lambda v: int(v * 0.55)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    im.alpha_composite(shadow, (0, 3))
    im.alpha_composite(txt)
    if badge_img is not None:
        bs = int(W * 0.11) if W > H else int(W * 0.24)
        b = badge_img.resize((bs, bs))
        im.alpha_composite(b, ((W - bs) // 2, max(0, top - bs - int(sz * 0.9))))
    im.save(out_path)
    return out_path


def render_all(spec: EditSpec, out_dir: str) -> dict:
    """Render caption PNGs, letterbox and end cards. Returns {fmt: [paths...], 'extras': {...}}."""
    from PIL import Image, ImageDraw
    os.makedirs(out_dir, exist_ok=True)
    badge = Image.open(spec.style.badge_file).convert("RGBA") if spec.style.badge_file and os.path.exists(spec.style.badge_file) else None
    res = {"extras": {}}
    for fmt in spec.formats:
        paths = []
        for i, c in enumerate(spec.captions):
            p = os.path.join(out_dir, f"{fmt}_cap{i:03d}.png")
            render_png(c.lines, fmt, spec.style, p, badge if c.badge else None)
            paths.append(p)
        res[fmt] = paths
        W, H = FORMATS[fmt]
        ec = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        if badge is not None:
            bs = int(min(W, H) * 0.24)
            ec.alpha_composite(badge.resize((bs, bs)), ((W - bs) // 2, (H - bs) // 2))
        p = os.path.join(out_dir, f"{fmt}_endcard.png")
        ec.save(p)
        res["extras"][f"{fmt}_endcard"] = p
    if "16x9" in spec.formats and spec.style.letterbox:
        W, H = FORMATS["16x9"]
        bar = int(round((H - W / spec.style.letterbox) / 2))
        lb = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(lb)
        d.rectangle((0, 0, W, bar - 1), fill="black")
        d.rectangle((0, H - bar, W, H), fill="black")
        p = os.path.join(out_dir, "16x9_letterbox.png")
        lb.save(p)
        res["extras"]["16x9_letterbox"] = p
    return res
