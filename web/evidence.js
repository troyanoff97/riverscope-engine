import { $, esc, ico, link } from './base.js';
import { locale, t } from './i18n.js';
import { searchFeed } from './feed-search.js';

export const localEngine = ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname);

export const hostedEngine = location.hostname === 'troyanoff97.github.io';
export const hostedOrigin = 'https://riverscope-collector.onrender.com';

export function clock(seconds) {
  const parts = [Math.floor(seconds / 60), Math.floor(seconds % 60)];
  return parts.map((n) => String(n).padStart(2, '0')).join(':');
}

export function attribution(doc) {
  const labels = [doc.provider === 'kick' ? 'Kick' : 'YouTube', doc.channel];
  if (doc.kind === 'caption') {
    labels.push(t('Субтитры', 'Captions'), clock(doc.start_seconds) + '–' + clock(doc.end_seconds));
  } else if (doc.kind === 'chapter') {
    labels.push(t('Глава', 'Chapter'), clock(doc.start_seconds));
  } else {
    labels.push(doc.text === doc.title ? t('Название', 'Title') : t('Описание', 'Description'));
    if (doc.language) labels.push(doc.language.toUpperCase());
    const date = new Date(doc.started_at || doc.published_at);
    if (Number.isFinite(+date)) {
      labels.push((doc.started_at ? t('Начало', 'Started') : t('Публикация', 'Published')) +
        ' ' + date.toLocaleString(locale, { dateStyle: 'short', timeStyle: 'short', timeZone: 'UTC' }) + ' UTC');
    }
  }
  return labels.join(' · ');
}

const liveQuestion = t('Кто сейчас в эфире?', 'Who is live now?');
const topicQuestions = {
  cs2: t('Что про Mirage?', 'What about Mirage?'),
  poker: t('Что опубликовал PokerStars?', 'What did PokerStars publish?'),
  casino: t('Что про iGaming?', 'What about iGaming?'),
};

function results(data, question) {
  const { mode, sources: docs, model, elapsed_ms: ms } = data;
  if (!docs.length && /сказа|говори|субтитр|said|captions?/i.test(question)) {
    return `<p class="note">${t(
      'Для расшифровки конкретного эфира нужен исходный звук или субтитры. Попробуйте поиск по ',
      'This stream needs source audio or captions for speech search. Try the ',
    )}<a class="source" href="#speech">${t('открытым записям', 'published transcripts')}</a>.</p>`;
  }
  if (!docs.length) return `<p class="note">${t(
    'В доступных источниках совпадений нет. Попробуйте имя канала или слово из названия.',
    'No evidence found. Try a channel name or a word from the title.',
  )}</p>`;
  const channels = [...new Set(docs.map((doc) => doc.channel))].join(', ');
  const headline = docs[0].kind === 'caption' ? t('Из субтитров', 'From captions')
    : docs[0].kind === 'chapter' ? t('Главы видео YouTube', 'YouTube chapters')
    : docs[0].provider === 'kick' ? t('В выборке Kick', 'In the Kick snapshot')
    : t('В выборке YouTube', 'In the YouTube snapshot');
  let label = t('Поиск в браузере', 'Browser search');
  if (mode === 'hosted model · extractive' || mode === 'hosted model · cited') {
    const name = esc(model || t('Серверная модель', 'Hosted model'));
    label = `<strong>${name}</strong> · ${t('Модель выбрала цитаты', 'Model-selected passages')}`;
    if (Number.isFinite(ms)) label += ' · ' + ms.toLocaleString(locale) + t(' мс', ' ms');
  } else if (mode === 'local model · extractive') {
    label = t('Локальная модель выбрала цитаты', 'Passages selected by the local model');
  } else if (mode === 'retrieved record') {
    label = t('Поиск по индексу без модели', 'Index results without model selection');
  }
  const collected = new Date(docs[0].fetched_at);
  if (Number.isFinite(+collected)) {
    label += ' · ' + t('Сбор ', 'Collected ') + collected.toLocaleString(locale, {
      dateStyle: 'short', timeStyle: 'short', timeZone: 'UTC',
    }) + ' UTC';
  }
  const snapshot = `${headline} — ${channels}`;
  const live = data.summary && docs.every((doc) => doc.live);
  return `<p class="feed-summary"${live ? ` data-snapshot="${esc(snapshot)}"` : ''}>${esc(data.summary || snapshot)}</p>
    <p class="note">${label}</p><ol>${docs.map((doc, i) =>
    `<li><span class="ref-number">[${i + 1}]</span><div><b>${esc(doc.text)}</b>
     <small>${link(doc.source, attribution(doc))}</small></div></li>`,
  ).join('')}</ol>`;
}

