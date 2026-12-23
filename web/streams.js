import { $, main, esc, safe, title, link, ico } from './base.js';
import { locale, t } from './i18n.js';
import { evidenceBox, hostedEngine, hostedOrigin, localEngine } from './evidence.js';
import { speechLabel } from './speech.js';
import { watchLabel } from './watch.js';

export const origin = localEngine ? 'http://' + location.hostname + ':8080' : hostedOrigin;
export const platforms = { kick: 'Kick', youtube: 'YouTube' };
const topics = {
  cs2: 'Counter-Strike 2',
  poker: t('Покер', 'Poker'),
  casino: t('Казино · 18+', 'Casino · 18+'),
};
const category = {
  kick: { poker: 'https://kick.com/category/poker', cs2: 'https://kick.com/category/counter-strike-2' },
  youtube: {
    poker: 'https://www.youtube.com/channel/UCGWkDcYbDKP9r--ym28YwAQ',
    cs2: 'https://www.youtube.com/channel/UCPq2ETz4aAGo2Z-8JisDPIA',
    casino: 'https://www.youtube.com/channel/UCtECIaiIEYDEPJ4-cJyXekg',
  },
};
const fallbackReasons = {
  quota: t('Лимит запросов к YouTube исчерпан.', 'The YouTube quota has been reached.'),
  auth: t('Нет доступа к YouTube Data API.', 'Access to the YouTube Data API is unavailable.'),
  upstream: t('YouTube Data API временно недоступен.', 'The YouTube Data API is temporarily unavailable.'),
};
const utc = new Intl.DateTimeFormat(locale, {
  dateStyle: 'short',
  timeStyle: 'medium',
  timeZone: 'UTC',
  hourCycle: 'h23',
});
export function timestamp(value) {
  const date = new Date(value);
  return Number.isFinite(+date) ? utc.format(date) + ' UTC' : '—';
}

function tile(x, offline) {
  return `<a class="tile panel" rel="noopener noreferrer" target="_blank" href="${safe(x.url)}">
 ${x.thumbnail && !offline ? `<img loading="lazy" referrerpolicy="no-referrer" alt="" width="320" height="180" src="${safe(x.thumbnail)}">` : ''}
 <small>${x.live && !offline ? `<span class="live-mark">${t('В ЭФИРЕ · ', 'LIVE · ')}</span>` : ''}${x.mature ? '18+ · ' : ''}${esc(x.channel)}${x.language ? ' · ' + esc(x.language.toUpperCase()) : ''} ↗</small><b>${esc(x.title)}</b></a>`;
}

function feedStatus(feed, items) {
  const atom = feed.mode === 'atom';
  const youtube = feed.source === 'youtube';
  const live = atom ? 0 : items.filter((x) => x.live).length;
  const mode = atom ? ['Atom', items[0]?.channel].filter(Boolean).join(' · ')
    : youtube ? 'YouTube Data API' : 'Kick API';
  const reason = atom && Object.hasOwn(fallbackReasons, feed.fallback) && fallbackReasons[feed.fallback];
  return `<div class="feed-status">
    <span>${esc(mode)}</span>
    ${atom && !reason ? `<span>${t('Статус эфиров не проверяется', 'Live status unavailable')}</span>` : ''}
    ${atom ? '' : `<strong class="live-mark">${t('Эфиры', 'Live streams')} · ${live}</strong>`}
    ${youtube ? `<strong>${t('Видео', 'Videos')} · ${items.length - live}</strong>` : ''}
    <span>${feed.offline ? t('Сохранённая выборка', 'Saved snapshot') : t('Сбор', 'Collected')} · ${timestamp(feed.fetched_at)}</span>
    ${reason ? `<span class="feed-fallback">${reason} ${t('Пока доступны только видео канала.', 'Only channel uploads are available for now.')}</span>` : ''}
  </div>`;
}

