import json, os, urllib.parse, urllib.request, urllib.error
env = dict(l.strip().split('=', 1) for l in open('/root/.elevate.env') if '=' in l and not l.startswith('#'))
q = lambda v: v.strip('"\'')
D = q(env['DIRECTUS_URL']).rstrip('/')
H = {'Authorization': 'Bearer ' + q(env['DIRECTUS_TOKEN']), 'Content-Type': 'application/json'}
def call(method, path, body=None):
    req = urllib.request.Request(D + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers=H)
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))['data']
    except urllib.error.HTTPError as e:
        raise SystemExit('%s -> %s %s' % (path, e.code, e.read().decode()[:300]))
flt = {'_and': [{'status': {'_eq': 'draft'}}, {'media_url': {'_contains': 'image.pollinations.ai'}}]}
rows = call('GET', '/items/content_queue?limit=-1&sort=id&fields=id,brand_id,platform&filter=' + urllib.parse.quote(json.dumps(flt)))
print(len(rows), 'pending drafts with a Pollinations link:', [r['id'] for r in rows])
if os.environ.get('APPLY') == '1' and rows:
    call('PATCH', '/items/content_queue', {'keys': [r['id'] for r in rows], 'data': {'status': 'failed'}})
    print('marked as failed (rejected):', len(rows))
else:
    print('dry run only; rerun with APPLY=1 to reject them')
