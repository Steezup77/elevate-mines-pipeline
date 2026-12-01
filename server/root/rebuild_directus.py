import os, sys, json, urllib.request, urllib.error
APPLY = "--apply" in sys.argv
env = {}
for l in open("/root/.elevate.env"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.replace("export ", "", 1).split("=", 1)
        env[k.strip()] = v.strip().strip("'\"")
U = "<REDACTED:PUBLIC_URL>"
H = {"Authorization": "Bearer " + env["DIRECTUS_TOKEN"], "Content-Type": "application/json"}
def api(p, m="GET", b=None):
    r = urllib.request.Request(U + p, method=m, headers=H, data=json.dumps(b).encode() if b is not None else None)
    try:
        return json.load(urllib.request.urlopen(r))
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode()[:300]}
def f(name, typ, **kw):
    d = {"field": name, "type": typ, "schema": {}, "meta": {}}
    if kw.get("pk"): d["schema"] = {"is_primary_key": True, "has_auto_increment": True}; d["meta"] = {"hidden": True, "readonly": True}
    if kw.get("default") is not None: d["schema"]["default_value"] = kw["default"]
    return d
PK = f("id", "integer", pk=True)
SCHEMA = {
 "brands": [PK, f("name","string"), f("niche","string"), f("mission","text"), f("email","string"), f("website","string"),
   f("active","boolean",default=True), f("platforms","json"), f("tone_prompt","text"), f("trend_keywords","json"),
   f("voice_notes","text"), f("example_posts","text"), f("image_style","text"), f("image_avoid","text"), f("image_palette","text"),
   f("ig_page_id","string"), f("ig_business_account_id","string"), f("ig_page_token","text"), f("ig_token_expires_at","timestamp")],
 "content_queue": [PK, f("brand_id","string"), f("platform","string"), f("caption","text"), f("status","string",default="draft"),
   f("utm_link","string"), f("scheduled_at","timestamp"), f("media_type","string"), f("media_url","text"), f("published_at","timestamp")],
 "trend_data": [PK, f("brand_id","string"), f("keyword","text"), f("platform_source","string"), f("score","integer"),
   f("captured_at","timestamp"), f("used","boolean",default=False)],
}
have = {c["collection"] for c in api("/collections")["data"]}
for coll, fields in SCHEMA.items():
    if coll in have:
        print(coll, "exists, skipping"); continue
    print(coll, "->", len(fields), "fields")
    if APPLY:
        r = api("/collections", "POST", {"collection": coll, "schema": {}, "meta": {"hidden": False}, "fields": fields})
        print("  ", "created" if "data" in r else r)
