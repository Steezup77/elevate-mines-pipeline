"""Auto-planner: footage library + music + voiceovers (+ job rules) -> EditSpec.

This is the automated version of the hand-built UEFA "What we do" edit:
VO lines drive which kind of shot appears, cuts land on the beat, the music is shortened
seamlessly to fit, music-only breaks become goal/celebration montages, captions follow the VO.
Everything the planner decides is written into the spec, so it can be reviewed or hand-edited
before any route (Premiere / After Effects / ffmpeg) builds from it.
"""
from __future__ import annotations

import json
import os
import random
import re
from typing import Dict, List, Optional

import numpy as np

from . import audio as A
from . import captions as C
from . import library as L
from .spec import AudioItem, Clip, EditSpec, Marker, Shot, Style

DEFAULT_TOPICS = [  # VO keywords -> preferred shot tags (first match wins). Extend per job.
    {"match": r"referee|official", "tags": ["referee"]},
    {"match": r"grassroot|kids|children|youth|school|local", "tags": ["grassroots", "training"]},
    {"match": r"fan|support|everyone|diversity|inclusion|people", "tags": ["fans"]},
    {"match": r"women|gender|equality", "tags": ["women"]},
    {"match": r"sustainab|environment|social responsib", "tags": ["sustainability", "grassroots"]},
    {"match": r"club|licens|financial", "tags": ["tunnel", "prematch", "stadium"]},
    {"match": r"competition|champions|euro|league|trophy|win", "tags": ["trophy", "celebration", "stadium"]},
    {"match": r"goal|score", "tags": ["goal", "celebration"]},
    {"match": r"stadium|venue|facilit", "tags": ["stadium"]},
    {"match": r"doping|fixing|integrity|corrupt", "tags": ["tunnel", "stadium"], "avoid": ["identifiable_player"]},
]
DEFAULT_ROTATION = ["stadium", "fans", "match", "grassroots", "celebration"]


class Timeline:
    """Beat grid on the *sequence* timeline after any music splice."""

    def __init__(self, beats: List[float], splice: Optional[dict]):
        b = np.array(beats)
        if splice:
            a, s = splice["a"], splice["b"]
            b = np.concatenate([b[b < a], b[b >= s] - s + a])
        self.beats = b

    def snap(self, t: float) -> float:
        if not len(self.beats):
            return t
        return float(self.beats[np.argmin(abs(self.beats - t))])

    def beat_len(self) -> float:
        return float(np.median(np.diff(self.beats))) if len(self.beats) > 2 else 0.5


def _pick(pool: List[dict], want: List[str], used: Dict[str, int], recent: List[str], avoid_tags: List[str],
          min_len: float, rng: random.Random, last_tag: Optional[str]) -> Optional[dict]:
    best, best_score = None, -1e9
    for it in pool:
        if it["duration"] < min_len + 0.2 or any(t in it.get("tags", []) for t in avoid_tags):
            continue
        if it["file"] in recent[-3:]:
            continue
        if it["file"] in recent:   # softer penalty the longer ago it was used
            ago = len(recent) - 1 - max(i for i, f in enumerate(recent) if f == it["file"])
            score_recent = 14.0 * max(0.0, 1 - ago / 25.0)
        else:
            score_recent = 0.0
        tags = it.get("tags", [])
        hit = [w for w in want if w in tags]
        score = (10 - want.index(hit[0])) * 3 if hit else 0
        score -= used.get(it["file"], 0) * 4 + score_recent
        if last_tag and last_tag in tags and not hit:
            score -= 3
        score += rng.random()
        if score > best_score:
            best, best_score = it, score
    return best


