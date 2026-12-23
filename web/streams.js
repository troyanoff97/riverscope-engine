import { $, main, esc, safe, title, link, ico } from './base.js';
import { locale, t } from './i18n.js';

export const origin = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)
  ? 'http://' + location.hostname + ':8080'
  : 'https://riverscope-collector.onrender.com';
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
  },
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

function tile(x) {
  return `<a class="tile panel" rel="noopener noreferrer" target="_blank" href="${safe(x.url)}">
 ${x.thumbnail ? `<img loading="lazy" referrerpolicy="no-referrer" alt="" width="320" height="180" src="${safe(x.thumbnail)}">` : ''}
 <small>${x.live ? t('В ЭФИРЕ · ', 'LIVE · ') : ''}${x.mature ? '18+ · ' : ''}${esc(x.channel)} ↗</small><b>${esc(x.title)}</b></a>`;
}

export function streams(_data, id) {
  let provider = Object.hasOwn(platforms, id) ? id : 'kick',
    topic = provider === 'kick' ? 'cs2' : 'poker',
    age = false,
    version = 0;
  let current;
  main.innerHTML =
    title(
      t('Трансляции и видео', 'Streams & videos'),
      t(
        'Выберите платформу и тему. Видео откроется на сайте платформы.',
        'Choose a platform and topic. Open each video on its original site.',
      ),
      `<label class="select"><select id="topic" aria-label="${t('Тема', 'Topic')}">${Object.entries(
        topics,
      )
        .map(([key, label]) => `<option value="${key}"${key === topic ? ' selected' : ''}>${label}</option>`)
        .join('')}</select>${ico('down', 15)}</label>`,
    ) +
    `<div class="providers" role="group" aria-label="${t('Платформа', 'Platform')}">${Object.entries(
      platforms,
    )
      .map(([p, name]) => `<button data-id="${p}">${name}</button>`)
      .join('')}</div><div id="streamlist" aria-live="polite"></div>
 <p class="note">${t('Платформы сами определяют доступность видео. При просмотре результатов обложки загружаются с их сайтов.', 'Each platform controls video availability. External thumbnails load when you view results.')} <a class="source" href="#sources">${t('Источники и конфиденциальность', 'Sources & privacy')}</a></p>`;
  const pane = $('#streamlist');
  function askAge(container, message) {
    const prompt = document.createElement('div');
    prompt.className = 'panel age-prompt';
    prompt.innerHTML = `<p>${esc(message)}</p><button id="age" class="primary">${t('Мне 18 лет или больше', 'I am 18 or older')}</button>`;
    $('button', prompt).onclick = () => {
      age = true;
      list();
    };
    container.append(prompt);
  }
  async function list() {
    current?.abort();
    const seq = ++version;
    current = new AbortController();
    const name = platforms[provider];
    document
      .querySelectorAll('.providers button')
      .forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.id === provider)));
    if (!age && topic === 'casino') {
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
    const section = `<div class="section-head"><h2>${name} · ${topics[topic]}</h2></div>`;
    pane.innerHTML =
      section +
      `<div id="entries"><p class="empty panel">${t('Запрашиваем данные у сборщика. После перерыва ответ может занять до минуты.', 'Contacting the collector… The first request after inactivity can take a minute.')}</p></div>`;
    const entries = $('#entries');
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
      entries.innerHTML = `<div class="panel empty">${esc(message)} ${url ? link(url, t('Открыть ', 'Open ') + name) : ''}<p><button class="primary" id="retry">${t('Повторить', 'Retry')}</button></p></div>`;
      $('#retry').onclick = list;
    };
    function paint(f) {
      const fetched = Date.parse(f.fetched_at);
      if (!Number.isFinite(fetched) || Date.now() - fetched > 86400000) return error('stale');
      const items = f.items.filter((x) => age || !x.mature);
      const hidden = f.items.length - items.length;
      const mode =
        f.mode === 'atom' ? t('Лента канала', 'Channel feed') : t('API платформы', 'Provider API');
      const cards = items.length ? `<div class="tiles">${items.map(tile).join('')}</div>` : '';
      entries.innerHTML = `<p class="note">${mode} · ${timestamp(f.fetched_at)}</p>${cards}`;
      if (hidden) {
        askAge(
          entries,
          t(
            `Эфиры ${name} с отметкой 18+ скрыты (${hidden}). Подтвердите возраст, чтобы их увидеть.`,
            `${name} streams marked 18+ are hidden (${hidden}). Confirm your age to see them.`,
          ),
        );
      } else if (!items.length) {
        entries.innerHTML += `<p class="note">${t('Для этой темы пока нет доступных видео.', 'No available results for this selection.')}</p>`;
      }
    }
    const source = `${origin}/v1/live/${provider}?topic=${topic}`;
    try {
      const r = await fetch(source, {
        signal: AbortSignal.any([current.signal, AbortSignal.timeout(70000)]),
      });
      const body = await r.json();
      if (seq !== version) return;
      if (r.ok) paint(body);
      else error(body.error);
    } catch (err) {
      if (seq === version) error(err.name === 'TimeoutError' ? 'timeout' : '');
    }
  }
  function updateHash() {
    history.replaceState(null, '', '#live/' + provider);
    $('#lang').hash = location.hash;
  }
  if (id && id !== provider) updateHash();
  document.querySelectorAll('.providers button').forEach(
    (b) =>
      (b.onclick = () => {
        provider = b.dataset.id;
        updateHash();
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
