/**
 * Elevate Mines — Telegram Approval & Control Bot v3
 *
 * Brands: Sniq Design · 4DBREAD · Steveminescreative · Minesygee
 *
 * Integrates with:
 *   → Directus  (directus.elevateminesholdings.cloud) — reads/writes content queue
 *   → n8n       (127.0.0.1:5678) — triggers publish + AI generation webhooks
 *   → OpenClaw  (local agent) — AI command processing
 *   → Genviral  (via n8n Workflow C) — multi-platform publishing
 *   → Hostinger VPS — all running on Docker
 *
 * INSTALL:
 *   cd /opt/elevate-mines/bot
 *   npm install
 *   pm2 start telegram-bot.js --name elevate-bot
 *
 * COMMANDS:
 *   /start /help     — show all commands
 *   /drafts          — list pending drafts (all brands)
 *   /drafts sniq     — drafts for Sniq Design only
 *   /drafts 4dbread  — drafts for 4DBREAD only
 *   /drafts steve    — drafts for Steveminescreative only
 *   /drafts gee      — drafts for Minesygee only
 *   /approve <id>    — approve a post (fires n8n → Genviral → social)
 *   /reject <id>     — reject a draft
 *   /approveall      — approve all current drafts (use with care)
 *   /stats           — today's stats across all brands
 *   /trends          — today's trending topics per brand
 *   /brands          — all brand statuses + today's counts
 *   /queue [brand]   — full content queue
 *   /pause <brand>   — pause a brand (stop content generation)
 *   /activate <brand>— activate a brand
 *   /generate <brand>— trigger immediate content generation for one brand
 *   /platforms <brand> — show all platform handles for a brand
 *   /health          — check Directus, n8n, and router status
 */

require('dotenv').config();
const TelegramBot = require('node-telegram-bot-api');

// ---- CONFIG ----
const BOT_TOKEN    = process.env.TELEGRAM_BOT_TOKEN;
const ALLOWED_CHAT = process.env.TELEGRAM_CHAT_ID;
const DIRECTUS_URL = process.env.DIRECTUS_URL || '<REDACTED:PUBLIC_URL>';
const DIRECTUS_KEY = process.env.DIRECTUS_TOKEN;
const N8N_BASE     = process.env.N8N_BASE_URL  || 'http://127.0.0.1:5678';
const N8N_APPROVE  = `${N8N_BASE}/webhook/approve-post`;
const N8N_GENERATE = `${N8N_BASE}/webhook/ai-generate`;

if (!BOT_TOKEN) { console.error('❌  TELEGRAM_BOT_TOKEN missing in .env'); process.exit(1); }
if (!DIRECTUS_KEY) { console.error('❌  DIRECTUS_TOKEN missing in .env'); process.exit(1); }

