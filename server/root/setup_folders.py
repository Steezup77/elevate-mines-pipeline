import sys, json, urllib.request, urllib.error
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
print("directus version:", api("/server/info").get("data", {}).get("version", "?") if False else "see logs")
folders = {(f["name"], f["parent"]): f["id"] for f in api("/folders?limit=-1")["data"]}
def ensure(name, parent=None):
    if (name, parent) in folders:
        print("exists:", name); return folders[(name, parent)]
    print("create:", name, "(inside brand-assets)" if parent else "")
    if not APPLY:
        return "dry"
    r = api("/folders", "POST", {"name": name, "parent": parent})
    fid = r.get("data", {}).get("id")
    if not fid: print("  failed:", r)
    return fid
ensure("public-media")
ba = ensure("brand-assets")
for n in ["sniq-creative", "4dbread", "steveminescreative", "minesygee"]:
    ensure(n, ba if ba != "dry" else None)
acc = api("/access?filter[role][_null]=true&filter[user][_null]=true&fields=policy&limit=5")
pol = [a["policy"] for a in acc.get("data", [])]
print("public policy:", pol)
if pol:
    ex = api("/permissions?filter[policy][_eq]=%s&filter[collection][_eq]=directus_files&filter[action][_eq]=read&limit=1" % pol[0])
    if ex.get("data"):
        print("public file read: already set")
    else:
        print("add public read on directus_files")
        if APPLY:
            r = api("/permissions", "POST", {"policy": pol[0], "collection": "directus_files", "action": "read", "fields": ["*"], "permissions": {}, "validation": {}})
            print("  ", "ok" if "data" in r else r)
else:
    print("could not find the public policy, set it in Settings > Access Policies > Public")
print("\nDRY RUN. Re-run with --apply." if not APPLY else "\nDone.")