export function streams(_data, id, selectedTopic) {
  let provider = Object.hasOwn(platforms, id) ? id : 'kick',
    topic = Object.hasOwn(topics, selectedTopic) ? selectedTopic : provider === 'kick' ? 'cs2' : 'poker',
    age = false,
    version = 0;
  let current, expiry;
  main.innerHTML =
    title(
      t('Трансляции и видео', 'Streams & videos'),
      t(
        'Задайте вопрос о трансляциях Kick или о видео и эфирах YouTube.',
        'Ask about Kick streams or YouTube uploads and live streams.',
      ),
      `<a class="source radio-link" href="#speech/watch">${ico('pipeline')}${watchLabel}</a>
       <a class="source radio-link" href="#speech/live">${ico('live')}${t('Радио NOAA', 'NOAA Radio')}</a>
       <a id="speech-link" class="source" href="#speech">${ico('sound')}${speechLabel}</a>
       <label class="select"><select id="topic" aria-label="${t('Тема', 'Topic')}">${Object.entries(
        topics,
      )
        .map(([key, label]) => `<option value="${key}"${key === topic ? ' selected' : ''}>${label}</option>`)
        .join('')}</select>${ico('down', 15)}</label>`,
    ) +
    `<div class="providers" role="group" aria-label="${t('Платформа', 'Platform')}">${Object.entries(
      platforms,
    )
      .map(([p, name]) => `<button data-id="${p}">${name}</button>`)
      .join('')}<button id="refresh-feed" aria-label="${t('Обновить ленту', 'Refresh feed')}">${ico('restart', 16)}<span>${t('Обновить', 'Refresh')}</span></button></div><div id="streamlist"></div>
 <p class="note">${t('Платформы сами определяют доступность видео. При просмотре результатов обложки загружаются с их сайтов.', 'Each platform controls video availability. External thumbnails load when you view results.')} <a class="source" href="#sources">${t('Источники и конфиденциальность', 'Sources & privacy')}</a></p>`;
  const pane = $('#streamlist');
  function askAge(container, message) {
    const prompt = document.createElement('div');
    prompt.className = 'panel age-prompt';
    prompt.innerHTML = `<p>${esc(message)}</p><button id="age" class="primary">${t('Мне 18 лет или больше', 'I am 18 or older')}</button>`;
    $('button', prompt).onclick = () => {
      age = true;
      list();
      $('#hide-mature').focus();
    };
    container.append(prompt);
  }
  function refresh() {
    list($('#feed-question')?.value);
  }
  async function list(draft = '') {
    current?.abort();
    clearTimeout(expiry);
    const seq = ++version;
    current = new AbortController();
    const name = platforms[provider];
    document
      .querySelectorAll('.providers [data-id]')
      .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.id === provider)));
    const speech = $('#speech-link');
    speech.href = topic === 'poker' ? '#speech/wpt' : topic === 'casino' ? '#speech/casino' : '#speech';
    speech.innerHTML = ico('sound') + (topic === 'poker' ? t('Архив WPT · 18+', 'WPT Archive · 18+') : speechLabel);
    const restricted = !age && topic === 'casino';
    $('#refresh-feed').disabled = restricted;
    if (restricted) {
      pane.replaceChildren();
      askAge(
        pane,
        t(
          'Раздел «Казино» доступен только совершеннолетним. Учитывайте возрастные и региональные ограничения.',
          'Casino results are for adults only. Local age and regional restrictions apply.',
        ),
      );
      return;
    }
    const section = `<div class="section-head"><h2>${name} · ${topics[topic]}</h2>
      ${age ? `<button class="primary" id="hide-mature">${t('Скрыть 18+', 'Hide 18+')}</button>` : ''}
      </div><div id="feed-info" role="status"></div>`;
    pane.innerHTML =
      section + '<div id="question-box"></div>' +
      `<div id="entries"><p role="status" class="empty panel">${t('Запрашиваем данные у сборщика. После перерыва ответ может занять до минуты.', 'Contacting the collector… The first request after inactivity can take a minute.')}</p></div>`;
    const entries = $('#entries');
    const host = $('#question-box');
    const info = $('#feed-info');
    if (age) $('#hide-mature').onclick = () => {
      age = false;
      list();
      ($('#age') || $('#topic')).focus();
    };
    // Let visitors ask while the collector wakes up. Keep the form when the feed arrives.
    const snapshot = { source: provider };
    function showQuestion() {
      evidenceBox(host, snapshot, topic, age, current.signal, origin);
      $('#feed-question', host).value = draft;
    }
    if (hostedEngine) showQuestion();
    const error = (code) => {
      const messages = {
        not_configured: t(
          `Для этой темы API ${name} не подключён.`,
          `The ${name} API is not connected for this topic.`,
        ),
        rate_limited: t(
          'Платформа временно ограничила число запросов.',
          'The provider has temporarily limited requests.',
        ),
        timeout: t('Время ожидания ответа истекло.', 'The request timed out.'),
        busy: t(
          'Сборщик занят. Повторите запрос позже.',
          'The collector is busy. Please try again later.',
        ),
        upstream_unavailable: t(`Нет ответа от ${name}.`, `${name} is unavailable.`),
        stale: t('Последние данные устарели.', 'The latest results are out of date.'),
      };
      const message =
        messages[code] || t('Лента временно недоступна.', 'This feed is temporarily unavailable.');
      const url = category[provider][topic];
      const unavailable = code === 'not_configured';
      info.replaceChildren();
      entries.innerHTML = `<div class="panel empty" role="status">${esc(message)} ${url ? link(url, t('Открыть ', 'Open ') + name) : ''}
        ${unavailable ? '' : `<p><button class="primary" id="retry">${t('Повторить', 'Retry')}</button></p>`}</div>`;
      if (!unavailable) $('#retry').onclick = refresh;
      if (code === 'stale' || (hostedEngine && unavailable)) {
        current.abort();
        host.replaceChildren();
      }
      if (localEngine && code !== 'stale') showQuestion();
    };
    function paint(f) {
      const fetched = Date.parse(f.fetched_at);
      const remaining = fetched + 86400000 - Date.now();
      if (!(remaining > 0 && remaining <= 86405000) || f.source !== provider) return error('stale');
      expiry = setTimeout(() => error('stale'), remaining);
      const items = f.items.filter((x) => age || !x.mature);
      const hidden = f.items.length - items.length;
      info.innerHTML = feedStatus(f, items);
      const cards = items.length ? `<div class="tiles">${items.map((x) => tile(x, f.offline)).join('')}</div>` : '';
      entries.innerHTML = cards;
      snapshot.items = items;
      snapshot.mode = f.mode;
      snapshot.offline = f.offline;
      snapshot.fetched_at = f.fetched_at;
      host.dispatchEvent(new Event('feedready'));
      if (!hostedEngine && (items.length || localEngine)) showQuestion();
      if (items.some((item) => item.live)) {
        // Live status expires before the metadata. Keep the existing form and thumbnails.
        const expireLive = () => {
          pane.querySelectorAll('.live-mark').forEach((mark) => mark.remove());
          $('.feed-status', info).insertAdjacentHTML('beforeend',
            `<span class="feed-fallback">${t('Статус эфиров устарел.', 'Live status has expired.')}</span>
             <button class="primary">${ico('restart', 14)} ${t('Обновить ленту', 'Refresh feed')}</button>`);
          $('button', info).onclick = refresh;
          host.dispatchEvent(new Event('liveexpired'));
        };
        const delay = fetched + 360000 - Date.now();
        if (delay <= 0) expireLive();
        else {
          const timer = setTimeout(expireLive, delay);
          current.signal.addEventListener('abort', () => clearTimeout(timer), { once: true });
        }
      }
      if (!items.length && hostedEngine) {
        current.abort();
        host.replaceChildren();
      }
      if (hidden) {
        askAge(
          entries,
          t(
            `Скрыто материалов 18+ на ${name} · ${hidden}. Подтвердите возраст, чтобы их увидеть.`,
            `Hidden 18+ items on ${name} · ${hidden}. Confirm your age to see them.`,
          ),
        );
      } else if (!items.length) {
        const empty = provider === 'kick'
          ? t('По этой теме сейчас нет эфиров.', 'No live streams for this topic right now.')
          : t('В этой выборке YouTube пока нет видео.', 'This YouTube feed is empty for now.');
        entries.innerHTML = `<p class="empty panel" role="status">${empty} ${t('Выберите другую тему или обновите ленту позже.', 'Try another topic or refresh later.')}</p>`;
      }
    }
    const source = `${origin}/v1/live/${provider}?topic=${topic}`;
    try {
      const r = await fetch(localEngine ? 'api/streams/sync' : source, {
        ...(localEngine && {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ provider, topic }),
        }),
        signal: AbortSignal.any([current.signal, AbortSignal.timeout(70000)]),
      });
      const body = await r.json();
      if (seq !== version) return;
      if (r.ok) paint(body);
      else error(body.error || 'upstream_unavailable');
    } catch (err) {
      if (seq === version) error(err.name === 'TimeoutError' ? 'timeout' : '');
    }
  }
  function updateHash() {
    history.replaceState(null, '', '#live/' + provider + '/' + topic);
    $('#lang').hash = location.hash;
  }
  if ((id && id !== provider) || (selectedTopic && selectedTopic !== topic)) updateHash();
  $('#refresh-feed').onclick = refresh;
  document.querySelectorAll('.providers [data-id]').forEach(
    (b) =>
      (b.onclick = () => {
        provider = b.dataset.id;
        updateHash();
        list();
      }),
  );
  $('#topic').onchange = (e) => {
    topic = e.target.value;
    updateHash();
    list();
  };
  list();
  return () => {
    version++;
    clearTimeout(expiry);
    current?.abort();
  };
}