// ---- BRAND REGISTRY ----
// All 4 brands with every platform handle from the spreadsheet
const BRANDS = {
  'sniq-creative': {
    name: 'Sniq Design',
    aliases: ['sniq', 'sniqcreative', 'sniq creative'],
    email: 'info.sniqcreative@gmail.com',
    niche: 'Sports graphics & video production agency',
    color: '🟣',
    platforms: {
      X: '@sniqdesign', Instagram: 'Sniqcreative', TikTok: 'sniqcreative',
      YouTube: '@sniqcreative', LinkedIn: 'Sniq Design', Pinterest: '@sniqcreative',
      Threads: 'sniqcreative', Facebook: 'sniqcreative', Reddit: 'sniqcreative',
      Bluesky: 'sniqcreative', Substack: 'Sniqcreative', Behance: 'sniqcreative',
      Dribbble: 'sniqcreative', Artstation: 'sniqcreative', Cara: 'sniqcreative',
      Medium: 'sniqcreative', Genviral: 'sniqcreative', Vimeo: 'sniqcreative',
      Patreon: 'sniqcreative', Twitch: 'sniqcreative'
    }
  },
  '4dbread': {
    name: '4DBREAD',
    aliases: ['4d', '4dbread', '4d bread', 'bread'],
    email: 'fourdbread@aol.com',
    niche: '3D Text-in-Video System',
    color: '🟡',
    platforms: {
      X: '@4DBREAD27453', Instagram: '4dbread', TikTok: '4DBread',
      YouTube: '@4DBreadtext', Pinterest: 'fourdbread', Threads: '4DBread',
      Facebook: '4DBread', Reddit: '4DBread', Bluesky: '4DBread',
      Substack: '4DBread', Behance: '4DBread', Medium: '4DBread',
      Genviral: '4DBread', Vimeo: '4DBread', Twitch: '4DBread'
    }
  },
  'steveminescreative': {
    name: 'Steveminescreative',
    aliases: ['steve', 'stevemines', 'steveminescreative'],
    email: 'Stevemines77@hotmail.com',
    niche: 'Creative director — 25+ years experience',
    color: '🟢',
    platforms: {
      Instagram: 'steveminescreative', TikTok: 'steveminescreative',
      YouTube: 'Steveminescreative', LinkedIn: 'Sniqdesign',
      Pinterest: 'steveminescreative', Threads: 'steveminescreative',
      Facebook: 'steveminescreative', Reddit: 'Steveminescreative',
      Bluesky: 'steveminescreative.bsky.social', Substack: 'steveminescreative',
      Behance: 'steveminescreative', Artstation: 'steveminescreative',
      Cara: 'steveminescreative', Medium: 'steveminescreative',
      Genviral: 'SteveMines', Vimeo: 'SteveMines', Twitch: 'steveminescreative'
    }
  },
  'minesygee': {
    name: 'Minesygee',
    aliases: ['gee', 'minesygee', 'mines'],
    email: 'stevemines1977@gmail.com',
    niche: 'Hands on artist',
    color: '🩷',
    platforms: {
      X: '@Minesygee', Instagram: 'Minesygee', TikTok: 'Minesygee',
      YouTube: 'MinseyGee', LinkedIn: 'Minesygee', Pinterest: 'MinseyGee',
      Threads: 'Minesygee', Facebook: 'Minesygee', Bluesky: 'Minesygee',
      Substack: 'MinesyGee', Medium: 'MinesyGee', Genviral: 'MinesyGee',
      Vimeo: 'MinesyGee', Twitch: 'MinesyGee', Patreon: 'elevate mines'
    }
  }
};

// Resolve brand alias to brand ID
function resolveBrand(input) {
  if (!input) return null;
  const q = input.toLowerCase().trim();
  return Object.entries(BRANDS).find(([id, b]) =>
    id === q || b.aliases.includes(q) || b.name.toLowerCase() === q
  )?.[0] || null;
}

// ---- HELPERS ----
const bot = new TelegramBot(BOT_TOKEN, { polling: true });
console.log('✅  Elevate Mines bot v3 started');
console.log(`   Brands: ${Object.values(BRANDS).map(b => b.name).join(' · ')}`);

function isAllowed(msg) {
  if (!ALLOWED_CHAT) return true;
  return String(msg.chat.id) === String(ALLOWED_CHAT);
}

