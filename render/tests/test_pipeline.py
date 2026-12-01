"""End-to-end test on synthetic media: plan -> Premiere XML + AE JSX + ffmpeg preview.
Run: cd render && python -m pytest -q tests   (needs ffmpeg on PATH)"""
import json
import os
import subprocess
import sys
import xml.dom.minidom

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("em")
    foot = d / "footage"
    foot.mkdir()
    for n in ["goal_a", "fans_b", "stadium_c", "ref_d", "kids_e", "trophy_f", "celebration_g", "ytdown_h"]:
        ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=12", "-f", "lavfi", "-i", "anoisesrc=d=12:a=0.05",
           "-filter_complex", "[1:a]volume='if(gt(t,7),6,1)':eval=frame[a]", "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(foot / f"{n}.mp4"))
    ff("-f", "lavfi", "-i", "sine=f=110:d=50", "-f", "lavfi", "-i",
       "aevalsrc='0.8*sin(2*PI*1000*t)*exp(-40*mod(t,60/128))':d=50", "-filter_complex", "[0][1]amix=2", str(d / "music.wav"))
    ff("-f", "lavfi", "-i", "aevalsrc='if(lt(mod(t,4),3),0.3*sin(2*PI*220*t),0)':d=8", str(d / "vo1.wav"))
    json.dump([[0, 3, "The Champions League and the Euro."], [4, 7, "Without a referee there is no game."]],
              open(d / "vo1.transcript.json", "w"))
    job = {"id": "T", "footage_dir": str(foot), "music": str(d / "music.wav"), "voiceovers": [str(d / "vo1.wav")],
           "breaks": [{"after_vo": 1, "seconds": 4, "tags": ["goal", "celebration"]}], "endcard_seconds": 2, "outro_seconds": 1}
    return d, job


def test_plan_and_build(media):
    from emrender.__main__ import build
    from emrender.planner import plan
    d, job = media
    spec = plan(job)
    assert spec.validate() == []
    assert not any("ytdown" in (c.path or "") for c in spec.clips), "rights-unclear clip should be excluded"
    assert spec.captions and spec.captions[0].badge, "first captions carry the brand badge"
    res = build(spec, str(d / "out"), ["premiere", "aftereffects", "ffmpeg"], preview=True)
    xml.dom.minidom.parse(res["premiere"])
    js = open(res["aftereffects"]).read()
    assert "addComp" in js and "addText" in js
    for f in spec.formats:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    res[f"ffmpeg_{f}"]], capture_output=True, text=True).stdout)
        assert abs(dur - spec.duration) < 0.6


def test_chunking():
    from emrender.captions import chunk_text
    ch = chunk_text("Because at UEFA, we care about football. Thank you.")
    assert all(len(line) <= 24 for c in ch for line in c)
    assert " ".join(" ".join(c) for c in ch) == "BECAUSE AT UEFA, WE CARE ABOUT FOOTBALL. THANK YOU."
