import json, re, urllib.request
env = {}
for l in open('/root/.elevate.env'):
    m = re.match(r'\s*(?:export\s+)?([A-Z0-9_]+)=(.*)', l)
    if m: env[m.group(1)] = m.group(2).strip().strip('"\'')
key = env['N8N_API_KEY']
def call(method, path, body=None):
    req = urllib.request.Request('http://127.0.0.1:5678/api/v1' + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'X-N8N-API-KEY': key, 'Content-Type': 'application/json'})
    try:
        t = urllib.request.urlopen(req).read()
    except urllib.error.HTTPError as e:
        raise SystemExit('HTTP %s on %s %s: %s' % (e.code, method, path, e.read().decode()[:600]))
    return json.loads(t) if t else {}
JS = open('/root/c_post.js').read()
ID = 'XY3Rv5ZTZozR0EZA'
D = '<REDACTED:PUBLIC_URL>'
BEARER = '=Bearer {{ $env.DIRECTUS_TOKEN }}'
wf = call('GET', '/workflows/' + ID)
json.dump(wf, open('/root/wf_C_backup.json', 'w'))
nodes = []
for n in wf['nodes']:
    if n['name'] == 'HTTP Request':
        continue
    p = n['parameters']
    if n['name'] in ('Fetch Post from Directus', 'Mark as Published', 'Get Brand IG Credentials'):
        for h in p['headerParameters']['parameters']:
            if h['name'].lower() == 'authorization': h['value'] = BEARER
    if n['name'] == 'Mark as Published':
        p['url'] = "=" + D + "/items/content_queue/{{ $('Extract Post').item.json.post_id }}"
        p['jsonBody'] = "={ \"status\": \"{{ $('Post to Instagram').first().json.success ? 'published' : 'draft' }}\" }"
    if n['name'] == 'Get Brand IG Credentials':
        p['url'] = D + '/items/brands?limit=-1&fields=id,name,ig_page_id,ig_business_account_id,ig_page_token'
    if n['name'].startswith('Post to Instagram'):
        n['name'] = 'Post to Instagram'
        p['jsCode'] = JS
    if n['name'] == 'Respond to Webhook':
        p['responseBody'] = ("={{ JSON.stringify({ success: $('Post to Instagram').isExecuted ? $('Post to Instagram').first().json.success : false, "
            "post_id: $('Extract Post').first().json.post_id, "
            "result: $('Post to Instagram').isExecuted ? $('Post to Instagram').first().json : { error: 'Only instagram is supported for now' } }) }}")
    nodes.append(n)
def link(*names): return {'main': [[{'node': x, 'type': 'main', 'index': 0}] for x in names]}
conn = dict(wf['connections'])
conn.pop('HTTP Request', None)
conn.pop('Post to Instagram"', None)
conn['Post to Instagram'] = link('Mark as Published')
for _src in conn.values():
    for _outs in _src.get('main', []):
        for _l in (_outs or []):
            if _l.get('node') == 'Post to Instagram"':
                _l['node'] = 'Post to Instagram'
conn['Mark as Published'] = link('Respond to Webhook')
conn['Route by Platform'] = link('Get Brand IG Credentials', 'Respond to Webhook')
keep = ('executionOrder', 'timezone', 'saveManualExecutions', 'saveDataErrorExecution', 'saveDataSuccessExecution', 'executionTimeout', 'errorWorkflow')
settings = {k: v for k, v in (wf.get('settings') or {}).items() if k in keep}
call('PUT', '/workflows/' + ID, {'name': wf['name'], 'nodes': nodes, 'connections': conn, 'settings': settings})
try: call('POST', '/workflows/' + ID + '/activate')
except Exception as e: print('activate note:', e)
print('patched:', [x['name'] for x in nodes])
