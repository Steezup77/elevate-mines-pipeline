"""Premiere Pro route: FCP7 XML (xmeml v4) with one sequence per format.

Import in Premiere with File > Import (or the Mac agent). Links to the original footage, keeps
cuts, scale, captions (PNG track), end card, optional letterbox track, music ducking keyframes,
VO, and markers. Clips are colour-labelled by tag.
"""
from __future__ import annotations

import os
import urllib.parse
from typing import Dict

from ..spec import FORMATS, EditSpec

LABEL = {"goal": "Rose", "celebration": "Mango", "fans": "Lavender", "stadium": "Caribbean", "grassroots": "Forest",
         "referee": "Yellow", "trophy": "Iris", "match": "Cerulean", "tunnel": "Tan", "women": "Magenta"}


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _url(path: str) -> str:
    return "file://localhost" + urllib.parse.quote(path)


def build_xml(spec: EditSpec, caption_files: Dict, out_path: str) -> str:
    fps = spec.fps
    F = lambda t: int(round(t * fps))
    R = f"<rate><timebase>{fps}</timebase><ntsc>FALSE</ntsc></rate>"
    seen = set()
    cid = [0]

    def fileel(fid, name, path, durf, kind, w=1920, h=1080, ch=2):
        if fid in seen:
            return f'<file id="{fid}"/>'
        seen.add(fid)
        med = (f"<video><samplecharacteristics>{R}<width>{w}</width><height>{h}</height><pixelaspectratio>square</pixelaspectratio></samplecharacteristics></video>"
               if kind == "v" else
               f"<audio><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics><channelcount>{ch}</channelcount></audio>")
        return f'<file id="{fid}"><name>{_esc(name)}</name><pathurl>{_url(path)}</pathurl>{R}<duration>{durf}</duration><media>{med}</media></file>'

    def motion(scale):
        return ("<filter><effect><name>Basic Motion</name><effectid>basic</effectid><effectcategory>motion</effectcategory>"
                "<effecttype>motion</effecttype><mediatype>video</mediatype><parameter authoringApp=\"PremierePro\"><parameterid>scale</parameterid>"
                f"<name>Scale</name><valuemin>0</valuemin><valuemax>1000</valuemax><value>{scale:.2f}</value></parameter></effect></filter>")

    def vclip(name, fid, path, durf, s, e, i, scale=None, w=1920, h=1080, label=None):
        cid[0] += 1
        lab = f"<labels><label2>{label}</label2></labels>" if label else ""
        return (f'<clipitem id="clipitem-{cid[0]}"><name>{_esc(name)}</name><enabled>TRUE</enabled><duration>{durf}</duration>{R}'
                f"<start>{s}</start><end>{e}</end><in>{i}</in><out>{i + e - s}</out>{fileel(fid, name, path, durf, 'v', w, h)}"
                f"{motion(scale) if scale else ''}{lab}</clipitem>")

    def aclip(name, fid, path, durf, s, e, i, levels=None):
        cid[0] += 1
        lv = ""
        if levels:
            kf = "".join(f"<keyframe><when>{w}</when><value>{v:.4f}</value></keyframe>" for w, v in levels)
            lv = ("<filter><effect><name>Audio Levels</name><effectid>audiolevels</effectid><effectcategory>audiolevels</effectcategory>"
                  "<effecttype>audiolevels</effecttype><mediatype>audio</mediatype><parameter authoringApp=\"PremierePro\"><parameterid>level</parameterid>"
                  f"<name>Level</name><valuemin>0</valuemin><valuemax>3.98109</valuemax><value>{levels[0][1]:.4f}</value>{kf}</parameter></effect></filter>")
        return (f'<clipitem id="clipitem-{cid[0]}"><name>{_esc(name)}</name><enabled>TRUE</enabled><duration>{durf}</duration>{R}'
                f"<start>{s}</start><end>{e}</end><in>{i}</in><out>{i + e - s}</out>{fileel(fid, name, path, durf, 'a')}"
                f"<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>{lv}</clipitem>")

    db = lambda d: 10 ** (d / 20.0)
    vo_iv = spec.vo_intervals()

    def sequence(fmt):
        W, H = FORMATS[fmt]
        seen.clear()
        vt = []
        for s in spec.shots:
            if s.clip is None:
                continue
            c = spec.clip(s.clip)
            durf = int(c.duration * fps)
            sh = c.height or 1080
            sw = c.width or 1920
            # fill frame: cover W x H
            sc = max(W / sw, H / sh) * 100
            vt.append(vclip(os.path.basename(c.path), f"file-{c.id}", c.path, durf, F(s.start), F(s.end), F(s.src_in),
                            None if abs(sc - 100) < 0.01 else sc, sw, sh, LABEL.get(s.tag)))
        capt = [vclip(f"CAP {i:03d} " + " / ".join(c.lines), f"file-cap-{fmt}-{i}", caption_files[fmt][i], F(30),
                      F(c.start), F(c.end), 0, None, W, H) for i, c in enumerate(spec.captions)]
        tracks = ["".join(vt)]
        ends = [s for s in spec.shots if s.clip is None and s.tag == "endcard"]
        ex = caption_files.get("extras", {})
        if ends and ex.get(f"{fmt}_endcard"):
            e = ends[0]
            tracks.append(vclip(f"{fmt} end card", f"file-end-{fmt}", ex[f"{fmt}_endcard"], F(60), F(e.start), F(e.end), 0, None, W, H))
        tracks.append("".join(capt))
        if fmt == "16x9" and ex.get("16x9_letterbox"):
            tracks.append(vclip(f"Letterbox {spec.style.letterbox}:1 (disable for full 16:9)", "file-lb", ex["16x9_letterbox"],
                                F(spec.duration + 60), 0, F(spec.duration), 0, None, W, H))
        video = "".join(f"<track>{t}</track>" for t in tracks)
        # audio: VO on A1, music on A2 (ducking keyframes)
        vos, mus = [], []
        for a in spec.audio:
            c = spec.clip(a.clip)
            durf = int(c.duration * fps)
            s, e, i = F(a.start), F(a.start + a.src_out - a.src_in), F(a.src_in)
            if a.role == "vo":
                vos.append(aclip(os.path.basename(c.path), f"file-{c.id}", c.path, durf, s, e, i,
                                 [(i, db(a.gain_db))] if a.gain_db else None))
            else:
                hi, lo = db(a.gain_db), db(a.gain_db + a.duck_under_vo_db)
                pts = {i: hi}
                for va, vb in vo_iv:
                    for t, v in ((va - 0.6, hi), (va, lo), (vb, lo), (vb + 0.8, hi)):
                        if a.start <= t <= a.start + a.src_out - a.src_in:
                            pts[F(t - a.start + a.src_in)] = v
                levels = sorted(pts.items()) if a.duck_under_vo_db else [(i, hi)]
                mus.append(aclip(os.path.basename(c.path), f"file-{c.id}", c.path, durf, s, e, i, levels))
        audio = f"<track>{''.join(vos)}</track><track>{''.join(mus)}</track>"
        mk = "".join(f"<marker><comment></comment><name>{_esc(m.name)}</name><in>{F(m.time)}</in><out>-1</out></marker>" for m in spec.markers)
        return (f'<sequence id="seq-{fmt}"><name>{_esc(spec.id)} {fmt}</name><duration>{F(spec.duration)}</duration>{R}'
                f"<timecode>{R}<string>00:00:00:00</string><frame>0</frame><displayformat>NDF</displayformat></timecode>"
                f"<media><video><format><samplecharacteristics>{R}<width>{W}</width><height>{H}</height><pixelaspectratio>square</pixelaspectratio>"
                f"<fielddominance>none</fielddominance></samplecharacteristics></format>{video}</video>"
                f"<audio><numOutputChannels>2</numOutputChannels><format><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate>"
                f"</samplecharacteristics></format>{audio}</audio></media>{mk}</sequence>")

    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="4"><project><name>'
           + _esc(spec.id) + "</name><children>" + "".join(sequence(f) for f in spec.formats) + "</children></project></xmeml>")
    open(out_path, "w").write(xml)
    return out_path