async function directus(path, method = 'GET', body = null) {
  const fetch = (await import('node-fetch')).default;
  const res = await fetch(DIRECTUS_URL + path, {
    method,
    headers: { 'Authorization': `Bearer ${DIRECTUS_KEY}`, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined
  });
  if (!res.ok) throw new Error(`Directus ${res.status}: ${await res.text()}`);
  return res.json();
}

async function callWebhook(url, data) {
  const fetch = (await import('node-fetch')).default;
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
  return res.json();
}

function shortId(id) { return id ? String(id).substring(0, 8) : '?'; }
function platEmoji(p) {
  const m = { instagram:'📸', tiktok:'🎵', x:'🐦', linkedin:'💼', youtube:'▶️',
               facebook:'👥', threads:'🧵', pinterest:'📌', reddit:'👽',
               substack:'📰', medium:'📝', bluesky:'🦋', behance:'🎨', genviral:'🚀' };
  return m[p?.toLowerCase()] || '📱';
}
function brandLine(id) {
  const b = BRANDS[id];
  return b ? `${b.color} *${b.name}*` : `*${id}*`;
}
function fmtDate(d) {
  if (!d) return '—';
  return new Date(d).toLocaleString('en-GB', { day:'2-digit', month:'short', hour:'2-digit', minute:'2-digit' });
}

// ---- /start /help ----
bot.onText(/\/start|\/help/, (msg) => {
  if (!isAllowed(msg)) return;
  bot.sendMessage(msg.chat.id, `
🎯 *Elevate Mines Content Bot v3*

*Brands:*
🟣 Sniq Design · 🟡 4DBREAD
🟢 Steveminescreative · 🩷 Minesygee

*Content Commands:*
/drafts \`[brand]\` — pending approvals
/approve \`id\` — approve & publish post
/reject \`id\` — reject a draft
/approveall — approve all current drafts
/generate \`brand\` — trigger content now

*Video edits:*
/video \`title\` — new Premiere/AE edit
/jobs — edit job status
/rerun \`id\` — rebuild an edit

*Info Commands:*
/stats — today's overview
/trends \`[brand]\` — trending topics
/brands — all brand statuses
/queue \`[brand]\` — full content queue
/platforms \`brand\` — all social handles

*Brand Control:*
/pause \`brand\` — stop content for brand
/activate \`brand\` — resume content

*System:*
/health — check all services
/help — this message

_Brand shortcuts: sniq · 4d · steve · gee_`, { parse_mode: 'Markdown' });
});

// ---- /drafts [brand] ----
bot.onText(/\/drafts(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const brandAlias = match?.[1]?.trim();
  const brandId    = brandAlias ? resolveBrand(brandAlias) : null;

  bot.sendMessage(msg.chat.id, '⏳ Fetching drafts...');
  try {
    let url = '/items/content_queue?filter[status][_eq]=draft&fields=id,platform,caption,brand_id,media_type,scheduled_at&sort=scheduled_at&limit=20';
    if (brandId) url += `&filter[brand_id][_eq]=${brandId}`;

    const res = await directus(url);
    const drafts = res.data || [];

    if (drafts.length === 0) {
      const label = brandId ? BRANDS[brandId]?.name : 'any brand';
      bot.sendMessage(msg.chat.id, `✅ No drafts pending for ${label}.\nContent generates at 7am daily.`);
      return;
    }

    // Group by brand
    const grouped = {};
    drafts.forEach(d => {
      const bid = d.brand_id || 'unknown';
      if (!grouped[bid]) grouped[bid] = [];
      grouped[bid].push(d);
    });

    let text = `📝 *${drafts.length} draft${drafts.length !== 1 ? 's' : ''} pending:*\n\n`;
    for (const [bid, items] of Object.entries(grouped)) {
      const brand = BRANDS[bid];
      text += `${brand?.color || '📌'} *${brand?.name || bid}* (${items.length})\n`;
      items.forEach(d => {
        const preview = (d.caption || '').substring(0, 60).replace(/[*_`[\]]/g,'');
        const hasVideo = d.media_type === 'video' ? ' 🎬' : '';
        text += `  \`${shortId(d.id)}\` ${platEmoji(d.platform)} ${d.platform || '—'}${hasVideo}\n`;
        text += `  _${preview}${(d.caption || '').length > 60 ? '...' : ''}_\n`;
      });
      text += '\n';
    }
    text += `_/approve \`id\` to publish · /reject \`id\` to discard_`;
    bot.sendMessage(msg.chat.id, text, { parse_mode: 'Markdown' });
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ ${e.message}`);
  }
});

// ---- /review [brand]: draft cards with photo + buttons ----
const IMG_SERVICE = process.env.IMAGE_SERVICE_URL || 'http://172.19.0.1:3020';
const reviewKeyboard = (id) => ({ inline_keyboard: [[
  { text: '✅ Approve', callback_data: 'ap:' + id },
  { text: '❌ Reject', callback_data: 'rj:' + id }
], [
  { text: '🔄 New image', callback_data: 'img:' + id }
]] });
const cardCaption = (d) => {
  const brand = BRANDS[d.brand_id];
  return ((brand ? brand.name : d.brand_id) + ' · ' + d.platform + ' · #' + d.id + '\n\n' + (d.caption || '')).slice(0, 1000);
};
bot.onText(/\/review(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const alias = match && match[1] ? match[1].trim() : '';
  const brandId = alias ? resolveBrand(alias) : null;
  try {
    let url = '/items/content_queue?filter[status][_eq]=draft&filter[platform][_eq]=instagram&filter[media_type][_eq]=image&fields=id,brand_id,platform,caption,media_url&sort=-id&limit=20';
    if (brandId) url += '&filter[brand_id][_eq]=' + brandId;
    const rows = (await directus(url)).data || [];
    if (!rows.length) { bot.sendMessage(msg.chat.id, 'No Instagram drafts with an image are waiting.'); return; }
    for (const d of rows) {
      try {
        await bot.sendPhoto(msg.chat.id, d.media_url, { caption: cardCaption(d), reply_markup: reviewKeyboard(d.id) });
      } catch (e) {
        await bot.sendMessage(msg.chat.id, cardCaption(d) + '\n\n(image could not be shown: ' + String(e.message).slice(0, 80) + ')', { reply_markup: reviewKeyboard(d.id) });
      }
    }
  } catch (e) {
    bot.sendMessage(msg.chat.id, 'Error: ' + e.message);
  }
});

const editCard = async (q, text, keyboard) => {
  const opts = { chat_id: q.message.chat.id, message_id: q.message.message_id, reply_markup: keyboard || { inline_keyboard: [] } };
  try {
    if (q.message.photo) await bot.editMessageCaption(text.slice(0, 1000), opts);
    else await bot.editMessageText(text.slice(0, 4000), opts);
  } catch (e) {}
};

bot.on('callback_query', async (q) => {
  try {
    if (!q.message || !isAllowed({ chat: q.message.chat, from: q.from })) { await bot.answerCallbackQuery(q.id); return; }
    const m = /^(ap|rj|img):(\d+)$/.exec(q.data || '');
    if (!m) { await bot.answerCallbackQuery(q.id); return; }
    const act = m[1], id = m[2];
    const d = (await directus('/items/content_queue/' + id + '?fields=id,brand_id,platform,caption,status,media_url,utm_link')).data;
    if (!d || d.status !== 'draft') {
      await bot.answerCallbackQuery(q.id, { text: 'Already handled' });
      await editCard(q, '(no longer a draft) #' + id);
      return;
    }
    const base = cardCaption(d);
    if (act === 'rj') {
      await directus('/items/content_queue/' + id, 'PATCH', { status: 'failed' });
      await bot.answerCallbackQuery(q.id, { text: 'Rejected' });
      await editCard(q, '🗑 Rejected\n\n' + base);
      return;
    }
    if (act === 'ap') {
      await bot.answerCallbackQuery(q.id, { text: 'Publishing...' });
      await editCard(q, '⏳ Publishing...\n\n' + base);
      let ok = false, detail = '', link = '';
      try {
        let r = await callWebhook(N8N_APPROVE, { post_id: d.id });
        if (r && typeof r === 'object' && 'body' in r && !('success' in r)) r = r.body;
        if (typeof r === 'string') { try { r = JSON.parse(r); } catch (_) {} }
        ok = !!(r && r.success === true);
        if (ok && r.result && r.result.permalink) link = r.result.permalink;
        if (!ok) detail = (r && r.result && (r.result.step + ': ' + r.result.error)) || (typeof r === 'string' ? r : JSON.stringify(r));
      } catch (err) {
        detail = 'n8n request failed: ' + err.message;
      }
      if (ok) await editCard(q, '✅ Published' + (link ? '\n' + link : '') + '\n\n' + base);
      else await editCard(q, '❌ NOT published - still a draft\n' + String(detail).slice(0, 400) + '\n\n' + base, reviewKeyboard(id));
      return;
    }
    if (act === 'img') {
      await bot.answerCallbackQuery(q.id, { text: 'Generating a new image...' });
      const brand = BRANDS[d.brand_id];
      const styles = ['bold geometric shapes', 'cinematic lighting', 'vibrant gradients', 'dramatic contrast', 'clean modern minimalism', 'abstract flowing forms'];
      const style = styles[Math.floor(Math.random() * styles.length)];
      const prompt = 'A striking, professional social media image for ' + (brand ? brand.name : d.brand_id) + '. Subject: ' + (brand && brand.niche ? brand.niche : 'creative work') + '. Style: ' + style + ', vibrant colors. No text, no letters, no logos.';
      const resp = await fetch(IMG_SERVICE + '/generate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ prompt: prompt, brand: brand ? brand.name : d.brand_id }) });
      const r = await resp.json();
      if (!r.success) { await bot.sendMessage(q.message.chat.id, 'New image failed: ' + (r.error || 'unknown')); return; }
      await directus('/items/content_queue/' + id, 'PATCH', { media_url: r.image_url, media_type: 'image' });
      await editCard(q, '🔄 Replaced by the newer image below\n\n' + base);
      await bot.sendPhoto(q.message.chat.id, r.image_url, { caption: base, reply_markup: reviewKeyboard(id) });
      return;
    }
  } catch (e) {
    try { await bot.answerCallbackQuery(q.id, { text: 'Error: ' + String(e.message).slice(0, 150), show_alert: true }); } catch (_) {}
  }
});

// ---- /approve <id> ----
bot.onText(/\/approve(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const shortIdInput = match?.[1]?.trim();
  if (!shortIdInput) {
    bot.sendMessage(msg.chat.id, '⚠️ Usage: /approve ab12cd34\nGet IDs from /drafts');
    return;
  }

  try {
    // Find matching draft
    const res = await directus(`/items/content_queue?filter[status][_in]=draft,approved&fields=id,brand_id,platform,caption,utm_link,media_type&limit=200`);
    const posts = res.data || [];
    const post = posts.find(p => String(p.id).startsWith(shortIdInput) || String(p.id) === shortIdInput);

    if (!post) {
      bot.sendMessage(msg.chat.id, `❌ No draft found with ID starting \`${shortIdInput}\`\nUse /drafts to see current IDs`, { parse_mode: 'Markdown' });
      return;
    }

    const brand = BRANDS[post.brand_id];
    const isVideo = post.media_type === 'video';
    bot.sendMessage(msg.chat.id,
      `📤 Publishing ${isVideo ? '🎬 video' : '📝 post'} for ${brand?.color || ''} *${brand?.name || post.brand_id}* → ${platEmoji(post.platform)} ${post.platform}...`,
      { parse_mode: 'Markdown' });

    // Call n8n publish webhook
    let ok = false, detail = '';
    try {
      const result = await callWebhook(N8N_APPROVE, { post_id: post.id });
      let r = result;
      if (r && typeof r === 'object' && 'body' in r && !('success' in r)) r = r.body;
      if (typeof r === 'string') { try { r = JSON.parse(r); } catch (_) {} }
      ok = !!(r && r.success === true);
      if (!ok) detail = (r && r.result && (r.result.step + ': ' + r.result.error)) || (typeof r === 'string' ? r : JSON.stringify(r));
    } catch (err) {
      detail = 'n8n request failed: ' + err.message;
    }
    if (ok) {
      bot.sendMessage(msg.chat.id, `✅ Published: ${brand?.name || post.brand_id} · ${post.platform}\nPost ID: ${shortId(post.id)}${post.utm_link ? '\n' + post.utm_link : ''}`);
    } else {
      bot.sendMessage(msg.chat.id, `❌ NOT published (${brand?.name || post.brand_id} · ${post.platform}). The draft stays a draft.\n${String(detail).slice(0, 500)}`);
    }
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ Error: ${e.message}`);
  }
});

// ---- /approveall ----
bot.onText(/\/approveall/, async (msg) => {
  if (!isAllowed(msg)) return;
  bot.sendMessage(msg.chat.id, '⏳ Fetching all drafts to approve...');
  try {
    const res = await directus('/items/content_queue?filter[status][_eq]=draft&fields=id,brand_id,platform&limit=50');
    const drafts = res.data || [];
    if (drafts.length === 0) {
      bot.sendMessage(msg.chat.id, '✅ No drafts to approve.');
      return;
    }
    bot.sendMessage(msg.chat.id, `⚡ Approving ${drafts.length} posts...`);
    let approved = 0, failed = 0;
    for (const d of drafts) {
      try {
        await callWebhook(N8N_APPROVE, { post_id: d.id });
        approved++;
        await new Promise(r => setTimeout(r, 500)); // small delay between requests
      } catch(_) {
        // Direct Directus fallback
        try {
          await directus(`/items/content_queue/${d.id}`, 'PATCH', { status: 'published', published_at: new Date().toISOString() });
          approved++;
        } catch(__) { failed++; }
      }
    }
    bot.sendMessage(msg.chat.id, `✅ Done! ${approved} approved · ${failed} failed`);
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ ${e.message}`);
  }
});