export function evidenceBox(host, feed, topic, mature, signal, origin) {
  const provider = feed.source;
  const hint = provider === 'kick'
    ? t('Канал, язык, тема', 'Channel, language, topic')
    : t('Канал или тема видео', 'Channel or video topic');
  const scope = localEngine
    ? t('Локальный RAG · метаданные и свои субтитры', 'Local RAG · metadata and imported captions')
    : hostedEngine
      ? link('https://github.com/troyanoff97/riverscope-engine/blob/main/docs/stream-rag.md', t('Как работает RAG', 'How RAG works'))
      : t('Поиск в браузере · метаданные', 'Browser search · metadata');
  host.innerHTML = `<form class="feed-ask panel">
    <div class="ask-heading"><label for="feed-question">${hostedEngine ? `<span class="rag-mark">${ico('layers', 15)} RAG</span>` : ''}${t('Вопрос по ленте', 'Ask this feed')}</label>
      <small>${scope}</small></div>
    ${hostedEngine ? `<p class="ask-help">${t(
      'Выберите пример или задайте вопрос. Модель на сервере отберёт цитаты из метаданных и покажет источники.',
      'Pick an example or ask a question. The hosted model selects passages from feed metadata and cites its sources.',
    )}</p>` : ''}
    <div class="ask-row"><input id="feed-question" type="search" autocomplete="off" minlength="2" maxlength="180" required placeholder="${hint}">
      <button type="submit" class="primary">${ico('search', 16)}${hostedEngine || localEngine ? t('Спросить', 'Ask') : t('Найти', 'Search')}</button></div>
    <div class="ask-examples"></div>
    <div class="feed-reply" role="status"></div>
  </form>`;
  const examples = $('.ask-examples', host);
  function updateExamples(expired = false) {
    const prompts = [];
    const live = !expired && !feed.offline && (!feed.items || feed.items.some((x) => x.live));
    if (provider === 'kick') {
      if (live) prompts.push(liveQuestion, t('Кто стримит на русском?', 'Who is streaming in Russian?'));
    } else {
      const verified = live && feed.mode === 'search';
      if (!feed.items || feed.items.some((x) => !x.live)) {
        if (feed.items) prompts.push(t('Покажи последние видео', 'What are the latest videos?'));
        if (topic === 'casino' && feed.items && !searchFeed(feed, topic, 'iGaming', { mature, limit: 1 }).length) {
          prompts.push(t('Какие видео о казино?', 'Show casino videos'));
        } else if (!verified || topic === 'casino') prompts.push(topicQuestions[topic]);
      }
      if (verified) prompts.push(liveQuestion);
    }
    examples.innerHTML = prompts.map((q) => `<button type="button">${esc(q)}</button>`).join('');
  }
  updateExamples();
  if (!feed.items) host.addEventListener('feedready', () => updateExamples(), { once: true, signal });
  host.addEventListener('liveexpired', () => {
    updateExamples(true);
    const summary = $('[data-snapshot]', host);
    if (summary) summary.textContent = summary.dataset.snapshot;
  }, { once: true, signal });
  bindQuestion(host, {
    signal, feed, endpoint: localEngine ? 'api/ask' : origin + '/v1/ask',
    scope: { domain: 'streams', provider, topic, mature }, render: results,
  });
}

export function bindQuestion(host, { signal, endpoint, scope, render, feed }) {
  const form = $('form', host), input = $('input', form), reply = $('.feed-reply', form);
  const submit = $('button[type=submit]', form);
  let request;
  function cancel() {
    request?.abort();
    submit.disabled = false;
    reply.replaceChildren();
    input.setCustomValidity('');
  }
  $('.ask-examples', form).onclick = (event) => {
    if (!event.target.matches('button')) return;
    cancel();
    input.value = event.target.textContent;
    form.requestSubmit();
  };
  input.oninput = cancel;
  form.onsubmit = async (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (question.length < 2) {
      input.setCustomValidity(t('Введите хотя бы два символа.', 'Enter at least two characters.'));
      input.reportValidity();
      return;
    }
    const matches = () => searchFeed(feed, scope.topic, question, { mature: scope.mature });
    const browserResults = () => results({ sources: matches() }, question);
    if (!hostedEngine && !localEngine) {
      reply.innerHTML = browserResults();
      return;
    }
    cancel();
    request = new AbortController();
    const stop = AbortSignal.any([signal, request.signal]);
    submit.disabled = true;
    const status = localEngine
      ? t('Ищу подтверждения в локальном индексе…', 'Checking the local index…')
      : t('Qwen выбирает цитаты. Первый ответ может занять около минуты.', 'Qwen is selecting passages. The first reply can take about a minute.');
    reply.innerHTML = `<div class="ask-progress">${ico('clock', 16)}<span>${status}</span><button type="button">${t('Отменить', 'Cancel')}</button></div>`;
    $('button', reply).onclick = () => {
      cancel();
      input.focus();
    };
    const timeout = AbortSignal.timeout(hostedEngine ? 85000 : 40000);
    if (hostedEngine && feed) {
      const preview = document.createElement('div');
      reply.append(preview);
      const showMatches = () => {
        if (stop.aborted || !preview.isConnected) return;
        const docs = matches();
        if (docs.length) preview.innerHTML = results({ sources: docs }, question);
      };
      if (feed.items) showMatches();
      else host.addEventListener('feedready', showMatches, { once: true, signal: stop });
    }
    let limited = false;
    try {
      const response = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: AbortSignal.any([stop, timeout]),
        redirect: 'error',
        body: JSON.stringify({ ...scope, question, locale: t('ru', 'en') }),
      });
      limited = response.status === 429;
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!stop.aborted) reply.innerHTML = render(data, question);
    } catch {
      if (stop.aborted) return;
      const message = limited ? t('Лимит запросов исчерпан. Повторите позже.', 'Rate limit reached. Try again later.')
        : timeout.aborted ? t('Время ожидания истекло.', 'The request timed out.')
        : localEngine ? t('Не удалось получить ответ от локального сервера.', 'Local engine unavailable.')
        : t('Сервер RAG временно недоступен.', 'The RAG service is temporarily unavailable.');
      reply.innerHTML = `<p class="ask-error">${message}</p>`;
      if (hostedEngine && feed?.items) reply.insertAdjacentHTML('beforeend', browserResults());
    } finally {
      if (!stop.aborted) submit.disabled = false;
    }
  };
}
