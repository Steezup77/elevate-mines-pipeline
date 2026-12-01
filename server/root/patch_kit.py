#!/usr/bin/env python3
"""Adds the brand kit to image_service.py: style from the brands collection in the prompt,
logo from brand-assets/<brand> overlaid bottom-right, and GET /kit.
Dry run by default (checks anchors + compiles the result). APPLY=1 writes, after a backup."""
import os, shutil, sys, time

TARGET = os.environ.get('TARGET', '/root/image_service.py')
APPLY = os.environ.get('APPLY') == '1'

KIT = r'''# ---- brand kit: style notes from Directus + real logo overlay ----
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

'''

EDITS = [
 ("def generate(prompt, brand='Test'):\n    with LOCK:\n",
  KIT + "def generate(prompt, brand='Test'):\n    kit = get_kit(brand)\n    prompt = with_style(prompt, kit)\n    with LOCK:\n"),
 ("                url = upload(img, brand)\n",
  "                img, kit_note = apply_logo(img, kit)\n                url = upload(img, brand)\n"),
 ("'used_generic_prompt': used_generic, ", "'used_generic_prompt': used_generic, 'kit': kit_note, "),
 ("        self.send(200, {'ok': True, 'state': load()} if self.path == '/health' else {'error': 'not found'})\n",
  "        u = urllib.parse.urlparse(self.path)\n        qs = urllib.parse.parse_qs(u.query)\n        if u.path == '/health':\n            return self.send(200, {'ok': True, 'state': load()})\n"
  "        if u.path == '/kit':\n            return self.send(200, kit_report((qs.get('brand') or [''])[0], qs.get('fresh') == ['1']))\n        self.send(404, {'error': 'not found'})\n"),
]

src = open(TARGET).read()
if '# ---- brand kit' in src:
    sys.exit('Already patched: ' + TARGET)
new = src
for old, rep in EDITS:
    if new.count(old) != 1:
        sys.exit('Anchor not found exactly once, nothing changed:\n' + old[:120])
    new = new.replace(old, rep)
compile(new, TARGET, 'exec')
print('Patch checks passed: 4 edits apply cleanly and the result compiles (%d -> %d lines).' % (src.count('\n'), new.count('\n')))
if not APPLY:
    print('DRY RUN: nothing written. Re-run with APPLY=1 to apply.')
    sys.exit(0)
bak = TARGET + '.bak-kit-' + time.strftime('%Y%m%d%H%M%S')
shutil.copy2(TARGET, bak)
open(TARGET, 'w').write(new)
print('Backup:', bak, '\nPatched:', TARGET, '\nNow run: pm2 restart image-service')
