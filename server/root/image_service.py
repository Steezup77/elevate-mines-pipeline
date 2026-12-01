#!/usr/bin/env python3
# Free-first image generator.
# Test:   python3 image_service.py "prompt" Brand
# Server: python3 image_service.py serve HOST PORT
import base64, datetime, io, json, re, sys, threading, time, urllib.error, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

q = lambda v: v.strip('"\'')
env = dict(l.strip().split('=', 1) for l in open('/root/.elevate.env') if '=' in l and not l.startswith('#'))
compose = open('/docker/n8n/docker-compose.yml').read()
CF_ACC = re.search(r'CLOUDFLARE_ACCOUNT_ID: "([^"]+)"', compose).group(1)
CF_TOK = re.search(r'CLOUDFLARE_API_TOKEN: "([^"]+)"', compose).group(1)
D = q(env['DIRECTUS_URL']).rstrip('/')
DT = q(env['DIRECTUS_TOKEN'])
FOLDER = '92d40683-80c0-4a01-8f9e-5a64a4eda6f9'
STATE = '/root/image_service_state.json'
LOCK = threading.Lock()
scrub = lambda s: re.sub(r'[A-Za-z0-9_.-]{28,}', '***', str(s))[:300]

def cloudflare(prompt):
    url = 'https://api.cloudflare.com/client/v4/accounts/%s/ai/run/@cf/black-forest-labs/flux-1-schnell' % CF_ACC
    req = urllib.request.Request(url, data=json.dumps({'prompt': prompt, 'steps': 4}).encode(),
        headers={'Authorization': 'Bearer ' + CF_TOK, 'Content-Type': 'application/json'})
    return base64.b64decode(json.load(urllib.request.urlopen(req, timeout=60))['result']['image'])

def pollinations(prompt):
    url = 'https://image.pollinations.ai/prompt/%s?width=1024&height=1024&nologo=true&model=flux' % urllib.parse.quote(prompt)
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=45).read()

PROVIDERS = [('cloudflare-flux-schnell', cloudflare, 80), ('pollinations-flux', pollinations, 150)]

def to_jpeg(img):
    if img[:3] == b'\xff\xd8\xff':
        return img
    try:
        from PIL import Image
        out = io.BytesIO()
        Image.open(io.BytesIO(img)).convert('RGB').save(out, 'JPEG', quality=92)
        return out.getvalue()
    except Exception:
        return None

def upload(img, brand):
    name = re.sub(r'[^A-Za-z0-9._-]', '-', '%s-%d.jpg' % (brand, int(time.time())))
    bd = 'em%d' % int(time.time() * 1000)
    head = ('--%s\r\nContent-Disposition: form-data; name="folder"\r\n\r\n%s\r\n' % (bd, FOLDER)
            + '--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: image/jpeg\r\n\r\n' % (bd, name)).encode()
    body = head + img + ('\r\n--%s--\r\n' % bd).encode()
    req = urllib.request.Request(D + '/files', data=body, method='POST',
        headers={'Authorization': 'Bearer ' + DT, 'Content-Type': 'multipart/form-data; boundary=' + bd})
    return '%s/assets/%s' % (D, json.load(urllib.request.urlopen(req, timeout=60))['data']['id'])

def load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}

GENERIC = 'Abstract professional brand artwork for %s, bold geometric shapes, vibrant gradient colors, studio quality'

def classify(e):
    # returns (cooldown seconds, prompt_problem, message)
    if isinstance(e, urllib.error.HTTPError):
        msg = 'HTTP %s %s' % (e.code, scrub(e.read().decode(errors='ignore')))
        if e.code == 400:
            return 0, True, msg
        if e.code in (401, 403):
            return 21600, False, msg
        if e.code == 402:
            return 3600, False, msg
        if e.code == 429:
            return 300, False, msg
        return 120, False, msg
    return 120, False, scrub(e)

# ---- brand kit: style notes from Directus + real logo overlay ----
KIT_CACHE, KIT_TTL = {}, 600
LOGO_WIDTH, LOGO_MARGIN = 0.18, 0.04

def dget(path, raw=False):
    req = urllib.request.Request(D + path, headers={'Authorization': 'Bearer ' + DT})
    data = urllib.request.urlopen(req, timeout=20).read()
    return data if raw else json.loads(data)['data']