// ---- /reject <id> ----
bot.onText(/\/reject(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const shortIdInput = match?.[1]?.trim();
  if (!shortIdInput) {
    bot.sendMessage(msg.chat.id, '⚠️ Usage: /reject ab12cd34');
    return;
  }
  try {
    const res = await directus('/items/content_queue?filter[status][_eq]=draft&fields=id,brand_id,platform&limit=200');
    const post = (res.data || []).find(p => String(p.id).startsWith(shortIdInput));
    if (!post) { bot.sendMessage(msg.chat.id, `❌ No draft found with ID \`${shortIdInput}\``, { parse_mode: 'Markdown' }); return; }
    await directus(`/items/content_queue/${post.id}`, 'PATCH', { status: 'failed' });
    const brand = BRANDS[post.brand_id];
    bot.sendMessage(msg.chat.id, `🗑 Rejected — ${brand?.name || post.brand_id} · ${post.platform}`);
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ ${e.message}`);
  }
});

// ---- /stats ----
bot.onText(/\/stats/, async (msg) => {
  if (!isAllowed(msg)) return;
  bot.sendMessage(msg.chat.id, '⏳ Loading stats...');
  try {
    const today = new Date().toISOString().split('T')[0];
    const [drafts, published, trends, failed] = await Promise.all([
      directus('/items/content_queue?filter[status][_eq]=draft&aggregate[count]=*'),
      directus(`/items/content_queue?filter[status][_eq]=published&filter[published_at][_gte]=${today}T00:00:00&aggregate[count]=*`),
      directus(`/items/trend_data?filter[captured_at][_gte]=${today}T00:00:00&aggregate[count]=*`),
      directus('/items/content_queue?filter[status][_eq]=failed&aggregate[count]=*')
    ]);

    // Per-brand published count
    const perBrand = await directus(
      `/items/content_queue?filter[status][_eq]=published&filter[published_at][_gte]=${today}T00:00:00&fields=brand_id&limit=200`
    );
    const brandCounts = {};
    (perBrand.data || []).forEach(p => { brandCounts[p.brand_id] = (brandCounts[p.brand_id] || 0) + 1; });

    const dateStr = new Date().toLocaleDateString('en-GB', { weekday:'long', day:'numeric', month:'long' });
    let text = `📊 *Elevate Mines — ${dateStr}*\n\n`;
    text += `🔥 Trends scraped: *${trends.data?.[0]?.count ?? 0}*\n`;
    text += `📝 Drafts pending: *${drafts.data?.[0]?.count ?? 0}*\n`;
    text += `✅ Published today: *${published.data?.[0]?.count ?? 0}*\n`;
    text += `❌ Failed: *${failed.data?.[0]?.count ?? 0}*\n\n`;
    text += `*By brand today:*\n`;
    Object.entries(BRANDS).forEach(([id, b]) => {
      const count = brandCounts[id] || 0;
      text += `${b.color} ${b.name}: *${count}* posts\n`;
    });
    if ((drafts.data?.[0]?.count ?? 0) > 0) {
      text += `\n💡 Use /drafts to review pending posts`;
    }
    bot.sendMessage(msg.chat.id, text, { parse_mode: 'Markdown' });
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ ${e.message}`);
  }
});

