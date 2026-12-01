#!/usr/bin/env python3
import json, os, sys, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone

for line in open('/root/.elevate.env'):
    line = line.strip()
    if line and not line.startswith('#') and '=' in line:
        k, v = line.split('=', 1)
        os.environ[k] = v.strip().strip('"\'')

D = os.environ['DIRECTUS_URL'].rstrip('/')
DT = os.environ['DIRECTUS_TOKEN']
U = os.environ['FB_USER_TOKEN']
G = 'https://graph.facebook.com/v25.0'

def log(m): print(datetime.now().isoformat(timespec='seconds'), m, flush=True)

def req(url, method='GET', body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, method=method, headers=headers or {}, data=data)
    try:
        with urllib.request.urlopen(r, timeout=30) as f:
            return json.load(f)
    except urllib.error.HTTPError as e:
        return {'error': e.read().decode()[:300]}
    except Exception as e:
        return {'error': str(e)}

def graph(path, **p): return req(f"{G}/{path}?" + urllib.parse.urlencode(p))

def directus(path, method='GET', body=None):
    return req(f"{D}{path}", method, body,
               {'Authorization': f'Bearer {DT}', 'Content-Type': 'application/json'})

dbg = graph('debug_token', input_token=U, access_token=U).get('data', {})
if not dbg.get('is_valid'):
    log('ERROR: user token invalid, re-authorize the app'); sys.exit(1)

dae = dbg.get('data_access_expires_at') or 0
exp_iso = datetime.fromtimestamp(dae, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z') if dae else None
days = int((dae - datetime.now().timestamp()) / 86400) if dae else None
log(f'user token valid, data access expires {exp_iso} ({days} days)')
if days is not None and days < 14:
    log('WARNING: data access expires in under 14 days, re-authorize the app')

pages = {p['id']: p['access_token'] for p in graph('me/accounts', access_token=U, limit=100).get('data', [])}
brands = directus('/items/brands?fields=id,name,ig_page_id,ig_business_account_id&filter[ig_page_id][_nnull]=true&limit=-1').get('data')
if brands is None:
    log('ERROR: could not read brands from Directus'); sys.exit(1)

failed = 0
for b in brands:
    tok = pages.get(str(b['ig_page_id']))
    if not tok:
        log(f"FAIL {b['name']}: page {b['ig_page_id']} not in /me/accounts"); failed += 1; continue
    chk = graph(b['ig_business_account_id'], fields='username', access_token=tok)
    if 'username' not in chk:
        log(f"FAIL {b['name']}: page token did not validate"); failed += 1; continue
    body = {'ig_page_token': tok}
    if exp_iso: body['ig_token_expires_at'] = exp_iso
    res = directus(f"/items/brands/{b['id']}?fields=id", 'PATCH', body)
    if 'data' in res: log(f"OK {b['name']} (@{chk['username']})")
    else: log(f"FAIL {b['name']}: Directus save failed"); failed += 1

sys.exit(1 if failed else 0)
