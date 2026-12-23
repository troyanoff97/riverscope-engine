import { $, ico, link, num, safe } from './base.js';
import { t } from './i18n.js';
import { hostedOrigin } from './evidence.js';

export const watchLabel = t('Мониторинг', 'Monitor');
const platforms = { youtube: 'YouTube', kick: 'Kick' };
const topics = { poker: t('Покер', 'Poker'), casino: t('Казино', 'Casino') };
const states = {
  starting: t('Первый запуск', 'Starting up'),
  searching: t('Ищем эфир с разрешением', 'Looking for a permitted stream'),
  listening: t('Распознаём речь', 'Transcribing speech'),
  connecting: t('Подключаемся к звуку', 'Connecting to audio'),
  retrying: t('Восстанавливаем связь', 'Reconnecting'),
  degraded: t('Часть данных недоступна', 'Partial results'),
};
const stale = t('Устарело', 'Stale');
const missing = '—';
const fresh = value => {
  const age = Date.now() - Date.parse(value);
  return age >= -30000 && age < 360000;
};

function checked(value, full = false) {
  if (!Number.isFinite(Date.parse(value))) return missing;
  const iso = new Date(value).toISOString();
  const stamp = iso.slice(0, 10) + ' · ' + iso.slice(11, 19) + ' UTC';
  return `<time datetime="${iso}" title="${stamp}">${full ? stamp : iso.slice(11, 19)}</time>`;
}

function rows(feeds) {
  return Object.entries(platforms).flatMap(([provider, name]) => Object.entries(topics).map(([topic, label]) => {
    const feed = feeds.find(f => f.provider === provider && f.topic === topic);
    const issue = !feed ? missing : feed.ok !== true ? t('Сбой', 'Error') :
      !feed.checked_at ? missing : !fresh(feed.checked_at) ? stale : '';
    const count = n => !issue && Number.isSafeInteger(n) && n >= 0 ? num(n) : missing;
    const cc = provider === 'kick' ? t('н/д', 'n/a') :
      !issue && feed.discovery_pending && !feed.cc ? '…' : count(feed?.cc);
    return `<tr>
      <th scope="row">${name} <small>${label}</small></th>
      <td>${!issue && feed.live_pending && !feed.live ? '…' : count(feed?.live)}</td><td>${cc}</td><td>${count(feed?.approved)}</td>
      <td>${checked(feed?.checked_at)}${issue && issue !== missing ? `<small>${issue}</small>` : feed?.partial ? `<small>${t('Только CC', 'CC only')}</small>` : ''}</td>
    </tr>`;
  })).join('');
}

function validStream(stream) {
  return typeof stream.id === 'string' && /^[a-f0-9]{24}$/.test(stream.id) &&
    Object.hasOwn(topics, stream.topic) && Number.isFinite(Date.parse(stream.started_at)) &&
    typeof stream.channel === 'string' && stream.channel && typeof stream.proof === 'string' && safe(stream.proof) !== '#' &&
    (stream.provider === 'youtube' && /^https:\/\/www\.youtube\.com\/watch\?v=[\w-]{11}$/.test(stream.source) ||
     stream.provider === 'kick' && /^https:\/\/kick\.com\/[\w-]+$/.test(stream.source));
}