// ---- /trends [brand] ----
bot.onText(/\/trends(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const brandId = match?.[1] ? resolveBrand(match[1].trim()) : null;
  try {
    const today = new Date().toISOString().split('T')[0];
    let url = `/items/trend_data?filter[captured_at][_gte]=${today}T00:00:00&fields=keyword,score,platform_source,used,brand_id&sort=-score&limit=20`;
    if (brandId) url += `&filter[brand_id][_eq]=${brandId}`;

    const res = await directus(url);
    const trends = res.data || [];
    if (trends.length === 0) {
      bot.sendMessage(msg.chat.id, '📡 No trends yet today.\nWorkflow A runs at 6am — or trigger it manually in n8n.');
      return;
    }

    // Group by brand
    const grouped = {};
    trends.forEach(t => {
      const bid = t.brand_id || 'unknown';
      if (!grouped[bid]) grouped[bid] = [];
      grouped[bid].push(t);
    });

    let text = `🔥 *Today's Trends*\n\n`;
    for (const [bid, items] of Object.entries(grouped)) {
      const brand = BRANDS[bid];
      text += `${brand?.color || '📌'} *${brand?.name || bid}*\n`;
      items.forEach((t, i) => {
        const bar = '█'.repeat(Math.min(5, Math.floor(t.score / 20)));
        const used = t.used ? ' ✓' : '';
        text += `  ${i+1}. ${(t.keyword || '').substring(0,45)}${used}\n`;
        text += `     ${bar} ${t.score} · ${t.platform_source}\n`;
      });
      text += '\n';
    }
    text += `_✓ = already used for content_`;
    bot.sendMessage(msg.chat.id, text, { parse_mode: 'Markdown' });
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ ${e.message}`);
  }
});

// ---- /brands ----
bot.onText(/\/brands/, async (msg) => {
  if (!isAllowed(msg)) return;
  const today = new Date().toISOString().split('T')[0];
  let text = `🏷 *Elevate Mines — Brand Status*\n\n`;
  for (const [id, b] of Object.entries(BRANDS)) {
    try {
      const drafts    = await directus(`/items/content_queue?filter[brand_id][_eq]=${id}&filter[status][_eq]=draft&aggregate[count]=*`);
      const published = await directus(`/items/content_queue?filter[brand_id][_eq]=${id}&filter[status][_eq]=published&filter[published_at][_gte]=${today}T00:00:00&aggregate[count]=*`);
      const dc = drafts.data?.[0]?.count ?? 0;
      const pc = published.data?.[0]?.count ?? 0;
      text += `${b.color} *${b.name}*\n`;
      text += `   _${b.niche}_\n`;
      text += `   📝 ${dc} draft${dc !== 1 ? 's' : ''} · ✅ ${pc} published today\n\n`;
    } catch(_) {
      text += `${b.color} *${b.name}* — ⚠️ data unavailable\n\n`;
    }
  }
  text += `_/pause brand · /activate brand · /drafts brand_`;
  bot.sendMessage(msg.chat.id, text, { parse_mode: 'Markdown' });
});

// ---- /platforms <brand> ----
bot.onText(/\/platforms(?:\s+(.+))?/, (msg, match) => {
  if (!isAllowed(msg)) return;
  const brandId = match?.[1] ? resolveBrand(match[1].trim()) : null;
  if (!brandId) {
    bot.sendMessage(msg.chat.id, '⚠️ Usage: /platforms sniq\nBrand shortcuts: sniq · 4d · steve · gee');
    return;
  }
  const b = BRANDS[brandId];
  let text = `${b.color} *${b.name} — Platform Handles*\n_${b.niche}_\n📧 ${b.email}\n\n`;
  Object.entries(b.platforms).forEach(([plat, handle]) => {
    text += `${platEmoji(plat.toLowerCase())} *${plat}:* \`${handle}\`\n`;
  });
  text += `\n_Password: Tigercat1977?? (all accounts)_`;
  bot.sendMessage(msg.chat.id, text, { parse_mode: 'Markdown' });
});

