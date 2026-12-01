"""EditSpec: the single description of an edit that every route reads.

One spec -> Premiere XML, After Effects JSX, ffmpeg render. Times are seconds on the
sequence timeline unless the name says otherwise (``src_in`` = seconds into the source file).
Paths are as the *editing machine* sees them (the Mac), because Premiere/AE open them there.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import List, Optional

FORMATS = {"16x9": (1920, 1080), "9x16": (1080, 1920), "1x1": (1080, 1080), "4x5": (1080, 1350)}


@dataclass
class Clip:
    """A source media file (footage, music, VO)."""
    id: str
    path: str                 # absolute path on the editing machine
    duration: float
    width: int = 0
    height: int = 0
    fps: float = 25.0
    tags: List[str] = field(default_factory=list)


@dataclass
class Shot:
    clip: Optional[str]       # Clip.id, or None for black / end card
    start: float
    end: float
    src_in: float = 0.0
    tag: str = ""
    note: str = ""            # why it was chosen (match cut, VO line, ...)


@dataclass
class AudioItem:
    clip: str
    start: float              # timeline seconds
    src_in: float
    src_out: float
    role: str = "music"       # music | vo | sfx
    gain_db: float = 0.0
    duck_under_vo_db: float = 0.0   # music only: level while VO is speaking


@dataclass
class Caption:
    start: float
    end: float
    lines: List[str]
    badge: bool = False


@dataclass
class Marker:
    time: float
    name: str


@dataclass
class Style:
    font: str = "Montserrat"
    font_file: str = ""       # optional TTF for PNG captions / ffmpeg
    weight: str = "ExtraBold"
    caption_case: str = "upper"
    caption_size: dict = field(default_factory=lambda: {"16x9": 58, "9x16": 54, "1x1": 56, "4x5": 56})
    caption_center_y: dict = field(default_factory=lambda: {"16x9": 0.555, "9x16": 0.552, "1x1": 0.6, "4x5": 0.6})
    letterbox: Optional[float] = 2.40   # aspect for 16x9 bars track, None = off
    badge_file: str = ""      # brand mark shown over the first captions + end card
    endcard: bool = True


@dataclass
class EditSpec:
    id: str
    brand: str
    fps: int = 25
    formats: List[str] = field(default_factory=lambda: ["16x9", "9x16"])
    duration: float = 0.0
    clips: List[Clip] = field(default_factory=list)
    shots: List[Shot] = field(default_factory=list)
    audio: List[AudioItem] = field(default_factory=list)
    captions: List[Caption] = field(default_factory=list)
    markers: List[Marker] = field(default_factory=list)
    style: Style = field(default_factory=Style)
    meta: dict = field(default_factory=dict)

    # ---- helpers
    def clip(self, cid: str) -> Clip:
        for c in self.clips:
            if c.id == cid:
                return c
        raise KeyError(cid)

    def vo_intervals(self):
        return [(a.start, a.start + (a.src_out - a.src_in)) for a in self.audio if a.role == "vo"]

    def validate(self) -> List[str]:
        errs = []
        ids = {c.id for c in self.clips}
        last = 0.0
        for i, s in enumerate(sorted(self.shots, key=lambda s: s.start)):
            if s.clip is not None and s.clip not in ids:
                errs.append(f"shot {i}: unknown clip {s.clip}")
            if s.end <= s.start:
                errs.append(f"shot {i}: end <= start")
            if abs(s.start - last) > 1e-3:
                errs.append(f"shot {i}: gap/overlap at {last:.3f} -> {s.start:.3f}")
            if s.clip is not None and s.clip in ids:
                c = self.clip(s.clip)
                if s.src_in + (s.end - s.start) > c.duration + 1e-3:
                    errs.append(f"shot {i}: runs past end of {c.id}")
            last = s.end
        for a in self.audio:
            if a.clip not in ids:
                errs.append(f"audio: unknown clip {a.clip}")
        for f in self.formats:
            if f not in FORMATS:
                errs.append(f"unknown format {f}")
        return errs

    # ---- io
    def to_json(self, path: Optional[str] = None) -> str:
        s = json.dumps(asdict(self), indent=1)
        if path:
            open(path, "w").write(s)
        return s

    @classmethod
    def from_dict(cls, d: dict) -> "EditSpec":
        d = dict(d)
        d["clips"] = [Clip(**c) for c in d.get("clips", [])]
        d["shots"] = [Shot(**s) for s in d.get("shots", [])]
        d["audio"] = [AudioItem(**a) for a in d.get("audio", [])]
        d["captions"] = [Caption(**c) for c in d.get("captions", [])]
        d["markers"] = [Marker(**m) for m in d.get("markers", [])]
        d["style"] = Style(**d.get("style", {}))
        return cls(**d)

    @classmethod
    def load(cls, path: str) -> "EditSpec":
        return cls.from_dict(json.load(open(path)))