BRANDS = [
 dict(id=1,name="Sniq Creative",niche="creative_agency",mission="A creative agency specialising in sports graphics and video production",email="info.sniqcreative@gmail.com",website="https://sniqcreative.com",platforms={"x":"@sniqdesign","instagram":"sniq_design","tiktok":"sniqcreative","youtube":"@sniqcreative","linkedin":"Sniq Design","pinterest":"@sniqcreative"},
  image_style="Bold soccer graphics studio. One large condensed headline word in all caps, chosen from MATCHDAY, GOAL, DERBY or FINAL, layered behind and across a dynamic action photo of an association football (soccer) player in a club shirt, shorts and boots, bare-headed, striking a round black-and-white football on a floodlit grass pitch. Sweeping line and ribbon overlays and clean flat graphic shapes, strong contrast and depth, high energy and confident, in a square or 4:5 crop. Leave the lower-right corner uncluttered.",
  image_avoid="Recognisable real players, muddy low-contrast layouts, tiny unreadable text, stock-photo sports cliches, watermarks.",
  voice_notes="Confident studio voice. Short, punchy sentences. Talks about craft and process: layers, type, motion, timing. Speaks to designers and sports brands as a peer, never a salesperson. Energy of matchday without cliches. No emojis.",
  example_posts="Matchday graphics are won in the details. Type weight, line direction, where the eye lands first. Build the frame, then build the hype. #sportsgraphics #motiondesign #matchday #branding #design\n---\nOne headline. One action shot. Three layers of depth. That is a campaign frame. #sportsdesign #graphicdesign #campaign #typography #creativeagency"),
 dict(id=2,name="4DBREAD",niche="creative_tech",website="https://4dbread.com",mission="3D text video technology",
  image_style="3D typography that lives inside real scenes. One single short word in huge dimensional capital letters, chosen from GOAL, WIN, GO or NOW, with real depth, shadow and perspective, placed in a photographic environment: standing on a stadium pitch, cut into grass, rising in front of a building, or passing in front of or behind a subject so the text interacts with the scene. Cinematic photography with dramatic lighting, shallow depth of field and strong foreground and background layering. Heavy modern sans letterforms, evenly spaced, each letter clearly formed. Leave the lower-right corner uncluttered.",
  image_avoid="Flat 2D text pasted over a photo, long sentences or small body copy, recognisable real people, cluttered layouts, cartoon or clip-art style, misspelt words, watermarks.",
  voice_notes="Excited but exact. Shows what is possible with 3D text inside real scenes. Speaks to video creators who want an edge. Short, bold hooks, plain words. Talks about depth, shadow, perspective and how text interacts with the scene. One or two emojis at most.",
  example_posts="Your title should not sit on top of the shot. It should live inside it. Depth, shadow, perspective. That is 3D text done right. #4DBREAD #3Dtext #videoediting #motiongraphics #videoproduction\n---\nText behind the subject. Text cut into the grass. Text that belongs in the frame. Which one are you trying next? #3Dtypography #videocreators #cinematic #vfx #4DBREAD"),
 dict(id=3,name="Steveminescreative",niche="creative_director",website="https://steveminescreative.com",mission="Personal brand of a creative director with 25 years experience",
  image_style="A creative director's body of work, presented clean. Printed magazine spreads, book and cover layouts, campaign graphics, football-themed editorial design, data infographics and bar-chart slides, shown as flat-lay or angled floating mockups with soft drop shadows on a clean, light surface. Phones and tablets showing app interfaces. Moodboard flat-lays with pinned photos, paper textures, tape and sketches. Warm natural studio light, calm and confident, craft over flash. Leave the lower-right corner uncluttered.",
  image_avoid="Recognisable real players or celebrities, stock-photo handshakes and office cliches, hype or neon styling, cluttered text-heavy slides, watermarks.",
  voice_notes="Calm, authoritative and generous. A creative director with 25 years of experience sharing what he has learned. Mentorship energy: plain advice, honest lessons, craft over flash. First person. No hype words, no emojis.",
  example_posts="Twenty-five years in, the lesson that matters most: a clear idea beats a clever one. Start there, then make it beautiful. #creativedirection #designcareer #artdirection #mentorship #creativeindustry\n---\nJunior designers ask how to get better faster. Look at more work, make more work, and ask why every choice was made. That is the whole method. #designadvice #creativecareer #artdirection #craft #design"),
 dict(id=4,name="Minesygee",niche="artist",website="https://minesygee.com",mission="Raw hands-on artist",
  image_style="Hands-on studio art, documented honestly. Phone-shot tabletop scenes at a low, slightly tilted angle in soft daylight: bold black brush-ink letterforms on white paper, paint tubes, watercolour pans, brushes and crumpled foil on a wooden table. Extreme macro close-ups of thick impasto paint, swirls and ridges with glossy highlights. Occasionally liquid paint frozen mid-splash or dripping off an object, with flying droplets. Expressive, tactile, messy in a good way, colour left free. Leave the lower-right corner uncluttered.",
  image_avoid="Corporate stock look, sterile or tidy staging, faces and people, text or lettering other than loose brush marks, logos, watermarks, plastic-looking 3D renders, over-smoothed AI gloss, fake signatures.",
  voice_notes="Raw and unfiltered. The work speaks first, so words are few and plain. Real studio, real mess. Describes materials and what is physically happening: ink, impasto, drips, brushes, foil. Lowercase is fine. No marketing language, no emojis.",
  example_posts="thick paint, slow swirl, one pass of the knife. the table is a mess and that is the point. #minesygee #handsonart #artistprocess #impasto #contemporaryart\n---\nblack ink on white paper. one brush, one breath. you cannot undo it, so you commit. #artmaking #brushink #studiolife #minesygee #artistprocess"),
]
TREND = {1:["sports graphics","motion design","brand identity","AI design tools","sports branding"],2:["3D text video","motion graphics","video production","AI video","creative content"],
         3:["creative direction","design career","art direction","creative industry","design mentor"],4:["hands on art","artist process","contemporary art","art making","visual artist"]}
for b in BRANDS:
    b["active"] = True
    b["trend_keywords"] = TREND[b["id"]]
    print("brand", b["id"], b["name"])
    if APPLY:
        r = api("/items/brands", "POST", b)
        print("  ", "ok" if "data" in r else r)
print("\nDRY RUN. Re-run with --apply." if not APPLY else "\nDone.")