def plan(job: dict, index: Optional[List[dict]] = None) -> EditSpec:
    rng = random.Random(job.get("seed", 7))
    fps = job.get("fps", 25)
    # ---------------- library
    index = index or L.index_folder(job["footage_dir"])
    pool = [it for it in index if not it.get("exclude") and not it.get("error") and it.get("duration", 0) > 1.0]
    if not pool:
        raise ValueError("no usable footage in " + job["footage_dir"])
    # goal moments for goal clips (cheap: only clips tagged goal without a manual goal_at)
    for it in pool:
        if "goal" in it.get("tags", []) and "goal_at" not in it and it["duration"] < 400:
            try:
                it["goal_at"] = L.goal_moment(it["path"])
            except Exception:
                it["goal_at"] = None
    # ---------------- audio
    vo_paths = job["voiceovers"]
    vo_gap = job.get("vo_gap", 1.0)
    lead_in = job.get("lead_in", 0.8)
    breaks = {b["after_vo"]: b for b in job.get("breaks", [])}
    vo_durs = [A.probe_duration(p) for p in vo_paths]
    scripts = job.get("scripts") or []
    vo_segments = [A.load_or_transcribe(p, model_dir=job.get("whisper_dir"), script=(scripts[i] if i < len(scripts) else None))
                   for i, p in enumerate(vo_paths)]
    t = lead_in
    vo_starts = []
    for i, d in enumerate(vo_durs):
        vo_starts.append(round(t, 2))
        t += d + vo_gap + (breaks[i + 1]["seconds"] if (i + 1) in breaks else 0)
    vo_end = vo_starts[-1] + vo_durs[-1]
    outro = job.get("outro_seconds", 4.0)
    endcard_s = job.get("endcard_seconds", 6.0) if job.get("endcard", True) else 0
    target = vo_end + outro + endcard_s
    music = job["music"]
    an = A.analyse_music(music)
    splice = A.find_splice(music, target, analysis=an) if job.get("shorten_music", True) else None
    tl = Timeline(an["beats"], splice)
    if splice:
        total = splice["total"]
    else:
        total = min(an["end_audible"], max(target, an["end_audible"])) if an["end_audible"] >= target else an["end_audible"]
    total = max(total, vo_end + 1.0)
    # ---------------- spec skeleton
    spec = EditSpec(id=job["id"], brand=job.get("brand", ""), fps=fps, formats=job.get("formats", ["16x9", "9x16"]))
    st = Style(**job.get("style", {}))
    spec.style = st
    spec.clips.append(Clip(id="music", path=music, duration=an["duration"]))
    for i, (p, d) in enumerate(zip(vo_paths, vo_durs)):
        spec.clips.append(Clip(id=f"vo{i + 1}", path=p, duration=d))
    duck = job.get("music_under_vo_db", -10.0)
    if splice:
        spec.audio.append(AudioItem(clip="music", start=0, src_in=0, src_out=splice["a"], duck_under_vo_db=duck, gain_db=job.get("music_db", -2.0)))
        spec.audio.append(AudioItem(clip="music", start=splice["a"], src_in=splice["b"], src_out=an["duration"], duck_under_vo_db=duck, gain_db=job.get("music_db", -2.0)))
        spec.markers.append(Marker(splice["a"], f"Music splice {splice['a']:.2f} -> {splice['b']:.2f} (add 2-frame crossfade)"))
    else:
        spec.audio.append(AudioItem(clip="music", start=0, src_in=0, src_out=min(an["duration"], total + 2), duck_under_vo_db=duck, gain_db=job.get("music_db", -2.0)))
    for i, s in enumerate(vo_starts):
        spec.audio.append(AudioItem(clip=f"vo{i + 1}", start=s, src_in=0, src_out=vo_durs[i], role="vo"))
        spec.markers.append(Marker(s, f"VO {i + 1} in"))
    seq_end = (splice["total"] if splice else total)
    spec.duration = round(seq_end + 0.5, 2)
    # ---------------- sections (each VO phrase, plus breaks, intro and outro)
    topics = job.get("topics", DEFAULT_TOPICS)
    sections = []
    for i, segs in enumerate(vo_segments):
        for a, b, txt in segs:
            low = txt.lower()
            want, avoid = None, []
            for tp in topics:
                if re.search(tp["match"], low):
                    want, avoid = tp["tags"], tp.get("avoid", [])
                    break
            sections.append({"start": vo_starts[i] + a, "want": want, "avoid": avoid, "text": txt})
        if (i + 1) in breaks:
            bstart = vo_starts[i] + vo_durs[i] + vo_gap * 0.5
            sections.append({"start": bstart, "want": breaks[i + 1].get("tags", ["goal", "celebration"]),
                             "alternate": True, "avoid": [], "text": "[music break]"})
            spec.markers.append(Marker(bstart, "Music-only: " + "/".join(breaks[i + 1].get("tags", ["goal", "celebration"]))))
    if sections:
        sections[0]["start"] = 0.0
    sections.append({"start": vo_end + 0.3, "want": job.get("outro_tags", ["trophy", "celebration", "stadium"]), "avoid": [], "text": "[outro]"})
    end_card_at = seq_end - endcard_s if endcard_s else seq_end
    # snap and de-duplicate section starts
    for s in sections:
        s["start"] = 0.0 if s["start"] == 0 else tl.snap(s["start"])
    sections = [s for k, s in enumerate(sections) if k == 0 or s["start"] - sections[k - 1]["start"] > 0.6]
    # ---------------- shots
    bl = tl.beat_len()
    pattern = job.get("beats_per_shot", [4, 4, 3, 5, 4, 3])
    used, recent, rot, last_tag = {}, [], 0, None
    match_cuts = {a: b for a, b in job.get("match_cuts", [])}
    pending_match = None
    for k, sec in enumerate(sections):
        s_end = sections[k + 1]["start"] if k + 1 < len(sections) else end_card_at
        s_end = min(s_end, end_card_at)
        t0, n = sec["start"], 0
        alt = 0
        while t0 < s_end - 0.05:
            beats = pattern[(k + n) % len(pattern)]
            t1 = tl.snap(t0 + beats * bl)
            if t1 <= t0 + 0.5:
                t1 = t0 + beats * bl
            if s_end - t1 < bl * 1.8:      # don't leave a sliver
                t1 = s_end
            dur = t1 - t0
            want = sec["want"] or [DEFAULT_ROTATION[(rot) % len(DEFAULT_ROTATION)]]
            if sec.get("alternate") and len(want) > 1:
                want = [want[alt % len(want)]] + [w for w in want if w != want[alt % len(want)]]
                alt += 1
            it = None
            if pending_match:
                it = next((x for x in pool if x["file"] == pending_match), None)
                pending_match = None
            if it is None:
                it = _pick(pool, want, used, recent[-25:], sec.get("avoid", []), dur, rng, last_tag) \
                    or _pick(pool, want, used, [], sec.get("avoid", []), dur, rng, last_tag)
            if it is None:
                it = max(pool, key=lambda x: x["duration"])
            tags = it.get("tags", [])
            if "goal" in tags and it.get("goal_at") and want[0] in ("goal",):
                src_in = max(0.0, it["goal_at"] - 1.2 - dur * 0.6)
                note = "goal moment"
            elif "in" in it:
                src_in = float(it["in"])
                note = "manual in-point"
            else:
                src_in = max(0.0, it["duration"] * 0.5 - dur / 2)
                note = ""
            src_in = min(src_in, max(0.0, it["duration"] - dur - 0.05))
            cid = re.sub(r"[^A-Za-z0-9]+", "_", it["file"])[:60]
            if not any(c.id == cid for c in spec.clips):
                spec.clips.append(Clip(id=cid, path=it["path"], duration=it["duration"], width=it.get("width", 0),
                                       height=it.get("height", 0), fps=it.get("fps", 25), tags=tags))
            hit = next((w for w in want if w in tags), tags[0] if tags else "")
            spec.shots.append(Shot(clip=cid, start=round(t0, 3), end=round(t1, 3), src_in=round(src_in, 3), tag=hit,
                                   note=(note + (" | " if note else "") + sec["text"][:60]).strip()))
            if it["file"] in match_cuts:
                pending_match = match_cuts[it["file"]]
            used[it["file"]] = used.get(it["file"], 0) + 1
            recent.append(it["file"])
            last_tag = hit
            t0, n = t1, n + 1
            rot += 1
    if endcard_s:
        spec.shots.append(Shot(clip=None, start=round(end_card_at, 3), end=round(seq_end, 3), tag="endcard", note="end card"))
        spec.markers.append(Marker(end_card_at, "End card"))
    # ---------------- captions
    caps = []
    for i, segs in enumerate(vo_segments):
        caps += C.captions_from_segments([s for s in segs if s[2]], vo_starts[i], upper=st.caption_case == "upper")
    spec.captions = C.finalize(caps, badge_until=job.get("badge_seconds", 8.6))
    spec.meta = {"music": {"tempo": an["tempo"], "splice": splice, "stops": an["stops"]},
                 "vo_starts": vo_starts, "footage_used": len(used), "footage_pool": len(pool),
                 "untranscribed_vo": [p for p, s in zip(vo_paths, vo_segments) if not any(x[2] for x in s)]}
    errs = spec.validate()
    if errs:
        spec.meta["validation"] = errs
    return spec
