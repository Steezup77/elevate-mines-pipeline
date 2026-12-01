import sys, json, urllib.request, urllib.parse
APPLY = "--apply" in sys.argv
env = {}
for l in open("/root/.elevate.env"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.replace("export ", "", 1).split("=", 1)
        env[k.strip()] = v.strip().strip("'\"")
G = "https://graph.facebook.com"
def get(u, h=None):
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=h or {})))
    except urllib.error.HTTPError as e:
        sys.exit("HTTP error: " + e.read().decode()[:300])
def d(p, m="GET", b=None):
    r = urllib.request.Request("<REDACTED:PUBLIC_URL>" + p, method=m,
        headers={"Authorization": "Bearer " + env["DIRECTUS_TOKEN"], "Content-Type": "application/json"},
        data=json.dumps(b).encode() if b is not None else None)
    return json.load(urllib.request.urlopen(r))
q = urllib.parse.quote(env["FB_USER_TOKEN"])
pages = get(G + "/me/accounts?fields=id,name,access_token,instagram_business_account&limit=100&access_token=" + q)["data"]
print("Pages this token can see:")
for p in pages:
    print(" ", p["id"], "|", p["name"], "| IG:", (p.get("instagram_business_account") or {}).get("id"))
c = [p for p in pages if p["id"] == "1343110995561151"]
if len(c) != 1:
    sys.exit("Expected exactly one Sniq page, found %d. If Sniq is not listed, the token needs regenerating after the connection." % len(c))
p = c[0]
ig = (p.get("instagram_business_account") or {}).get("id")
if not ig:
    sys.exit("The Sniq page has no Instagram account linked to it.")
user = get(G + "/" + ig + "?fields=username&access_token=" + urllib.parse.quote(p["access_token"]))
print("Selected:", p["name"], "| IG username:", user.get("username"))
exp = d("/items/brands/2?fields=ig_token_expires_at")["data"]["ig_token_expires_at"]
print("Will write to brands/1: page", p["id"], "| ig", ig, "| token chars", len(p["access_token"]), "| expires", exp)
if APPLY:
    d("/items/brands/1", "PATCH", {"ig_page_id": p["id"], "ig_business_account_id": ig, "ig_page_token": p["access_token"], "ig_token_expires_at": exp})
    print("written")
else:
    print("DRY RUN. Re-run with --apply.")
