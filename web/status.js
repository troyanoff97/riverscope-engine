import { $, esc, ico, link } from './base.js';
import { t } from './i18n.js';
import { origin, platforms, timestamp } from './streams.js';
import { hostedEngine, localEngine } from './evidence.js';

const states = {
  idle: t('Запросов ещё не было', 'No requests yet'),
  fetching: t('Загрузка', 'Fetching'),
  ok: t('Успешно', 'Success'),
  not_configured: t('Не подключён', 'Not connected'),
  backoff: t('Пауза', 'On hold'),
  error: t('Ошибка', 'Error'),
};
const reasons = {
  rate_limited: t('Лимит запросов', 'Rate limit'),
  auth: t('Ошибка авторизации', 'Authorization failed'),
  schema: t('Неожиданный формат данных', 'Unexpected data format'),
  upstream: t('Источник недоступен', 'Provider unavailable'),
};

function cards(data, fallback) {
  return Object.entries(platforms)
    .map(([id, name]) => {
      const info = data?.[id] || {};
      const state = Object.hasOwn(states, info.state) ? info.state : 'unknown';
      const mode = info.mode === 'atom' ? 'Atom' : info.mode === 'api' ? 'API' : '';
      const details = [];
      if (info.last_success)
        details.push(t('Получено', 'Last success') + ' ' + timestamp(info.last_success));
      if (info.last_error)
        details.push(reasons[info.last_error] || t('Ошибка источника', 'Source error'));
      if (info.retry_at) details.push(t('Пауза до', 'On hold until') + ' ' + timestamp(info.retry_at));
      return `<a href="#live/${id}" data-state="${state}">
       <strong>${name} ${ico('right', 14)}</strong>
       <span>${mode ? mode + ' · ' : ''}${states[state] || fallback}</span>
       ${details.map((text) => `<small>${esc(text)}</small>`).join('')}</a>`;
    })
    .join('');
}

function indexStatus({ feeds: scheduled, model, ready, last_cycle }) {
  const counts = scheduled.reduce((sum, feed) => sum + feed.items, 0);
  const oldest = Math.min(...scheduled.map((f) => Date.parse(f.fetched_at)));
  const minutes = Math.max(1, Math.ceil((Date.now() - oldest) / 60000));
  const age = Number.isFinite(oldest)
    ? t(`Данные не старше ${minutes} мин`, `Data up to ${minutes} min old`)
    : t('Нет фоновых данных', 'No background data');
  return `<strong>${ico('layers', 16)} RAG · ${esc(model)}</strong>
    <span class="${ready ? 'ready' : ''}">${ready ? t('Модель готова', 'Model ready') : t('Модель недоступна', 'Model unavailable')}</span>
    <span>${t('Лент в фоне', 'Background feeds')} · ${scheduled.length}</span><span>${t('Записей в индексе', 'Indexed entries')} · ${counts}</span><span>${age}</span>
    <span>${t('Последний успешный цикл', 'Last successful cycle')} · ${last_cycle ? timestamp(last_cycle) : '—'}</span>
    <details class="feed-checks"><summary>${t('Проверить каждую ленту', 'Inspect feeds')}</summary>
      ${scheduled.map((f) => {
        const status = f.fallback ? (reasons[f.fallback] || reasons.rate_limited) : '';
        const topic = {poker:t('Покер','Poker'), cs2:'CS2', casino:t('Казино · 18+','Casino · 18+')}[f.topic];
        return `<a href="#live/${esc(f.provider)}/${esc(f.topic)}">
          <b>${esc(platforms[f.provider])} · ${esc(topic)}</b>
          <span>${f.mode === 'atom' ? 'Atom' : 'API'} · ${t('Записей', 'Items')} ${esc(f.items)}${status ? ' · ' + esc(status) : ''}</span>
          <time>${timestamp(f.fetched_at)}</time></a>`;
      }).join('')}</details>
    ${link(origin + '/v1/index', t('Индекс JSON', 'Index JSON'))}
    ${link('https://github.com/troyanoff97/riverscope-collector/actions/workflows/refresh.yml', t('История запусков', 'Run history'))}`;
}

export function sourceHealth() {
  const section = document.createElement('section');
  section.className = 'panel source-health';
  section.setAttribute('aria-labelledby', 'health-title');
  section.innerHTML = `<div class="box-title"><h2 id="health-title">${t('Состояние источников', 'Source status')}</h2>
    <button class="primary" id="refresh-status">${ico('restart', 14)} ${t('Обновить', 'Refresh')}</button></div>
    <div class="health-grid" role="status"></div>
    ${hostedEngine ? '<div class="index-health" role="status"></div>' : ''}`;
  $('main .head').after(section);
  const grid = $('.health-grid', section);
  const index = $('.index-health', section);
  const button = $('button', section);
  const controller = new AbortController();
  const label = $('#health-title', section);
  let purge;
  if (localEngine) {
    label.textContent = t('Индекс эфиров', 'Stream index');
    purge = document.createElement('button');
    purge.className = 'primary';
    purge.textContent = t('Очистить индекс эфиров', 'Clear stream index');
    purge.onclick = () => refresh(true);
    purge.hidden = true;
    section.append(purge);
  }

  async function refreshIndex(signal) {
    index.textContent = t('Проверяем индекс RAG…', 'Checking RAG index…');
    try {
      const response = await fetch(origin + '/v1/index', { signal, redirect: 'error', cache: 'no-store' });
      if (!response.ok) throw Error();
      index.innerHTML = indexStatus(await response.json());
    } catch {
      index.textContent = t('Статус индекса RAG недоступен', 'RAG index status unavailable');
    }
  }

  async function refresh(clear = false) {
    button.disabled = true;
    if (purge) purge.disabled = true;
    grid.innerHTML = cards(null, t('Проверяем…', 'Checking…'));
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(70000)]);
    const pendingIndex = index && refreshIndex(signal);
    let data;
    try {
      const response = await fetch(localEngine ? 'api/streams' : origin + '/v1/status', {
        method: clear && localEngine ? 'DELETE' : 'GET',
        signal,
        redirect: 'error',
        cache: 'no-store',
      });
      if (response.ok) data = await response.json();
    } catch {
      // The archive and the platform links work independently of the collector.
    }
    if (controller.signal.aborted) return;
    if (localEngine && data?.feeds) {
      grid.innerHTML = Object.entries(platforms).map(([key, name]) => {
        const feeds = data.feeds.filter((f) => f.provider === key);
        const rows = feeds.map((f) => {
          const title = { cs2: 'CS2', poker: t('Покер', 'Poker'), casino: t('Казино', 'Casino') }[f.topic];
          return `<small>${title} · ${esc(f.items)} · ${timestamp(f.fetched_at)}</small>`;
        });
        return `<a href="#live/${key}"><strong>${name} ${ico('right', 14)}</strong>${rows.join('') || `<small>${t('Открыть ленту для индексации', 'Open feed to index it')}</small>`}</a>`;
      }).join('');
      purge.hidden = !data.feeds.length;
    } else {
      grid.innerHTML = cards(data, t('Статус недоступен', 'Status unavailable'));
    }
    if (purge) purge.disabled = false;
    await pendingIndex;
    button.disabled = false;
  }
  // A local copy must never contact the hosted collector automatically.
  if (hostedEngine || new URL(origin).hostname === location.hostname) {
    button.onclick = () => refresh();
    refresh();
  } else {
    grid.innerHTML = cards(null, t('Нет локального сборщика', 'No local collector'));
    button.remove();
  }
  return () => controller.abort();
}
