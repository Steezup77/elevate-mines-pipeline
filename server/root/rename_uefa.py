import json, os, re, sys, urllib.request
DX = '<REDACTED:PUBLIC_URL>'
TOKEN = os.environ['DIRECTUS_TOKEN']
APPLY = os.environ.get('APPLY') == '1'
def call(method, path, body=None):
    req = urllib.request.Request(DX + path, method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req, timeout=20))['data']
rows = call('GET', '/files?filter[filename_download][_icontains]=logos&fields=id,filename_download,title,folder.name&limit=-1')
n = 0
for r in rows:
    old = r['filename_download']
    if not old.lower().startswith('uefa'):
        continue
    new = re.sub('logos', 'marks', old, flags=re.I)
    title = re.sub('logos', 'marks', r.get('title') or '', flags=re.I)
    print(f"{(r['folder'] or {}).get('name','-'):20} {old}  ->  {new}")
    n += 1
    if APPLY:
        call('PATCH', '/files/' + r['id'], {'filename_download': new, 'title': title or new})
print(f"\n{n} file(s) {'renamed' if APPLY else 'would be renamed (dry run, re-run with APPLY=1)'}")
