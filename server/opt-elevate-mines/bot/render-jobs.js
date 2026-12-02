// Render jobs (Premiere / After Effects / ffmpeg edits made by the Mac render agent).
//
//  /video <title>            new edit job; missing settings are copied from the brand's last job
//     brand: UEFA
//     footage: /Volumes/My Passport/Videos/xxx
//     music: /Volumes/My Passport/Videos/xxx/Nineteen.mp3
//     vo: /Volumes/.../Voiceover 01.mp3, /Volumes/.../Voiceover 02.mp3
//     open: premiere            (premiere | aftereffects | none)
//     script: text of VO 1 ... (repeat "script:" lines, one per voiceover; optional)
//  /jobs                     latest edit jobs and their status
//  /rerun <id>               rebuild a job
//
// When the agent marks a job "ready", the 9:16 preview is sent here with Approve / Redo / Reject.
const fs = require('fs');

module.exports = function (bot, opts) {
  const CHAT = opts.chat;
  const D = opts.directusUrl;
  const TOKEN = opts.directusToken;
  const STATE = '/opt/elevate-mines/bot/render-state.json';
  let state = { seen: {} };
  try { state = Object.assign(state, JSON.parse(fs.readFileSync(STATE, 'utf8'))); } catch (e) {}
  const save = () => { try { fs.writeFileSync(STATE, JSON.stringify(state)); } catch (e) {} };
  const allowed = (chat) => !CHAT || String(chat.id) === String(CHAT);

  async function dx(path, method = 'GET', body) {
    const r = await fetch(D + path, {
      method, headers: { Authorization: 'Bearer ' + TOKEN, 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    });
    const t = await r.text();
    if (!r.ok) throw new Error('Directus ' + r.status + ': ' + t.slice(0, 200));
    return t ? JSON.parse(t).data : null;
  }
  const ICON = { queued: '🕓', claimed: '🖥', planning: '🧠', building: '🎞', ready: '✅', approved: '👍', rejected: '🗑', failed: '⚠️' };
  const line = (j) => `${ICON[j.status] || '•'} #${j.id} ${j.title || ''} ${j.brand ? '(' + j.brand + ')' : ''} — ${j.status}`;

  function parse(text) {
    const lines = text.split('\n');
    const title = lines[0].replace(/^\/video(@\w+)?\s*/i, '').trim();
    const o = { title, scripts: [] };
    for (const l of lines.slice(1)) {
      const m = /^\s*(brand|footage|music|vo|voiceovers?|open|script|routes)\s*:\s*(.+)$/i.exec(l);
      if (!m) { if (o.scripts.length && l.trim()) o.scripts[o.scripts.length - 1] += ' ' + l.trim(); continue; }
      const k = m[1].toLowerCase(), v = m[2].trim();
      if (k === 'brand') o.brand = v;
      else if (k === 'footage') o.footage_dir = v;
      else if (k === 'music') o.music = v;
      else if (k.startsWith('vo')) o.voiceovers = v.split(/\s*[,;]\s*(?=\/)/).map(s => s.trim()).filter(Boolean);
      else if (k === 'open') o.open_in = v.toLowerCase() === 'none' ? '' : v.toLowerCase();
      else if (k === 'routes') o.routes = v;
      else if (k === 'script') o.scripts.push(v);
    }
    return o;
  }

  bot.onText(/^\/video(@\w+)?(\s|$)/i, async (msg) => {
    if (!allowed(msg.chat)) return;
    try {
      const o = parse(msg.text || '');
      if (!o.title) {
        return bot.sendMessage(msg.chat.id, 'Usage:\n/video UEFA What we do 02\nbrand: UEFA\nfootage: /Volumes/...\nmusic: /Volumes/.../track.mp3\nvo: /Volumes/.../vo1.mp3, /Volumes/.../vo2.mp3\nopen: premiere\nscript: text of voiceover 1\n\nAnything you leave out is copied from that brand\'s last job.');
      }
      const filt = o.brand ? `&filter[brand][_eq]=${encodeURIComponent(o.brand)}` : '';
      const last = (await dx(`/items/render_jobs?limit=1&sort=-id${filt}&fields=brand,footage_dir,music,voiceovers,routes,open_in,options`))[0] || {};
      const job = {
        status: 'queued', title: o.title, brand: o.brand || last.brand || '',
        footage_dir: o.footage_dir || last.footage_dir, music: o.music || last.music,
        voiceovers: o.voiceovers || last.voiceovers, routes: o.routes || last.routes || 'premiere,aftereffects,ffmpeg',
        open_in: o.open_in !== undefined ? o.open_in : (last.open_in || ''),
        options: Object.assign({}, last.options || {}, o.scripts.length ? { scripts: o.scripts } : {}),
      };
      const missing = ['footage_dir', 'music', 'voiceovers'].filter(k => !job[k] || (Array.isArray(job[k]) && !job[k].length));
      if (missing.length) return bot.sendMessage(msg.chat.id, 'Missing: ' + missing.join(', ') + '. Add them as lines (footage:, music:, vo:).');
      const r = await dx('/items/render_jobs', 'POST', job);
      state.seen[r.id] = 'queued'; save();
      bot.sendMessage(msg.chat.id, `🕓 Edit job #${r.id} queued: ${job.title}\nFootage: ${job.footage_dir}\nVO: ${job.voiceovers.length} file(s)${o.scripts.length ? ', script attached' : ''}\nThe Mac agent picks it up within ~30s.`);
    } catch (e) { bot.sendMessage(msg.chat.id, '⚠️ ' + e.message); }
  });

  bot.onText(/^\/jobs(@\w+)?$/i, async (msg) => {
    if (!allowed(msg.chat)) return;
    try {
      const rows = await dx('/items/render_jobs?limit=8&sort=-id&fields=id,title,brand,status');
      bot.sendMessage(msg.chat.id, rows.length ? '🎬 Edit jobs\n\n' + rows.map(line).join('\n') : 'No edit jobs yet. Start one with /video');
    } catch (e) { bot.sendMessage(msg.chat.id, '⚠️ ' + e.message); }
  });

  bot.onText(/^\/rerun(@\w+)?\s+#?(\d+)/i, async (msg, m) => {
    if (!allowed(msg.chat)) return;
    try {
      await dx('/items/render_jobs/' + m[2], 'PATCH', { status: 'queued', log: null });
      state.seen[m[2]] = 'queued'; save();
      bot.sendMessage(msg.chat.id, '🔁 Job #' + m[2] + ' queued again.');
    } catch (e) { bot.sendMessage(msg.chat.id, '⚠️ ' + e.message); }
  });

  const kb = (id) => ({ inline_keyboard: [[{ text: '✅ Approve', callback_data: 'rv:ok:' + id }, { text: '🔁 Redo', callback_data: 'rv:re:' + id }, { text: '🗑 Reject', callback_data: 'rv:no:' + id }]] });

  bot.on('callback_query', async (q) => {
    const m = /^rv:(ok|re|no):(\d+)$/.exec(q.data || '');
    if (!m || !q.message || !allowed(q.message.chat)) return;
    const [, act, id] = m;
    try {
      const status = act === 'ok' ? 'approved' : act === 're' ? 'queued' : 'rejected';
      await dx('/items/render_jobs/' + id, 'PATCH', { status });
      state.seen[id] = status; save();
      try { await bot.answerCallbackQuery(q.id, { text: status }); } catch (_) {}
      const note = act === 'ok' ? '👍 Approved: the Premiere sequence and AE script are on the Mac in ~/ElevateMines/render-out'
        : act === 're' ? '🔁 Rebuilding…' : '🗑 Rejected';
      try { await bot.editMessageCaption(note + '\n\n' + (q.message.caption || ''), { chat_id: q.message.chat.id, message_id: q.message.message_id, reply_markup: { inline_keyboard: [] } }); }
      catch (_) { await bot.sendMessage(q.message.chat.id, note + ' (#' + id + ')'); }
    } catch (e) { try { await bot.answerCallbackQuery(q.id, { text: 'Error: ' + e.message.slice(0, 150), show_alert: true }); } catch (_) {} }
  });

  async function watch() {
    if (!CHAT) return;
    try {
      const rows = await dx('/items/render_jobs?limit=20&sort=-id&fields=id,title,brand,status,log,preview_9x16,preview_16x9,date_updated');
      for (const j of rows) {
        const prev = state.seen[j.id];
        if (prev === j.status) continue;
        state.seen[j.id] = j.status; save();
        if (prev === undefined && !['ready', 'failed'].includes(j.status)) continue;   // first sight: only announce finished jobs
        if (j.status === 'ready') {
          const fid = j.preview_9x16 || j.preview_16x9;
          const cap = `🎬 Edit ready: #${j.id} ${j.title || ''}${j.brand ? ' (' + j.brand + ')' : ''}\n${(j.log || '').slice(0, 300)}`;
          if (fid) {
            const r = await fetch(D + '/assets/' + fid, { headers: { Authorization: 'Bearer ' + TOKEN } });
            const buf = Buffer.from(await r.arrayBuffer());
            if (buf.length < 48 * 1024 * 1024) {
              await bot.sendVideo(CHAT, buf, { caption: cap, reply_markup: kb(j.id), supports_streaming: true }, { filename: `job${j.id}.mp4`, contentType: 'video/mp4' });
              continue;
            }
          }
          await bot.sendMessage(CHAT, cap, { reply_markup: kb(j.id) });
        } else if (j.status === 'failed') {
          await bot.sendMessage(CHAT, `⚠️ Edit job #${j.id} failed\n${String(j.log || '').split('\n').filter(Boolean).slice(-3).join('\n').slice(0, 600)}`, { reply_markup: { inline_keyboard: [[{ text: '🔁 Retry', callback_data: 'rv:re:' + j.id }]] } });
        } else if (['planning', 'building'].includes(j.status) && prev === 'queued') {
          await bot.sendMessage(CHAT, `${ICON[j.status]} Job #${j.id} ${j.status}…`);
        }
      }
    } catch (e) {
      if (!/403|404/.test(e.message)) console.error('render-jobs watch:', e.message);
    }
  }
  setInterval(watch, 30000);
  setTimeout(watch, 5000);
  console.log('   render-jobs: /video /jobs /rerun enabled');
};
