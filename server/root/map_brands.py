import json, os, re, sys, urllib.request, urllib.parse
for l in open('/root/.elevate.env'):
    if '=' in l: k, v = l.strip().split('=', 1); os.environ[k] = v
D = os.environ['DIRECTUS_URL'].rstrip('/'); DT = os.environ['DIRECTUS_TOKEN']; U = os.environ['FB_USER_TOKEN']
apply = len(sys.argv) > 1 and sys.argv[1] == 'apply'
norm = lambda s: re.sub(r'[^a-z0-9]', '', (s or '').lower())
def get(url, h=None):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=h or {}), timeout=30))
H = {'Authorization': f'Bearer {DT}', 'Content-Type': 'application/json'}
q = urllib.parse.urlencode({'fields': 'id,name,instagram_business_account{id,username}', 'limit': 100, 'access_token': U})
pages = get(f'https://graph.facebook.com/v25.0/me/accounts?{q}')['data']
brands = get(f'{D}/items/brands?fields=id,name,platforms,ig_page_id&limit=-1', H)['data']
by_name = {norm(b['name']): b for b in brands}
by_ig = {norm((b.get('platforms') or {}).get('instagram')): b for b in brands if (b.get('platforms') or {}).get('instagram')}
used = set()
for p in pages:
    ig = p.get('instagram_business_account')
    if not ig: print(f"SKIP  {p['name']}: no Instagram linked"); continue
    b = by_name.get(norm(p['name'])) or by_ig.get(norm(ig['username']))
    if not b: print(f"NOMATCH page {p['name']} (@{ig['username']}) has no brand in Directus"); continue
    used.add(b['id'])
    flag = '' if norm(p['name']) == norm(b['name']) else '  <-- name differs, check'
    print(f"MATCH {b['name']} (id {b['id']}) <- page {p['name']} @{ig['username']}{flag}")
    if apply:
        body = json.dumps({'ig_page_id': p['id'], 'ig_business_account_id': ig['id']}).encode()
        urllib.request.urlopen(urllib.request.Request(f"{D}/items/brands/{b['id']}?fields=id", data=body, method='PATCH', headers=H), timeout=30)
for b in brands:
    if b['id'] not in used: print(f"NOPAGE brand {b['name']} (id {b['id']}) has no matching Facebook page")
