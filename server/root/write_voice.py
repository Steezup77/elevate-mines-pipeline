#!/usr/bin/env python3
import os, sys, json, time, urllib.request

DRY = "--apply" not in sys.argv
URL = os.environ.get("DIRECTUS_URL", "<REDACTED:PUBLIC_URL>").rstrip("/")
TOK = os.environ["DIRECTUS_TOKEN"]
H = {"Authorization": "Bearer " + TOK, "Content-Type": "application/json"}

def api(path, method="GET", body=None):
    req = urllib.request.Request(URL + path, method=method, headers=H,
                                 data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req) as r:
        return json.load(r)

VOICE = {
 1: {
  "voice_notes": "Confident studio voice. Short, punchy sentences. Talks about craft and process: layers, type, motion, timing. Speaks to designers and sports brands as a peer, never a salesperson. Energy of matchday without cliches. No emojis.",
  "example_posts": [
   "Matchday graphics are won in the details. Type weight, line direction, where the eye lands first. Build the frame, then build the hype. #sportsgraphics #motiondesign #matchday #branding #design",
   "One headline. One action shot. Three layers of depth. That is a campaign frame. #sportsdesign #graphicdesign #campaign #typography #creativeagency"
  ]},
 2: {
  "voice_notes": "Excited but exact. Shows what is possible with 3D text inside real scenes. Speaks to video creators who want an edge. Short, bold hooks, plain words. Talks about depth, shadow, perspective and how text interacts with the scene. One or two emojis at most.",
  "example_posts": [
   "Your title should not sit on top of the shot. It should live inside it. Depth, shadow, perspective. That is 3D text done right. #4DBREAD #3Dtext #videoediting #motiongraphics #videoproduction",
   "Text behind the subject. Text cut into the grass. Text that belongs in the frame. Which one are you trying next? #3Dtypography #videocreators #cinematic #vfx #4DBREAD"
  ]},
 3: {
  "voice_notes": "Calm, authoritative and generous. A creative director with 25 years of experience sharing what he has learned. Mentorship energy: plain advice, honest lessons, craft over flash. First person. No hype words, no emojis.",
  "example_posts": [
   "Twenty-five years in, the lesson that matters most: a clear idea beats a clever one. Start there, then make it beautiful. #creativedirection #designcareer #artdirection #mentorship #creativeindustry",
   "Junior designers ask how to get better faster. Look at more work, make more work, and ask why every choice was made. That is the whole method. #designadvice #creativecareer #artdirection #craft #design"
  ]},
 4: {
  "voice_notes": "Raw and unfiltered. The work speaks first, so words are few and plain. Real studio, real mess. Describes materials and what is physically happening: ink, impasto, drips, brushes, foil. Lowercase is fine. No marketing language, no emojis.",
  "example_posts": [
   "thick paint, slow swirl, one pass of the knife. the table is a mess and that is the point. #minesygee #handsonart #artistprocess #impasto #contemporaryart",
   "black ink on white paper. one brush, one breath. you cannot undo it, so you commit. #artmaking #brushink #studiolife #minesygee #artistprocess"
  ]},
}

fields = {f["field"]: f for f in api("/fields/brands")["data"]}
def is_json(name):
    return (fields[name].get("type") or "").lower() in ("json", "csv")
print("voice_notes type:", fields["voice_notes"].get("type"), "| example_posts type:", fields["example_posts"].get("type"))

os.makedirs("/root/backups", exist_ok=True)
bk = "/root/backups/voice-before-%s.json" % time.strftime("%Y%m%d%H%M%S")
json.dump(api("/items/brands?fields=id,name,voice_notes,example_posts&limit=-1"), open(bk, "w"))
print("backup:", bk)

for bid, d in VOICE.items():
    payload = {"voice_notes": d["voice_notes"]}
    payload["example_posts"] = d["example_posts"] if is_json("example_posts") else "\n---\n".join(d["example_posts"])
    print("brands/%d: voice %d chars, %d example posts" % (bid, len(d["voice_notes"]), len(d["example_posts"])))
    for p in d["example_posts"]:
        print("    [%d chars] %s" % (len(p), p[:60] + "..."))
    if DRY:
        continue
    api("/items/brands/%d" % bid, "PATCH", payload)
    print("  -> written")

print("\nDRY RUN, nothing written. Re-run with --apply." if DRY else "\nDone.")