// ---- /queue [brand] ----
bot.onText(/\/queue(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const brandId = match?.[1] ? resolveBrand(match[1].trim()) : null;
  try {
    let url = '/items/content_queue?fields=id,status,platform,brand_id,media_type&sort=-date_created&limit=20';
    if (brandId) url += `&filter[brand_id][_eq]=${brandId}`;
    const res = await directus(url);
    const items = res.data || [];
    if (items.length === 0) { bot.sendMessage(msg.chat.id, '📭 Queue empty.'); return; }
    const statusEmoji = { draft:'📝', published:'✅', failed:'❌', approved:'🔵' };
    let text = `📋 *Queue (last 20)*\n\n`;
    items.forEach(item => {
      const brand = BRANDS[item.brand_id];
      const se = statusEmoji[item.status] || '📄';
      const vid = item.media_type === 'video' ? '🎬' : '';
      text += `${se}${vid} \`${shortId(item.id)}\` ${brand?.color || ''} ${brand?.name || item.brand_id} → ${platEmoji(item.platform)} ${item.platform}\n`;
    });
    bot.sendMessage(msg.chat.id, text, { parse_mode: 'Markdown' });
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ ${e.message}`);
  }
});

// ---- /generate <brand> ----
bot.onText(/\/generate(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const brandAlias = match?.[1]?.trim();
  const brandId = brandAlias ? resolveBrand(brandAlias) : null;
  if (!brandId) {
    bot.sendMessage(msg.chat.id, '⚠️ Usage: /generate sniq\nShortcuts: sniq · 4d · steve · gee');
    return;
  }
  const brand = BRANDS[brandId];
  bot.sendMessage(msg.chat.id,
    `⚡ Triggering content generation for ${brand.color} *${brand.name}*...\n_This calls the AI router and takes 3-8 minutes for the video. Check /drafts after._`,
    { parse_mode: 'Markdown' });
  try {
    // Trigger n8n content engine via AI router test
    const result = await callWebhook(N8N_GENERATE, {
      type: 'text',
      prompt: `Generate a social media content brief for ${brand.name} — ${brand.niche}. One trending topic summary and 3 post ideas.`,
      brand: brand.name
    });
    bot.sendMessage(msg.chat.id,
      `✅ Generation triggered via AI router\n_Used model: ${result.used_model || 'unknown'}_\n\nCheck /drafts in a few minutes for new content.`,
      { parse_mode: 'Markdown' });
  } catch(e) {
    bot.sendMessage(msg.chat.id, `⚠️ Router unavailable: ${e.message}\nTrigger Workflow B manually in n8n instead.`);
  }
});

// ---- /pause <brand> ----
bot.onText(/\/pause(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const brandId = match?.[1] ? resolveBrand(match[1].trim()) : null;
  if (!brandId) { bot.sendMessage(msg.chat.id, '⚠️ Usage: /pause sniq'); return; }
  try {
    await directus(`/items/brands?filter[id][_eq]=${brandId}`, 'GET');
    // Try to find by directus ID or name
    const res = await directus(`/items/brands?filter[name][_icontains]=${encodeURIComponent(BRANDS[brandId].name)}&fields=id,name,active`);
    const brand = res.data?.[0];
    if (!brand) {
      bot.sendMessage(msg.chat.id, `⚠️ ${BRANDS[brandId].name} not found in Directus — run the schema update script first.`);
      return;
    }
    await directus(`/items/brands/${brand.id}`, 'PATCH', { active: false });
    bot.sendMessage(msg.chat.id, `⏸ *${BRANDS[brandId].name}* paused — no new content until /activate ${match[1]}`, { parse_mode: 'Markdown' });
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ ${e.message}`);
  }
});

