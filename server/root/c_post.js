const http = (o) => this.helpers.httpRequest(o);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const GRAPH = 'https://graph.facebook.com/v25.0';
const norm = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
const post = $('Extract Post').first().json;
const brands = ($input.first().json.data) || [];
const key = norm(post.brand_id);
const brand = brands.find((b) => String(b.id) === String(post.brand_id) || norm(b.name) === key)
  || brands.find((b) => key && norm(b.name).includes(key))
  || brands.find((b) => key && norm(b.name) && key.includes(norm(b.name)));
const fail = (step, error) => [{ json: { success: false, step: step, error: error } }];
return (async () => {
  let tk = '';
  const scrub = (s) => { let t = String(s); if (tk) t = t.split(tk).join('***'); return t.replace(/EAA[A-Za-z0-9]{20,}/g, '***').slice(0, 800); };
  try {
    if (!brand) return fail('brand', 'No brand matches "' + post.brand_id + '"');
    if (!brand.ig_business_account_id || !brand.ig_page_token) return fail('brand', brand.name + ' has no Instagram account or token in Directus');
    const ig = brand.ig_business_account_id;
    tk = brand.ig_page_token;
    const urls = String(post.media_url || '').split(/[\s,]+/).filter((u) => /^https?:\/\//i.test(u));
    if (!urls.length) return fail('media', 'This post has no media_url. Instagram needs a public image or video URL.');
    const isVideo = (u) => /\.(mp4|mov)(\?|#|$)/i.test(u);
    const t = String(post.media_type || '').toLowerCase();
    const type = (urls.length > 1 || t === 'carousel') ? 'carousel' : ((t === 'reel' || t === 'video' || isVideo(urls[0])) ? 'reel' : 'image');
    if (type === 'carousel' && (urls.length < 2 || urls.length > 10)) return fail('media', 'A carousel needs 2 to 10 URLs in media_url.');
    let caption = String(post.caption || '');
    if (post.hashtags && !caption.includes(post.hashtags)) caption += '\n\n' + post.hashtags;
    caption = caption.slice(0, 2200);
    const g = (method, path, params) => http({
      method: method, url: GRAPH + '/' + path, json: true,
      qs: method === 'GET' ? Object.assign({}, params, { access_token: tk }) : undefined,
      body: method === 'POST' ? Object.assign({}, params, { access_token: tk }) : undefined,
    });
    const ready = async (id) => {
      for (let i = 0; i < 30; i++) {
        const s = await g('GET', id, { fields: 'status_code,status' });
        if (s.status_code === 'FINISHED') return;
        if (s.status_code === 'ERROR' || s.status_code === 'EXPIRED') throw new Error('Instagram could not process the media: ' + (s.status || s.status_code));
        await sleep(type === 'image' ? 2000 : 5000);
      }
      throw new Error('Timed out waiting for Instagram to process the media');
    };
    let creation;
    if (type === 'image') {
      creation = (await g('POST', ig + '/media', { image_url: urls[0], caption: caption })).id;
    } else if (type === 'reel') {
      creation = (await g('POST', ig + '/media', { media_type: 'REELS', video_url: urls[0], caption: caption, share_to_feed: true })).id;
    } else {
      const kids = [];
      for (const u of urls) {
        const c = await g('POST', ig + '/media', isVideo(u) ? { media_type: 'VIDEO', video_url: u, is_carousel_item: true } : { image_url: u, is_carousel_item: true });
        await ready(c.id);
        kids.push(c.id);
      }
      creation = (await g('POST', ig + '/media', { media_type: 'CAROUSEL', children: kids.join(','), caption: caption })).id;
    }
    await ready(creation);
    const pub = await g('POST', ig + '/media_publish', { creation_id: creation });
    let link = '';
    try { link = (await g('GET', pub.id, { fields: 'permalink' })).permalink || ''; } catch (e) {}
    return [{ json: { success: true, type: type, id: pub.id, permalink: link } }];
  } catch (e) {
    const b = e && ((e.cause && e.cause.response && e.cause.response.data) || (e.response && e.response.body) || (e.context && e.context.data));
    let d = ''; if (b) { try { d = ' ' + JSON.stringify(b.error || b); } catch (x) {} }
    return fail('graph', scrub(((e && e.message) || String(e)) + d));
  }
})();
