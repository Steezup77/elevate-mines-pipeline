import os, sys, json, urllib.request
APPLY = "--apply" in sys.argv
U = "<REDACTED:PUBLIC_URL>"
H = {"Authorization": "Bearer " + os.environ["DIRECTUS_TOKEN"], "Content-Type": "application/json"}
def api(p, m="GET", b=None):
    r = urllib.request.Request(U + p, method=m, headers=H, data=json.dumps(b).encode() if b is not None else None)
    return json.load(urllib.request.urlopen(r))
rows = api("/items/content_queue?filter[status][_eq]=draft&limit=-1&fields=id,brand_id,platform,caption")["data"]
keep = [r for r in rows if r["id"] >= 1151 and not (r["caption"] or "").startswith("\u26a0")]
drop = [r for r in rows if r not in keep]
print("pending drafts:", len(rows), "| keeping:", len(keep), "| rejecting:", len(drop))
print("keeping ids:", sorted(r["id"] for r in keep))
if APPLY:
    for r in drop:
        api("/items/content_queue/%d" % r["id"], "PATCH", {"status": "rejected"})
    print("rejected", len(drop))
else:
    print("DRY RUN. Re-run with --apply.")