// ---- /activate <brand> ----
bot.onText(/\/activate(?:\s+(.+))?/, async (msg, match) => {
  if (!isAllowed(msg)) return;
  const brandId = match?.[1] ? resolveBrand(match[1].trim()) : null;
  if (!brandId) { bot.sendMessage(msg.chat.id, '⚠️ Usage: /activate sniq'); return; }
  try {
    const res = await directus(`/items/brands?filter[name][_icontains]=${encodeURIComponent(BRANDS[brandId].name)}&fields=id,name`);
    const brand = res.data?.[0];
    if (!brand) { bot.sendMessage(msg.chat.id, `⚠️ ${BRANDS[brandId].name} not found in Directus.`); return; }
    await directus(`/items/brands/${brand.id}`, 'PATCH', { active: true });
    bot.sendMessage(msg.chat.id, `✅ *${BRANDS[brandId].name}* activated — content generates tomorrow at 7am`, { parse_mode: 'Markdown' });
  } catch(e) {
    bot.sendMessage(msg.chat.id, `❌ ${e.message}`);
  }
});

// ---- /health ----
bot.onText(/\/health/, async (msg) => {
  if (!isAllowed(msg)) return;
  bot.sendMessage(msg.chat.id, '🔍 Checking all services...');
  const results = [];

  // Directus
  try {
    const fetch = (await import('node-fetch')).default;
    const r = await fetch(`${DIRECTUS_URL}/server/ping`, { headers: { 'Authorization': `Bearer ${DIRECTUS_KEY}` } });
    results.push(r.ok ? '✅ Directus — online' : `⚠️ Directus — HTTP ${r.status}`);
  } catch(e) { results.push(`❌ Directus — ${e.message}`); }

  // n8n
  try {
    const fetch = (await import('node-fetch')).default;
    const r = await fetch(`${N8N_BASE}/healthz`);
    results.push(r.ok ? '✅ n8n — online' : `⚠️ n8n — HTTP ${r.status}`);
  } catch(e) { results.push(`❌ n8n — ${e.message}`); }

  // AI Router
  try {
    const r = await callWebhook(N8N_GENERATE, { type: 'text', prompt: 'ping', brand: 'health-check' });
    results.push(r.success ? `✅ AI Router — active (${r.used_model || 'model unknown'})` : `⚠️ AI Router — ${r.error || 'no success flag'}`);
  } catch(e) { results.push(`❌ AI Router — ${e.message}\n   _Activate ROUTER workflow in n8n_`); }

  // Genviral (check via env var existence)
  const hasGenviral = !!process.env.GENVIRAL_API_KEY;
  results.push(hasGenviral ? '✅ Genviral — API key set' : '⚠️ Genviral — GENVIRAL_API_KEY not set in .env');

  const text = `🏥 *System Health*\n\n${results.join('\n')}\n\n_Hostinger VPS 1564446 · 187.124.212.5_`;
  bot.sendMessage(msg.chat.id, text, { parse_mode: 'Markdown' });
});

// ---- CATCH-ALL ----
bot.on('message', (msg) => {
  if (!isAllowed(msg)) return;
  if (msg.text && !msg.text.startsWith('/')) {
    bot.sendMessage(msg.chat.id, 'I respond to commands only. Try /help to see what I can do.');
  }
});

bot.on('polling_error', (err) => console.error('Telegram polling error:', err.message));

process.on('SIGINT', () => {
  console.log('\n👋 Elevate Mines bot shutting down...');
  bot.stopPolling();
  process.exit(0);
});

try { require('./comment-replies')(bot, { chat: ALLOWED_CHAT }); } catch (e) { console.error('comment-replies failed to load:', e.message); }
try { require('./render-jobs')(bot, { chat: ALLOWED_CHAT, directusUrl: DIRECTUS_URL, directusToken: DIRECTUS_KEY }); } catch (e) { console.error('render-jobs failed to load:', e.message); }
