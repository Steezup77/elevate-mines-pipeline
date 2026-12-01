import os, sys, json, time, urllib.request
APPLY = "--apply" in sys.argv
U = "<REDACTED:PUBLIC_URL>"
H = {"Authorization": "Bearer " + os.environ["DIRECTUS_TOKEN"], "Content-Type": "application/json"}
def api(p, m="GET", b=None):
    r = urllib.request.Request(U + p, method=m, headers=H, data=json.dumps(b).encode() if b is not None else None)
    return json.load(urllib.request.urlopen(r))
NEW = "Bold soccer graphics studio. One large condensed headline word in all caps, chosen from MATCHDAY, GOAL, DERBY or FINAL, layered behind and across a dynamic action photo of an association football (soccer) player in a club shirt, shorts and boots, bare-headed, striking a round black-and-white football on a floodlit grass pitch. Sweeping line and ribbon overlays and clean flat graphic shapes, strong contrast and depth, high energy and confident, in a square or 4:5 crop. Leave the lower-right corner uncluttered."
old = api("/items/brands/1?fields=image_style")["data"]["image_style"]
bk = "/root/backups/sniq-style-%s.txt" % time.strftime("%Y%m%d%H%M%S")
open(bk, "w").write(old or "")
print("backup:", bk)
print("new style (%d chars):" % len(NEW)); print(NEW)
if APPLY:
    api("/items/brands/1", "PATCH", {"image_style": NEW}); print("written")
else:
    print("DRY RUN. Re-run with --apply.")
