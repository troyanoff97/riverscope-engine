import { $, main, esc, safe, title, link } from './base.js';

const origin = ['localhost', '127.0.0.1'].includes(location.hostname)
  ? 'http://' + location.hostname + ':8080'
  : 'https://riverscope-collector.onrender.com';
const platforms = { youtube: 'YouTube', twitch: 'Twitch', kick: 'Kick' };
const topics = { poker: 'Poker', cs2: 'Counter-Strike 2', casino: 'Casino · 18+' };
const category = {
  twitch: [
    'https://www.twitch.tv/directory/category/poker',
    'https://www.twitch.tv/directory/category/counter-strike',
  ],
  kick: ['https://kick.com/category/poker', 'https://kick.com/category/counter-strike-2'],
  youtube: [
    'https://www.youtube.com/channel/UCGWkDcYbDKP9r--ym28YwAQ',
    'https://www.youtube.com/channel/UCPq2ETz4aAGo2Z-8JisDPIA',
  ],
};
function tile(x) {
  return `<a class="tile panel" rel="noopener noreferrer" target="_blank" href="${safe(x.url)}">
 ${x.thumbnail ? `<img loading="lazy" referrerpolicy="no-referrer" alt="" width="320" height="180" src="${safe(x.thumbnail)}">` : ''}
 <small>${x.live ? 'LIVE · ' : ''}${esc(x.channel)} ↗</small><b>${esc(x.title)}</b></a>`;
}
export function streams() {
  let topic = 'poker',
    provider = 'youtube',
    clips = false,
    age = false,
    version = 0;
  let current;
  main.innerHTML =
    title(
      'Streams & videos',
      'Discover broadcasts and open the originals on each platform.',
      `<label class="select"><select id="topic" aria-label="Category">${Object.entries(topics)
        .map(([id, label]) => `<option value="${id}">${label}</option>`)
        .join('')}</select><span aria-hidden="true">⌄</span></label>`,
    ) +
    `<div class="providers">${Object.entries(platforms)
      .map(([p, name]) => `<button data-id="${p}">${name}</button>`)
      .join('')}</div><div id="streamlist" aria-live="polite"></div>
 <p class="note">Each provider has separate access and availability rules. External thumbnails load when you view results. <a class="source" href="#sources">Sources & privacy</a></p>`;
  const pane = $('#streamlist');
  async function list() {
    current?.abort();
    const seq = ++version;
    current = new AbortController();
    const name = platforms[provider];
    document
      .querySelectorAll('.providers button')
      .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.id === provider)));
    if (!age && topic === 'casino') {
      pane.innerHTML =
        '<div class="panel empty"><p>Casino results are restricted to adults. Regional restrictions apply.</p><button id="age" class="primary">I am 18 or older</button></div>';
      $('#age').onclick = () => {
        age = true;
        list();
      };
      return;
    }
    const section = `<div class="section-head"><h2>${name} · ${topics[topic]}</h2>${provider === 'twitch' ? `<button class="primary" id="clips">${clips ? 'Current streams' : 'Recent clips'}</button>` : ''}</div>`;
    pane.innerHTML =
      section +
      '<div id="entries"><p class="empty panel">Contacting the collector… The first request after inactivity can take a minute.</p></div>';
    if ($('#clips'))
      $('#clips').onclick = () => {
        clips = !clips;
        list();
      };
    const entries = $('#entries');
    const error = (code) => {
      const message =
        code === 'not_configured'
          ? `The ${name} API is not connected for this topic.`
          : code === 'rate_limited'
            ? 'The provider has temporarily limited requests.'
            : 'This feed is temporarily unavailable.';
      const url = category[provider][Object.keys(topics).indexOf(topic)];
      entries.innerHTML = `<div class="panel empty">${esc(message)} ${url ? link(url, 'Open ' + name) : ''}<p><button class="primary" id="retry">Retry</button></p></div>`;
      $('#retry').onclick = list;
    };
    function paint(f) {
      const timestamp = new Date(f.fetched_at);
      if (!Number.isFinite(+timestamp) || Date.now() - timestamp > 86400000) return false;
      const items = f.items.filter((x) => age || !x.mature);
      entries.innerHTML = `<p class="note">${f.mode === 'atom' ? 'Channel feed' : 'Provider API'} · ${timestamp.toISOString().slice(0, 16).replace('T', ' ')} UTC</p>
    <div class="tiles">${items.map(tile).join('') || '<p class="note">No available results for this selection.</p>'}</div>`;
      return true;
    }
    const source =
      origin +
      '/v1/live/' +
      provider +
      '?topic=' +
      topic +
      (provider === 'twitch' && clips ? '&mode=clips' : '');
    try {
      const r = await fetch(source, {
        signal: AbortSignal.any([current.signal, AbortSignal.timeout(70000)]),
      });
      const body = await r.json();
      if (seq !== version) return;
      if (!r.ok || !paint(body)) error(body.error);
    } catch {
      if (seq === version) error();
    }
  }
  document.querySelectorAll('.providers button').forEach(
    (b) =>
      (b.onclick = () => {
        provider = b.dataset.id;
        list();
      }),
  );
  $('#topic').onchange = (e) => {
    topic = e.target.value;
    list();
  };
  list();
  return () => {
    version++;
    current?.abort();
  };
}
