import { $, esc, ico } from './base.js';
import { t } from './i18n.js';
import { origin, platforms, timestamp } from './streams.js';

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

export function sourceHealth() {
  const section = document.createElement('section');
  section.className = 'panel source-health';
  section.setAttribute('aria-labelledby', 'health-title');
  section.innerHTML = `<div class="box-title"><h2 id="health-title">${t('Состояние источников', 'Source status')}</h2>
    <button class="primary" id="refresh-status">${ico('restart', 14)} ${t('Обновить', 'Refresh')}</button></div>
    <div class="health-grid" role="status"></div>`;
  $('main .head').after(section);
  const grid = $('.health-grid', section);
  const button = $('button', section);
  const controller = new AbortController();

  async function refresh() {
    button.disabled = true;
    grid.innerHTML = cards(null, t('Проверяем…', 'Checking…'));
    let data;
    try {
      const response = await fetch(origin + '/v1/status', {
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(70000)]),
        redirect: 'error',
        cache: 'no-store',
      });
      if (response.ok) data = await response.json();
    } catch {
      // The archive and the platform links work independently of the collector.
    }
    if (controller.signal.aborted) return;
    grid.innerHTML = cards(data, t('Статус недоступен', 'Status unavailable'));
    button.disabled = false;
  }
  // A local copy must never contact the hosted collector automatically.
  if (location.hostname === 'troyanoff97.github.io' || new URL(origin).hostname === location.hostname) {
    button.onclick = refresh;
    refresh();
  } else {
    grid.innerHTML = cards(null, t('Нет локального сборщика', 'No local collector'));
    button.remove();
  }
  return () => controller.abort();
}
