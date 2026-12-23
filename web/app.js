import { $, main, esc, ico, link, num, dataset, title } from './base.js';
import { poker } from './poker.js';
import { cs2, casino, pipeline } from './explore.js';
import { streams } from './streams.js';

const tabs = { poker: 'Poker', cs2: 'Esports', casino: 'Casino', live: 'Streams', pipeline: 'Pipeline' };
$('nav').innerHTML = Object.entries(tabs)
  .map(([key, name]) => `<a href="#${key}">${ico(key)}${name}</a>`)
  .join('');
$('#search').innerHTML = ico('search', 16) + '<span>Search</span><kbd>/</kbd>';
$('#github').innerHTML = ico('github', 22);
const dialog = $('#finder'),
  query = $('#lookup input'),
  out = $('#results');
const mediaPages = { poker, cs2, casino, live: streams, pipeline };
let cleanup,
  revision = 0;
async function render() {
  const ticket = ++revision;
  cleanup?.();
  cleanup = null;
  document.onkeydown = null;
  dialog.close();
  const [key, id] = location.hash.substring(1).split('/');
  const tab = Object.hasOwn(tabs, key) ? key : key === 'sources' ? 'sources' : 'poker';
  document.title = 'RiverScope · ' + (tabs[tab] || 'Sources');
  document.querySelectorAll('nav a').forEach((a) => {
    if (a.hash === '#' + tab) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  window.scrollTo(0, 0);
  if (tab === 'sources') {
    sources();
    return;
  }
  main.innerHTML = '<p class="empty" role="status">Opening the archive…</p>';
  try {
    const data =
      tab === 'pipeline'
        ? await Promise.all(['poker', 'cs2', 'casino', 'loopback', 'media'].map(dataset))
        : tab === 'live'
          ? null
          : await dataset(tab);
    if (ticket !== revision) return;
    cleanup = mediaPages[tab](data, id);
  } catch (e) {
    console.error(e);
    main.innerHTML = `<div class="empty"><p>Unable to open this dataset.</p><button class="primary" id="retry">Try again</button></div>`;
    $('#retry').onclick = render;
  }
}
function sources() {
  const groups = [
    [
      'Hand histories',
      'Juho Kim · Poker Hand Histories v2. Normalized PHH records and reconstructed action timelines. CC BY 4.0.',
      'https://zenodo.org/records/13997158',
    ],
    [
      'Round snapshots',
      'William Bishop · CS2RB v1.0. Filtered clutch rounds, scaled coordinates and aggregated match counts. CC BY 4.0.',
      'https://doi.org/10.5281/zenodo.22970589',
    ],
    [
      'Monthly reports',
      'Pennsylvania Gaming Control Board. Aggregated monthly amounts in USD. Each period links to the original spreadsheet and report.',
      'https://gamingcontrolboard.pa.gov/taxonomy/term/55',
    ],
    [
      'Media',
      'Kenney · Casino Audio. Two CC0 sound effects. Play them with the sound control in the hand viewer.',
      'https://opengameart.org/content/54-casino-sound-effects-cards-dice-chips',
    ],
    [
      'Open media',
      'Casint · Riffle shuffle, CC0. The collector verifies all 75 GIF frames.',
      'https://commons.wikimedia.org/wiki/File:Riffle_shuffle.gif',
    ],
    [
      'Photography',
      'Julian Lupyan · Pile of Poker Chips, CC0. Only file metadata is published here.',
      'https://commons.wikimedia.org/wiki/File:Pile_of_Poker_Chips.jpg',
    ],
    [
      'Live sources',
      'Platform results are shown separately. YouTube entries come from the official PokerStars and ESL Counter-Strike feeds or YouTube Data API. Twitch and Kick listings require configured API access. No video files are hosted here.',
      'https://www.youtube.com/t/terms',
    ],
  ];
  main.innerHTML =
    title('Sources & privacy', 'An independent data portfolio. No betting, login or payments.') +
    `<div class="panel prose">${groups.map(([name, text, url]) => `<h2>${link(url, name)}</h2><p>${text}</p>`).join('')}
 <p>${link('https://creativecommons.org/licenses/by/4.0/', 'CC BY 4.0')} · ${link('https://github.com/williambishop-research/cs2rb', 'CS2RB paper & code')}</p>
 <h2>Privacy</h2><p>Search runs in your browser on the public site. The local edition can also send questions to your own search server and local model. RiverScope uses no tracking cookies or analytics. The site host processes technical request data such as IP addresses. Opening Streams may load thumbnails from the original provider and send your IP address to that provider. External links take you to the platform’s own site.</p>
 <p>By using the YouTube features, you agree to the ${link('https://www.youtube.com/t/terms', 'YouTube Terms of Service')}. See the ${link('https://policies.google.com/privacy', 'Google Privacy Policy')}, ${link('https://www.twitch.tv/p/en/legal/privacy-notice/', 'Twitch privacy notice')} and ${link('https://kick.com/privacy-policy', 'Kick privacy policy')}.</p>
 <p>For corrections or removal requests, ${link('https://github.com/troyanoff97/riverscope-engine/issues', 'open an issue')} without including private information.</p></div>`;
}
function searchRows(p, c, g) {
  return [
    ...p.hands.map((h) => [
      'poker/' + h.number,
      'Poker',
      `Hand #${h.number} · ${h.variant}`,
      h.players.join(' · ') + (h.number === 85 ? ' · WSOP final' : ''),
    ]),
    ...c.examples.map((x) => [
      'cs2/' + x.id,
      'Esports',
      `${x.map} · Round ${x.round}`,
      `CS2 · 1v3 · ${x.side} · Match ${x.match}`,
    ]),
    ...g.months.map((m) => [
      'casino/' + m.month,
      'Casino',
      `Pennsylvania · ${m.month}`,
      `Slots, tables & poker · $${num(m.total)}`,
    ]),
  ];
}
const local = ['127.0.0.1', 'localhost'].includes(location.hostname);
let rows, finalHand, request;
function filter() {
  request?.abort();
  const term = query.value
    .toLowerCase()
    .trim()
    .replace(/раст[ау]?/g, 'rast')
    .replace(/покер/g, 'poker')
    .replace(/один против троих|1 против 3/g, '1v3')
    .replace(/мираж/g, 'mirage')
    .replace(/^(?:wsop|hand|раздача)\s*[-№#]?\s*(\d{1,3})$/, 'hand #$1');
  const final =
    finalHand &&
    /rast|wsop|poker players championship/.test(term) &&
    /final|last|последн|финал/.test(term);
  const keys = final ? ['wsop', 'final'] : term.split(/\s+/);
  const list = keys[0]
    ? /^hand #\d+$/.test(term)
      ? rows.filter((row) => row[0] === 'poker/' + Number(term.slice(6)))
      : rows.filter((row) => keys.every((k) => row.join(' ').toLowerCase().includes(k)))
    : [rows[0], rows.find((r) => r[1] === 'Esports'), rows.find((r) => r[1] === 'Casino')];
  const results = list.filter(Boolean).slice(0, 20);
  out.innerHTML =
    `<div class="label">${keys[0] ? list.length + ' results' : 'Explore the archive'}</div>` +
    (final
      ? '<p>' +
        esc(finalHand.winner) +
        ' won ' +
        num(finalHand.pot) +
        ' chips in ' +
        esc(finalHand.variant) +
        ' with the low hand ' +
        esc(finalHand.winning_low.join(' ')) +
        '.</p>'
      : '') +
    (!results.length
      ? '<p class="muted">No matches in the published selection. Try Rast, Mirage or 2026-11.</p>'
      : '') +
    results
      .map(
        ([key, group, name, sub]) =>
          `<a class="hit" href="#${esc(key)}">${ico(key.split('/')[0])}<span><strong>${esc(name)}</strong><small>${esc(sub)}</small></span>${ico('right')}</a>`,
      )
      .join('') +
    (local && term.length > 1
      ? '<div class="archive-tools"><button class="primary" id="full">Search local archive</button><button class="primary" id="ask">Ask local model</button></div>'
      : '');
  if ($('#ask')) {
    $('#ask').onclick = () => searchLocal(true);
    $('#full').onclick = () => searchLocal(false);
  }
  out.querySelectorAll('a').forEach(
    (a) =>
      (a.onclick = () => {
        dialog.close();
        if (a.hash === location.hash) render();
      }),
  );
}
async function searchLocal(ask) {
  const q = query.value.trim();
  request = new AbortController();
  const { signal } = request;
  out.textContent = 'Checking local sources…';
  try {
    const r = await fetch(
      ask ? 'api/ask' : 'api/search?q=' + encodeURIComponent(q),
      ask
        ? {
            signal,
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question: q }),
          }
        : { signal },
    );
    if (!r.ok) throw Error();
    const data = await r.json();
    if (signal.aborted) return;
    if (ask) {
      out.innerHTML = `<p class="label">${esc(data.mode)}</p><p>${esc(data.answer)}</p>${data.sources.map((s) => `<p>${link(s.source, s.title)}</p>`).join('')}`;
      return;
    }
    out.innerHTML =
      '<p class="label">Local archive</p>' +
      (data
        .map((s) => {
          const replay = /^[a-z]+-\d+(?:-at-\d+-\d+)?$/i.test(s.id)
            ? ` · <a class="source" target="_blank" rel="noopener" href="api/hands/${encodeURIComponent(s.id)}">Replay JSON ↗</a>`
            : '';
          return `<article><p><strong>${esc(s.title)}</strong><br>${esc(s.text)}</p><p>${link(s.source, 'Source')}${replay}</p></article>`;
        })
        .join('') || '<p>No matching record in the local archive.</p>');
  } catch {
    if (!signal.aborted)
      out.textContent = 'Local API unavailable. Start the engine with FastAPI and retry.';
  }
}
dialog.onclose = () => request?.abort();
async function finder() {
  dialog.showModal();
  query.value = '';
  query.focus();
  out.textContent = 'Loading…';
  if (!rows) {
    const all = await Promise.all(
      ['poker', 'cs2', 'casino'].map((x) =>
        dataset(x).catch(() => ({ hands: [], examples: [], months: [] })),
      ),
    );
    rows = searchRows(...all);
    finalHand = all[0].hands.find((h) => h.number === 85 && h.winning_low);
  }
  filter();
}
$('#lookup').onsubmit = (e) => {
  e.preventDefault();
  out.querySelector('a.hit, #full')?.click();
};
query.oninput = () => {
  if (rows) filter();
};
$('.close').onclick = () => dialog.close();
$('#search').onclick = finder;
window.addEventListener('keydown', (e) => {
  if (
    !dialog.open &&
    !e.target.closest('input,textarea,select') &&
    (e.key === '/' || ((e.metaKey || e.ctrlKey) && e.key === 'k'))
  ) {
    e.preventDefault();
    finder();
  }
});
window.addEventListener('hashchange', render);
render();