def brand_slug(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')

def load_kit(brand):
    from PIL import Image
    kit = {'brand': brand, 'found': False, 'style': '', 'avoid': '', 'palette': '', 'folder': None, 'logos': [], 'errors': []}
    try:
        rows = dget('/items/brands?limit=5&fields=id,name,image_style,image_avoid,image_palette&filter[name][_icontains]=' + urllib.parse.quote(brand))
        row = None
        for r in rows:
            if (r.get('name') or '').lower() == brand.lower():
                row = r
        row = row or (rows[0] if rows else None)
        if not row:
            kit['errors'].append('no brand named "%s" in Directus brands' % brand)
            return kit
        kit.update(found=True, name=row['name'], style=(row.get('image_style') or '').strip(),
                   avoid=(row.get('image_avoid') or '').strip(), palette=(row.get('image_palette') or '').strip())
        slug = brand_slug(row['name'])
        fol = dget('/folders?limit=1&fields=id&filter[name][_eq]=%s&filter[parent][name][_eq]=brand-assets' % urllib.parse.quote(slug))
        if not fol:
            kit['errors'].append('no folder brand-assets/%s' % slug)
            return kit
        kit['folder'] = fol[0]['id']
        files = dget('/files?limit=-1&fields=id,filename_download,type&filter[folder][_eq]=%s&filter[filename_download][_icontains]=logo' % kit['folder'])
        for f in files:
            if f.get('type') not in ('image/png', 'image/webp'):
                kit['errors'].append('%s skipped (needs a transparent PNG)' % f['filename_download'])
                continue
            try:
                im = Image.open(io.BytesIO(dget('/assets/' + f['id'], raw=True))).convert('RGBA')
                box = im.getchannel('A').point(lambda a: 255 if a > 8 else 0).getbbox()
                if not box:
                    kit['errors'].append('%s is fully transparent' % f['filename_download'])
                    continue
                n = f['filename_download'].lower()
                variant = 'light' if 'light' in n else ('dark' if 'dark' in n else 'any')
                kit['logos'].append({'file': f['filename_download'], 'variant': variant, 'original_size': list(im.size),
                                     'trimmed_size': [box[2] - box[0], box[3] - box[1]], 'im': im.crop(box)})
            except Exception as e:
                kit['errors'].append('%s: %s' % (f['filename_download'], scrub(e)))
    except Exception as e:
        kit['errors'].append(scrub(e))
    return kit

def get_kit(brand, fresh=False):
    key = brand.lower()
    hit = KIT_CACHE.get(key)
    if hit and not fresh and time.time() - hit[0] < KIT_TTL:
        return hit[1]
    kit = load_kit(brand)
    if kit['found'] and kit['logos']:
        KIT_CACHE[key] = (time.time(), kit)
    return kit

def with_style(prompt, kit):
    out = prompt.rstrip(' .')
    if kit.get('style'):
        out += '. Style: ' + kit['style']
    if kit.get('palette'):
        out += ' Palette: ' + kit['palette']
    return out[:1900]

def pick_logo(kit, base):
    # naming: "light" = dark artwork for light backgrounds, "dark" = light artwork for dark backgrounds
    from PIL import ImageStat
    logos = kit.get('logos') or []
    light = [l for l in logos if l['variant'] == 'light']
    dark = [l for l in logos if l['variant'] == 'dark']
    anyv = [l for l in logos if l['variant'] == 'any']
    if light and dark:
        w, h = base.size
        lum = ImageStat.Stat(base.crop((int(w * 0.6), int(h * 0.8), w, h)).convert('L')).mean[0]
        return (light if lum > 128 else dark)[0], lum
    pool = light or dark or anyv
    return (pool[0] if pool else None), None

def apply_logo(jpeg, kit):
    try:
        from PIL import Image
        if not kit.get('logos'):
            return jpeg, 'no logo'
        base = Image.open(io.BytesIO(jpeg)).convert('RGB')
        logo, lum = pick_logo(kit, base)
        if not logo:
            return jpeg, 'no logo'
        w = max(8, int(base.width * LOGO_WIDTH))
        h = max(1, int(logo['im'].height * w / logo['im'].width))
        mark = logo['im'].resize((w, h), Image.LANCZOS)
        m = int(base.width * LOGO_MARGIN)
        rgba = base.convert('RGBA')
        rgba.alpha_composite(mark, (base.width - w - m, base.height - h - m))
        out = io.BytesIO()
        rgba.convert('RGB').save(out, 'JPEG', quality=92)
        return out.getvalue(), 'logo %s (%s)' % (logo['file'], 'corner brightness %d' % lum if lum is not None else 'only variant')
    except Exception as e:
        return jpeg, 'logo overlay failed: ' + scrub(e)

def kit_report(brand, fresh=False):
    if not brand:
        return {'error': 'use /kit?brand=Minesygee&fresh=1'}
    kit = get_kit(brand, fresh)
    out = {k: kit.get(k) for k in ('brand', 'found', 'name', 'folder', 'errors')}
    out.update(style_chars=len(kit['style']), avoid_chars=len(kit['avoid']), palette_set=bool(kit['palette']),
               logos=[{k: l[k] for k in ('file', 'variant', 'original_size', 'trimmed_size')} for l in kit['logos']])
    pairs = {}
    for label, shade in (('on_light_corner', 255), ('on_dark_corner', 0)):
        from PIL import Image
        logo, _ = pick_logo(kit, Image.new('RGB', (100, 100), (shade,) * 3))
        pairs[label] = logo['file'] if logo else None
    out['picks'] = pairs
    return out

def generate(prompt, brand='Test'):
    kit = get_kit(brand)
    prompt = with_style(prompt, kit)
    with LOCK:
        st, now = load(), time.time()
        day = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
        attempts = []
        for name, fn, limit in PROVIDERS:
            p = st.setdefault(name, {})
            if p.get('day') != day:
                p['day'], p['used'] = day, 0
            if p.get('used', 0) >= limit:
                attempts.append({'provider': name, 'error': 'daily soft limit reached'})
                continue
            if p.get('cooldown_until', 0) > now:
                attempts.append({'provider': name, 'error': 'cooling down'})
                continue
            img, err, used_generic = None, None, False
            for tryno, pr in enumerate((prompt, GENERIC % brand)):
                try:
                    img = to_jpeg(fn(pr))
                    if not img:
                        raise ValueError('result was not a usable JPEG')
                    used_generic = tryno == 1
                    break
                except Exception as e:
                    cd, prompt_problem, msg = classify(e)
                    err = (cd, msg)
                    if not (prompt_problem and tryno == 0):
                        break
                    attempts.append({'provider': name, 'error': msg + ' (retrying with a generic prompt)'})
            if img is None:
                cd, msg = err
                p['cooldown_until'] = now + (cd or 120)
                p['last_error'] = msg
                attempts.append({'provider': name, 'error': msg})
                continue
            try:
                img, kit_note = apply_logo(img, kit)
                url = upload(img, brand)
            except Exception as e:
                json.dump(st, open(STATE, 'w'))
                return {'success': False, 'image_url': None, 'error': 'DIRECTUS_UPLOAD_FAILED', 'detail': scrub(e), 'attempts': attempts}
            p['used'] = p.get('used', 0) + 1
            p['last_error'] = None
            json.dump(st, open(STATE, 'w'))
            return {'success': True, 'image_url': url, 'used_model': name, 'brand': brand, 'bytes': len(img), 'used_generic_prompt': used_generic, 'kit': kit_note, 'attempts': attempts}
        json.dump(st, open(STATE, 'w'))
        return {'success': False, 'image_url': None, 'error': 'ALL_PROVIDERS_FAILED', 'attempts': attempts}

class Handler(BaseHTTPRequestHandler):
    def send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        if u.path == '/health':
            return self.send(200, {'ok': True, 'state': load()})
        if u.path == '/kit':
            return self.send(200, kit_report((qs.get('brand') or [''])[0], qs.get('fresh') == ['1']))
        self.send(404, {'error': 'not found'})
    def do_POST(self):
        if self.path != '/generate':
            return self.send(404, {'error': 'not found'})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
        except Exception:
            return self.send(400, {'error': 'bad json'})
        prompt = str(body.get('prompt') or '').strip()[:1000]
        if not prompt:
            return self.send(400, {'error': 'prompt required'})
        self.send(200, generate(prompt, str(body.get('brand') or 'Test')))
    def log_message(self, *a):
        pass

if __name__ == '__main__':
    if len(sys.argv) > 3 and sys.argv[1] == 'serve':
        ThreadingHTTPServer((sys.argv[2], int(sys.argv[3])), Handler).serve_forever()
    else:
        out = generate(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'Test')
        print(json.dumps(out))
        sys.exit(0 if out['success'] else 1)
