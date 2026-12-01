#!/usr/bin/env python3
import os, sys, json, urllib.request

DRY = "--apply" not in sys.argv
URL = os.environ.get("DIRECTUS_URL", "<REDACTED:PUBLIC_URL>").rstrip("/")
TOK = os.environ["DIRECTUS_TOKEN"]

KIT = {
 1: {
  "image_style": "Bold sports graphics studio. Large condensed headline type layered over dynamic action photography, with sweeping line and ribbon overlays, stat cards and simple charts, athlete and trophy collages, and graphic frames for matchday and campaign content. High energy and confident, in wide 16:9 or square crops with strong contrast and depth. Mockups of social posts, phone screens and print on clean backgrounds also fit. Leave the lower-right corner uncluttered.",
  "image_avoid": "Recognisable real players, muddy low-contrast layouts, tiny unreadable text, stock-photo sports cliches, watermarks."},
 2: {
  "image_style": "3D typography that lives inside real scenes. Large dimensional letters and numbers with real depth, shadow and perspective, placed in photographic environments: standing on a stadium pitch, cut into grass, rising in front of a building, stitched into woven fabric, or passing in front of or behind a subject so the text interacts with the scene. Cinematic photography with dramatic lighting, shallow depth of field and strong foreground and background layering. Short, bold words only, in a heavy modern sans. Leave the lower-right corner uncluttered.",
  "image_avoid": "Flat 2D text pasted over a photo, long sentences or small body copy, recognisable real people, cluttered layouts, cartoon or clip-art style, misspelt words, watermarks."},
 3: {
  "image_style": "A creative director's body of work, presented clean. Printed magazine spreads, book and cover layouts, campaign graphics, football-themed editorial design, data infographics and bar-chart slides, shown as flat-lay or angled floating mockups with soft drop shadows on a clean, light surface. Phones and tablets showing app interfaces. Moodboard flat-lays with pinned photos, paper textures, tape and sketches. Warm natural studio light, calm and confident, craft over flash. Leave the lower-right corner uncluttered.",
  "image_avoid": "Recognisable real players or celebrities, stock-photo handshakes and office cliches, hype or neon styling, cluttered text-heavy slides, watermarks."},
 4: {
  "image_style": "Hands-on studio art, documented honestly. Phone-shot tabletop scenes at a low, slightly tilted angle in soft daylight: bold black brush-ink letterforms on white paper, paint tubes, watercolour pans, brushes and crumpled foil on a wooden table. Extreme macro close-ups of thick impasto paint, swirls and ridges with glossy highlights. Occasionally liquid paint frozen mid-splash or dripping off an object, with flying droplets. Expressive, tactile, messy in a good way, colour left free. Leave the lower-right corner uncluttered.",
  "image_avoid": "Corporate stock look, sterile or tidy staging, faces and people, text or lettering other than loose brush marks, logos, watermarks, plastic-looking 3D renders, over-smoothed AI gloss, fake signatures."},
}

for bid, data in KIT.items():
    print(f"brands/{bid}: style {len(data['image_style'])} chars, avoid {len(data['image_avoid'])} chars")
    if DRY:
        continue
    req = urllib.request.Request(
        f"{URL}/items/brands/{bid}", method="PATCH",
        data=json.dumps(data).encode(),
        headers={"Authorization": f"Bearer {TOK}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        print("  ->", r.status)

print("\nDRY RUN, nothing written. Re-run with --apply." if DRY else "\nDone.")
