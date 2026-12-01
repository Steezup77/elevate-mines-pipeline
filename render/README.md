# emrender: one edit spec, several routes

Turns **footage + music + voiceovers** into a finished edit, the way the UEFA "What we do" piece
was made, then hands it to whichever tool you want:

| Route | Output | Best for |
|---|---|---|
| **premiere** (preferred) | `*_premiere.xml`, one sequence per format, linked to the original media | Finishing, grading, review in Premiere |
| **aftereffects** | `*_aftereffects.jsx`, builds comps with **live text** captions | Motion/caption styling, templates |
| **ffmpeg** (fallback) | MP4 per format (`--preview` = 1/3 res, fast) | Approval previews, fully automatic posting |

All three read the same `spec.json`, so you can review or hand-edit the plan before building.

## What the planner does
- **Music:** finds the beat grid and, if the track is too long, shortens it at a beat where the two
  parts sound most alike, keeping the intro and the real ending. Hard stops become markers.
- **Voiceover:** VOs play in order with a gap. Caption text comes from, in order: a hand-corrected
  `<vo>.transcript.json`; the **script** (job option `scripts: ["text of VO 1", ...]` or a `<vo>.txt`
  next to the file), lined up with the real pauses in the speech; or offline Whisper (sherpa-onnx).
- **Shots:** each VO phrase picks shot *tags* from `topics` (keyword → tags), cuts land on the beat
  (3–5 beats), music-only `breaks` alternate goal/celebration, goal clips start at the detected
  goal moment (crowd-roar rise), `match_cuts` force A→B pairs, recently used clips are avoided.
- **Captions:** VO text split into short centred chunks (bold white caps, brand badge on the opening
  lines), end card, optional 2.40:1 letterbox track for 16:9.

## Footage tags
`python -m emrender index <folder>` writes `library.json` using filename rules (goal, fans,
stadium, referee, grassroots, trophy, women…). Rights-unclear files (YouTube rips, Firefly, etc.)
are excluded by default. Override anything in `<folder>/tags.json`:
```json
{"pro_kick.mp4": {"tags": ["match", "goal"], "in": 12.4},
 "VESTIAIRE OK v2.mov": {"exclude": true}}
```
`python -m emrender sheets <folder>` makes numbered contact sheets for review. With `EM_VLM_URL`
set, `library.vision_tag()` can tag them automatically.

## Run
```bash
pip install -r requirements.txt          # plus ffmpeg on PATH
python -m emrender run  job.json -o out/ --preview   # plan + all routes
python -m emrender plan job.json -o spec.json         # just the plan
python -m emrender build spec.json -o out/ --routes premiere,aftereffects
```
See `examples/uefa_what_we_do.job.json`. On the Mac this normally runs through `mac-agent/`.

## Known limits
- Shot choice is only as good as the tags. Filename rules are a start; `tags.json` or vision
  tagging gets it to editor quality.
- No colour grade is applied. Add a LUT/adjustment layer in Premiere or AE.
- 9:16 is a centre crop. In Premiere, run Auto Reframe on the 9:16 sequence.
