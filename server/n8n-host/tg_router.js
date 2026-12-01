// Telegram approval router: drafts Instagram posts with Claude, you approve in Telegram, then it publishes via the Graph API.
const DIRECTUS = '<REDACTED:PUBLIC_URL>';
const GRAPH = 'https://graph.facebook.com/v25.0';
const OWNER = String($env.TELEGRAM_CHAT_ID);
const TGURL = 'https://api.telegram.org/bot' + $env.TELEGRAM_BOT_TOKEN + '/';
const http = (o) => this.helpers.httpRequest(o);
const tg = (method, body) => http({ method: 'POST', url: TGURL + method, body: body, json: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const secrets = [$env.TELEGRAM_BOT_TOKEN, $env.ANTHROPIC_API_KEY, $env.DIRECTUS_TOKEN].filter(Boolean);
const scrub = (s) => {
  let t = String(s);
  for (const x of secrets) t = t.split(x).join('***');
  return t.replace(/EAA[A-Za-z0-9]{20,}/g, '***').slice(0, 700);
};
const errText = (e) => {
  const body = e && ((e.cause && e.cause.response && e.cause.response.data) || (e.response && e.response.body) || (e.context && e.context.data));
  let detail = '';
  if (body) {
    try { detail = ' ' + (typeof body === 'string' ? body : JSON.stringify(body.error || body)); } catch (x) {}
  }
  return scrub(((e && (e.description || e.message)) || String(e)) + detail);
};

const EXAMPLE = '/post 4dbread reel https://example.com/clip.mp4 | launch of our new 3D text tool';
const HELP = 'Commands:\n/post <brand> <image|reel|carousel> <url(s)> | <idea>\n\nExamples:\n' + EXAMPLE +
  '\n/post steveminescreative carousel https://example.com/1.jpg https://example.com/2.jpg | behind the scenes\n\n' +
  'Brand can be the name or the Directus id. Instagram fetches media from the URL, so it must be a public direct link (jpg for images, mp4 for video). ' +
  'I draft the caption. Reply to the draft to replace the caption, or use the buttons.';

const store = $getWorkflowStaticData('global');
store.drafts = store.drafts || {};
store.byMsg = store.byMsg || {};
const now = Date.now();
for (const k of Object.keys(store.drafts)) if (now - store.drafts[k].created > 7 * 864e5) delete store.drafts[k];
for (const m of Object.keys(store.byMsg)) if (!store.drafts[store.byMsg[m]]) delete store.byMsg[m];

const norm = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
async function findBrand(key) {
  const k = norm(key);
  if (!k) return null;
  const r = await http({
    method: 'GET',
    url: DIRECTUS + '/items/brands?limit=-1&fields=id,name,tone_prompt,trend_keywords,ig_business_account_id,ig_page_token',
    headers: { Authorization: 'Bearer ' + $env.DIRECTUS_TOKEN },
    json: true,
  });
  const all = r.data || [];
  return all.find((b) => String(b.id) === String(key) || norm(b.name) === k) || all.find((b) => norm(b.name).includes(k)) || null;
}

async function writeCaption(brand, type, idea, feedback) {
  const sys = 'You write Instagram captions for the brand "' + brand.name + '". Tone: ' + (brand.tone_prompt || 'friendly, confident, on-brand') +
    '. Keywords to work in where natural: ' + ((brand.trend_keywords || []).join(', ') || 'none') +
    '. Return only the caption text, ending with 3 to 6 relevant hashtags. Maximum 1800 characters.';
  const r = await http({
    method: 'POST',
    url: 'https://api.anthropic.com/v1/messages',
    headers: { 'x-api-key': $env.ANTHROPIC_API_KEY, 'anthropic-version': '2023-06-01' },
    body: {
      model: 'claude-sonnet-5-5',
      max_tokens: 700,
      system: sys,
      messages: [{ role: 'user', content: 'Post type: ' + type + '. Idea: ' + idea + (feedback ? '\n' + feedback : '') }],
    },
    json: true,
  });
  return String(r.content[0].text).trim().slice(0, 2200);
}

const typeLabel = { image: 'Image', reel: 'Reel', carousel: 'Carousel' };
const draftText = (d) =>
  'Draft ' + d.id + ' - ' + d.brandName + ' (' + typeLabel[d.type] + ', ' + d.urls.length + ' file' + (d.urls.length > 1 ? 's' : '') + ')\n\n' +
  d.caption + '\n\nReply to this message with new text to replace the caption, or use the buttons.';
const buttons = (id) => ({
  inline_keyboard: [
    [{ text: 'Approve & publish', callback_data: 'a:' + id }, { text: 'Regenerate', callback_data: 'g:' + id }],
    [{ text: 'Reject', callback_data: 'x:' + id }],
  ],
});
async function sendDraft(d) {
  const r = await tg('sendMessage', { chat_id: OWNER, text: draftText(d), reply_markup: buttons(d.id), disable_web_page_preview: true });
  d.msgId = r.result.message_id;
  store.byMsg[d.msgId] = d.id;
}

const post = (path, body, token) =>
  http({ method: 'POST', url: GRAPH + '/' + path, body: Object.assign({}, body, { access_token: token }), json: true });
const isVideo = (u) => /\.(mp4|mov)(\?|#|$)/i.test(u);
async function waitReady(id, token) {
  for (let i = 0; i < 30; i++) {
    const s = await http({ method: 'GET', url: GRAPH + '/' + id, qs: { fields: 'status_code,status', access_token: token }, json: true });
    if (s.status_code === 'FINISHED') return;
    if (s.status_code === 'ERROR' || s.status_code === 'EXPIRED') throw new Error('Instagram could not process the media: ' + (s.status || s.status_code));
    await sleep(5000);
  }
  throw new Error('Timed out waiting for Instagram to process the video');
}
async function publishPost(brand, d) {
  const ig = brand.ig_business_account_id;
  const tk = brand.ig_page_token;
  if (!ig || !tk) throw new Error('This brand has no Instagram account or token in Directus');
  secrets.push(tk);
  let creation;
  if (d.type === 'image') {
    creation = (await post(ig + '/media', { image_url: d.urls[0], caption: d.caption }, tk)).id;
  } else if (d.type === 'reel') {
    creation = (await post(ig + '/media', { media_type: 'REELS', video_url: d.urls[0], caption: d.caption, share_to_feed: true }, tk)).id;
    await waitReady(creation, tk);
  } else {
    const kids = [];
    for (const u of d.urls) {
      const body = isVideo(u) ? { media_type: 'VIDEO', video_url: u, is_carousel_item: true } : { image_url: u, is_carousel_item: true };
      const c = await post(ig + '/media', body, tk);
      if (isVideo(u)) await waitReady(c.id, tk);
      kids.push(c.id);
    }
    creation = (await post(ig + '/media', { media_type: 'CAROUSEL', children: kids.join(','), caption: d.caption }, tk)).id;
  }
  const pub = await post(ig + '/media_publish', { creation_id: creation }, tk);
  let link = '';
  try {
    const p = await http({ method: 'GET', url: GRAPH + '/' + pub.id, qs: { fields: 'permalink', access_token: tk }, json: true });
    link = p.permalink || '';
  } catch (e) {}
  return link;
}

const ok = [{ json: { ok: true } }];
const update = ($input.first().json || {}).body || {};
try {
  const cb = update.callback_query;
  const msg = update.message;
  const from = cb ? cb.from : msg && msg.from;
  if (!from || String(from.id) !== OWNER) return [{ json: { ignored: true } }];
  const say = (text) => tg('sendMessage', { chat_id: OWNER, text: String(text).slice(0, 4000), disable_web_page_preview: true });
  const clearButtons = (messageId) =>
    tg('editMessageReplyMarkup', { chat_id: OWNER, message_id: messageId, reply_markup: { inline_keyboard: [] } }).catch(() => {});

  if (cb) {
    const parts = String(cb.data || '').split(':');
    const act = parts[0];
    const id = parts[1];
    await tg('answerCallbackQuery', { callback_query_id: cb.id }).catch(() => {});
    const d = store.drafts[id];
    if (!d) { await say('That draft has expired or was already handled.'); return ok; }
    if (d.busy) { await say('Still working on draft ' + id + '.'); return ok; }
    if (act === 'x') {
      delete store.drafts[id];
      await clearButtons(cb.message.message_id);
      await say('Rejected draft ' + id + '.');
    } else if (act === 'g') {
      d.busy = true;
      try {
        const brand = await findBrand(String(d.brandId));
        d.caption = await writeCaption(brand, d.type, d.idea, 'Write a clearly different version from a previous attempt.');
      } finally { d.busy = false; }
      await clearButtons(cb.message.message_id);
      await sendDraft(d);
    } else if (act === 'a') {
      d.busy = true;
      await clearButtons(cb.message.message_id);
      await say('Publishing ' + d.brandName + ' to Instagram...');
      try {
        const brand = await findBrand(String(d.brandId));
        const link = await publishPost(brand, d);
        delete store.drafts[id];
        await say('Published for ' + d.brandName + '.' + (link ? '\n' + link : ''));
      } catch (e) {
        d.busy = false;
        await say('Publishing failed. The draft is kept, so tapping Approve again retries:\n' + errText(e));
        await sendDraft(d);
      }
    }
    return ok;
  }

  const text = String((msg && msg.text) || '').trim();
  if (!text) return ok;
  if (/^\/(start|help)\b/i.test(text)) { await say(HELP); return ok; }

  if (/^\/post\b/i.test(text)) {
    const segs = text.split('|');
    const idea = segs.slice(1).join('|').trim();
    const words = segs[0].trim().split(/\s+/).slice(1);
    const brandKey = words.shift();
    const typeWord = (words.shift() || '').toLowerCase();
    const type = { image: 'image', photo: 'image', reel: 'reel', video: 'reel', carousel: 'carousel' }[typeWord];
    const urls = words.filter((w) => /^https?:\/\//i.test(w));
    if (!brandKey || !type || !urls.length || !idea) { await say('I need: /post <brand> <image|reel|carousel> <url(s)> | <idea>\n\nExample:\n' + EXAMPLE); return ok; }
    if (type !== 'carousel' && urls.length > 1) { await say('Image and reel posts take exactly one URL. Use carousel for several.'); return ok; }
    if (type === 'carousel' && (urls.length < 2 || urls.length > 10)) { await say('A carousel needs 2 to 10 URLs.'); return ok; }
    const brand = await findBrand(brandKey);
    if (!brand) { await say('No brand matches "' + brandKey + '".'); return ok; }
    if (!brand.ig_business_account_id || !brand.ig_page_token) { await say(brand.name + ' has no Instagram account or token in Directus yet.'); return ok; }
    const d = { id: now.toString(36), created: now, brandId: brand.id, brandName: brand.name, type: type, urls: urls, idea: idea, caption: '' };
    d.caption = await writeCaption(brand, type, idea);
    store.drafts[d.id] = d;
    await sendDraft(d);
    return ok;
  }

  const replyTo = msg.reply_to_message && msg.reply_to_message.message_id;
  const did = replyTo && store.byMsg[replyTo];
  if (did && store.drafts[did] && !text.startsWith('/')) {
    const d = store.drafts[did];
    d.caption = text.slice(0, 2200);
    await clearButtons(replyTo);
    await sendDraft(d);
    return ok;
  }
  await say('I did not understand that.\n\n' + HELP);
  return ok;
} catch (e) {
  try { await tg('sendMessage', { chat_id: OWNER, text: 'Error: ' + errText(e) }); } catch (x) {}
  return [{ json: { error: errText(e) } }];
}
// END
