const fs = require('fs');
const STATE = '/opt/elevate-mines/bot/comment-state.json';
const DIRECTUS = '<REDACTED:PUBLIC_URL>';
const GRAPH = 'https://graph.facebook.com';

const env = {};
try {
  for (const l of fs.readFileSync('/root/.elevate.env', 'utf8').split('\n')) {
    const m = /^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$/.exec(l);
    if (m) env[m[1]] = m[2].replace(/^['"]|['"]$/g, '');
  }
} catch (e) {}
const TOKEN = env.DIRECTUS_TOKEN || process.env.DIRECTUS_TOKEN;
const AI_URL = env.COMMENT_AI_URL || process.env.COMMENT_AI_URL;

let state = { next: 1, seen: {}, drafts: {} };
try { state = Object.assign(state, JSON.parse(fs.readFileSync(STATE, 'utf8'))); } catch (e) {}
const save = () => { fs.writeFileSync(STATE + '.tmp', JSON.stringify(state)); fs.renameSync(STATE + '.tmp', STATE); };

const jget = async (url, opts) => {
  const r = await fetch(url, opts);
  const t = await r.text();
  let j;
  try { j = JSON.parse(t); } catch (e) { j = { raw: t.slice(0, 200) }; }
  if (!r.ok || j.error) throw new Error((j.error && (j.error.message || JSON.stringify(j.error))) || ('HTTP ' + r.status));
  return j;
};
const dir = (p) => jget(DIRECTUS + p, { headers: { Authorization: 'Bearer ' + TOKEN } });

const SPAM = /(https?:\/\/|www\.|\.com\b|dm me|whatsapp|telegram|crypto|forex|followers|promo|click (the )?link)/i;

async function draft(brand, c) {
  const prompt = 'You are replying, as the brand ' + brand.name + ', to an Instagram comment on its own post. ' +
    (brand.voice_notes ? 'Voice notes: ' + brand.voice_notes + '. ' : '') +
    'Comment from @' + c.username + ': "' + c.text + '". ' +
    'Write one short, natural reply of at most 150 characters in the brand voice. No hashtags, do not promise anything, do not invent facts, prices or links. ' +
    'If the comment is spam, abusive, a sales pitch, or needs a real person to answer, reply with exactly SKIP. Reply with only the reply text.';
  const r = await jget(AI_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ type: 'text', prompt: prompt, brand: brand.name }) });
  return String(r.result || '').replace(/^["'\s]+|["'\s]+$/g, '').replace(/\*\*/g, '').replace(/\s+/g, ' ').slice(0, 300);
}

async function collect() {
  const notes = [];
  const brands = (await dir('/items/brands?limit=-1&fields=id,name,voice_notes,ig_business_account_id,ig_page_token')).data || [];
  for (const b of brands) {
    if (!b.ig_business_account_id || !b.ig_page_token) { notes.push(b.name + ': Instagram not connected'); continue; }
    try {
      const tk = '&access_token=' + encodeURIComponent(b.ig_page_token);
      const base = GRAPH + '/' + b.ig_business_account_id;
      const me = await jget(base + '?fields=username' + tk);
      const media = await jget(base + '/media?fields=id,permalink&limit=5' + tk);
      const f = encodeURIComponent('id,text,username,timestamp,replies{username}');
      let added = 0;
      for (const m of media.data || []) {
        if (added >= 5) break;
        const cs = await jget(GRAPH + '/' + m.id + '/comments?fields=' + f + '&limit=25' + tk);
        for (const c of cs.data || []) {
          if (added >= 5) break;
          if (state.seen[c.id]) continue;
          if (Date.now() - Date.parse(c.timestamp) > 7 * 864e5) { state.seen[c.id] = 'old'; continue; }
          if (c.username === me.username) { state.seen[c.id] = 'own'; continue; }
          const replied = ((c.replies && c.replies.data) || []).some(r => r.username === me.username);
          if (replied) { state.seen[c.id] = 'replied'; continue; }
          if (!c.text || SPAM.test(c.text)) { state.seen[c.id] = 'spam'; continue; }
          let reply = '';
          try { reply = await draft(b, c); } catch (e) { notes.push(b.name + ': AI failed - ' + e.message); continue; }
          if (!reply || /^skip\b/i.test(reply)) { state.seen[c.id] = 'skipped'; continue; }
          const n = state.next++;
          state.seen[c.id] = 'drafted';
          state.drafts[n] = { brand: b.id, brandName: b.name, comment: c.id, user: c.username, text: c.text.slice(0, 500), reply: reply, link: m.permalink, status: 'pending' };
          added++;
          save();
          await send(n);
        }
      }
    } catch (e) { notes.push(b.name + ': ' + e.message); }
  }
  return notes;
}

let bot, chat;
const kb = (n) => ({ inline_keyboard: [[{ text: '✅ Reply', callback_data: 'cr:ok:' + n }, { text: '❌ Skip', callback_data: 'cr:no:' + n }]] });
const card = (d) => ('💬 ' + d.brandName + ' · @' + d.user + '\n' + d.link + '\n\n"' + d.text + '"\n\n✍️ Draft reply:\n' + d.reply + '\n\n(Reply to this message with your own text to change the draft.)').slice(0, 4000);

async function send(n) {
  const d = state.drafts[n];
  const m = await bot.sendMessage(chat, card(d), { reply_markup: kb(n), disable_web_page_preview: true });
  d.msg = m.message_id;
  save();
}

let running = false;
async function run() {
  if (running) return ['already running'];
  running = true;
  try { const notes = await collect(); save(); return notes; }
  catch (e) { console.error('comment-replies:', e.message); return ['error: ' + e.message]; }
  finally { running = false; }
}

module.exports = (b, opts) => {
  bot = b;
  chat = opts.chat;
  if (!chat) { console.error('comment-replies: no chat id, not starting'); return; }
  if (!TOKEN || !AI_URL) console.error('comment-replies: DIRECTUS_TOKEN or COMMENT_AI_URL missing');

  bot.on('callback_query', async (q) => {
    const m = /^cr:(ok|no):(\d+)$/.exec(q.data || '');
    if (!m || !q.message || String(q.message.chat.id) !== String(chat)) return;
    const d = state.drafts[m[2]];
    const edit = (t, k) => bot.editMessageText(t.slice(0, 4000), { chat_id: q.message.chat.id, message_id: q.message.message_id, reply_markup: k || { inline_keyboard: [] }, disable_web_page_preview: true }).catch(() => {});
    if (!d || d.status !== 'pending') return edit('(already handled)');
    if (m[1] === 'no') { d.status = 'skipped'; save(); return edit('🗑 Skipped\n\n' + card(d)); }
    d.status = 'posting';
    save();
    try {
      const br = (await dir('/items/brands/' + d.brand + '?fields=ig_page_token')).data;
      const body = new URLSearchParams({ message: d.reply, access_token: br.ig_page_token });
      await jget(GRAPH + '/' + d.comment + '/replies', { method: 'POST', body: body });
      d.status = 'posted';
      save();
      await edit('✅ Replied\n\n' + card(d));
    } catch (e) {
      d.status = 'pending';
      save();
      await edit('❌ Not posted: ' + String(e.message).slice(0, 300) + '\n\n' + card(d), kb(m[2]));
    }
  });

  bot.on('message', async (msg) => {
    if (!msg.reply_to_message || !msg.text || msg.text.startsWith('/') || String(msg.chat.id) !== String(chat)) return;
    const n = Object.keys(state.drafts).find(k => state.drafts[k].msg === msg.reply_to_message.message_id && state.drafts[k].status === 'pending');
    if (!n) return;
    const d = state.drafts[n];
    d.reply = msg.text.slice(0, 300);
    save();
    await bot.editMessageText(card(d), { chat_id: msg.chat.id, message_id: d.msg, reply_markup: kb(n), disable_web_page_preview: true }).catch(() => {});
    bot.sendMessage(msg.chat.id, 'Draft updated. Tap ✅ Reply on the card to post it.');
  });

  bot.onText(/^\/comments$/, async (msg) => {
    if (String(msg.chat.id) !== String(chat)) return;
    bot.sendMessage(msg.chat.id, 'Checking comments...');
    const before = state.next;
    const notes = await run();
    bot.sendMessage(msg.chat.id, (state.next - before) + ' new draft(s).' + (notes.length ? '\n' + notes.join('\n') : ''));
  });

  setTimeout(run, 60000);
  setInterval(run, 30 * 60 * 1000);
};
