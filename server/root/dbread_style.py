import os, sys, json, time, urllib.request
APPLY = "--apply" in sys.argv
U = "<REDACTED:PUBLIC_URL>"
H = {"Authorization": "Bearer " + os.environ["DIRECTUS_TOKEN"], "Content-Type": "application/json"}
def api(p, m="GET", b=None):
    r = urllib.request.Request(U + p, method=m, headers=H, data=json.dumps(b).encode() if b is not None else None)
    return json.load(urllib.request.urlopen(r))
NEW = "3D typography that lives inside real scenes. One single short word in huge dimensional capital letters, chosen from GOAL, WIN, GO or NOW, with real depth, shadow and perspective, placed in a photographic environment: standing on a stadium pitch, cut into grass, rising in front of a building, or passing in front of or behind a subject so the text interacts with the scene. Cinematic photography with dramatic lighting, shallow depth of field and strong foreground and background layering. Heavy modern sans letterforms, evenly spaced, each letter clearly formed. Leave the lower-right corner uncluttered."
old = api("/items/brands/2?fields=image_style")["data"]["image_style"]
bk = "/root/backups/4dbread-style-%s.txt" % time.strftime("%Y%m%d%H%M%S")
open(bk, "w").write(old or "")
print("backup:", bk)
print("new style (%d chars):" % len(NEW)); print(NEW)
if APPLY:
    api("/items/brands/2", "PATCH", {"image_style": NEW}); print("written")
else:
    print("DRY RUN. Re-run with --apply.")