export function watch(host, signal, openStream) {
  const waiting = t('Ждём первую проверку', 'Waiting for first check');
  const unavailable = t('Нет связи с сервером. Повторяем запрос…', 'Server unavailable. Retrying…');
  host.innerHTML = `<div class="speech-grid watch">
    <section class="panel">
      <div class="box-title">
        <h2>${ico('pipeline')}${t('Проверка эфиров', 'Stream checks')}</h2>
        <span id="watch-checked"></span>
        <div id="watch-status" class="feed-status" role="status">${waiting}</div>
      </div>
      <table aria-label="${t('Результаты по площадкам', 'Results by platform')}">
        <thead><tr><th>${t('Источник', 'Source')}</th><th>${t('Эфиры', 'Live')}</th><th>CC</th>
          <th>${t('Допуск', 'Approved')}</th><th>UTC</th></tr></thead>
        <tbody>${rows([])}</tbody>
      </table>
      <div class="index-health">${t('Kick не сообщает лицензию (н/д). «…» означает, что ждём поиска YouTube.',
        'Kick does not report a license (n/a). An ellipsis means YouTube discovery is pending.')}</div>
    </section>
    <section class="panel recording">
      <h2>${t('Когда доступна расшифровка?', 'When can I read the transcript?')}</h2>
      <p>${t('Метка Creative Commons (CC) на YouTube помогает найти эфир. Для допуска нужен отдельный аудиопоток с открытой лицензией в RSS или разрешением вещателя. Распознаём английскую речь и храним последние 15 минут текста.',
        'A YouTube Creative Commons (CC) label helps find candidates. Approval requires a separate audio feed with an open RSS license or broadcaster permission. We transcribe English and retain the latest 15 minutes of text.')}</p>
      <div class="speech-links">${link('https://github.com/troyanoff97/riverscope-engine/blob/main/docs/watch.md',
        t('Формат разрешения', 'Permission format'))}</div>
      <div class="watch-actions">
        <a class="primary" href="#speech/wildsbet">${ico('clock', 14)}${t('Заметки WildsBet', 'WildsBet notes')} · 18+</a>
        <a class="primary" href="#speech/wpt">${ico('play', 14)}${t('Архив WPT · 18+', 'WPT Archive · 18+')}</a></div>
    </section></div>
    <div id="watch-speech"></div>`;
  const table = $('tbody', host), status = $('#watch-status', host), stamp = $('#watch-checked', host);
  const pane = $('#watch-speech', host), actions = $('.watch-actions', host);
  let active, consent = false, busy = false;

  function clear() {
    active?.controller.abort();
    active = null;
    pane.replaceChildren();
  }
  function update(data, error) {
    const { checked_at, feeds, status: state } = data;
    const expired = checked_at && !fresh(checked_at);
    const label = error || (expired ? t('Проверка устарела', 'Check expired') :
      !checked_at && state !== 'degraded' ? waiting :
      state === 'listening' && !data.active ? states.searching : states[state]);
    if (status.textContent !== label) status.textContent = label;
    status.classList.toggle('warning', !!error || !!expired || ['degraded', 'retrying'].includes(state));
    stamp.innerHTML = checked_at ? checked(checked_at, true) : '';
    table.innerHTML = rows(feeds);
    const ready = !error && fresh(checked_at) && data.active === true;
    const button = $('button', actions);
    if (!ready) {
      clear();
      consent = false;
      button?.remove();
    } else if (!consent && !button) {
      actions.insertAdjacentHTML('afterbegin', `<button class="primary" id="age">${t('Мне 18+ · Показать текст', 'I’m 18+ · Show transcript')}</button>`);
      $('button', actions).onclick = event => {
        consent = true;
        event.currentTarget.disabled = true;
        poll();
      };
    }
    return ready && consent;
  }
  async function poll() {
    if (busy) return;
    busy = true;
    const options = { cache: 'no-store', redirect: 'error', signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]) };
    let report;
    try {
      const response = await fetch(hostedOrigin + '/v1/watch', options);
      if (!response.ok) throw Error();
      const data = await response.json();
      if (signal.aborted) return;
      if (!Object.hasOwn(states, data.status) || !Array.isArray(data.feeds)) throw Error();
      if (!update(data)) return;
      report = data;
      const result = await fetch(hostedOrigin + '/v1/watch/speech', {
        ...options, method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mature: true }),
      });
      if (!result.ok) throw Error();
      const { stream, segments } = await result.json();
      if (signal.aborted) return;
      if (!stream || !fresh(data.checked_at)) {
        update(data, t('Ждём доступный эфир', 'Waiting for a stream'));
        return;
      }
      if (!validStream(stream) || !Array.isArray(segments)) throw Error();
      const confirmation = $('button', actions);
      confirmation?.remove();
      if (active?.id !== stream.id || active.source !== stream.source || active.proof !== stream.proof) {
        clear();
        const controller = new AbortController();
        const heading = `<span>${platforms[stream.provider]} · ${topics[stream.topic]} · EN · 18+</span>
          <span>${t('Начало', 'Started')} · ${checked(stream.started_at, true)}</span>`;
        const show = openStream(pane, stream, controller.signal, heading);
        active = { id: stream.id, source: stream.source, proof: stream.proof, controller, show };
      }
      active.show(segments);
      if (confirmation) {
        $('h2', pane).focus({ preventScroll: true });
        pane.scrollIntoView({ block: 'start' });
      }
    } catch {
      if (!signal.aborted) update(report || { feeds: [] }, report ?
        t('Расшифровка временно недоступна', 'Transcript unavailable') : unavailable);
    } finally {
      busy = false;
    }
  }
  const interval = setInterval(poll, 15000);
  signal.addEventListener('abort', () => {
    clearInterval(interval);
    clear();
  }, { once: true });
  poll();
}
