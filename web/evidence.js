import { $, esc, ico, link } from './base.js';
import { locale, t } from './i18n.js';
import { searchFeed } from './feed-search.js';

export const localEngine = ['127.0.0.1', 'localhost', '[::1]'].includes(location.hostname);

function clock(seconds) {
  const parts = [Math.floor(seconds / 60), Math.floor(seconds % 60)];
  return parts.map((n) => String(n).padStart(2, '0')).join(':');
}

export function attribution(doc) {
  const labels = [doc.provider === 'kick' ? 'Kick' : 'YouTube', doc.channel];
  if (doc.kind === 'caption') {
    labels.push(t('Субтитры', 'Captions'), clock(doc.start_seconds) + '–' + clock(doc.end_seconds));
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

const examples = {
  kick: [
    t('Кто сейчас в эфире?', 'Who is live now?'),
    t('Кто стримит на русском?', 'Who is streaming in Russian?'),
  ],
  youtube: [
    t('Покажи последние видео', 'What are the latest videos?'),
    t('Что про Mirage?', 'What about Mirage?'),
  ],
};

function results(mode, docs, question) {
  if (!docs.length && /сказа|говори|субтитр|said|captions?/i.test(question)) {
    return `<p class="note">${t(
      'В метаданных нет речи из видео. Для такого запроса нужны подходящие субтитры в локальном архиве.',
      'Metadata does not contain speech. A matching caption file is needed in the local archive.',
    )}</p>`;
  }
  if (!docs.length) return `<p class="note">${t(
    'В доступных источниках совпадений нет. Попробуйте имя канала или слово из названия.',
    'No evidence found. Try a channel name or a word from the title.',
  )}</p>`;
  const label = mode === 'local model · extractive'
    ? t('Локальная модель выбрала цитаты', 'Passages selected by the local model')
    : t('Совпадения в источниках', 'Matching passages');
  const channels = [...new Set(docs.map((doc) => doc.channel))].join(', ');
  const headline = docs[0].kind === 'caption' ? t('Из субтитров', 'From captions')
    : docs[0].provider === 'kick' ? t('В выборке Kick', 'In the Kick snapshot')
    : t('Видео на YouTube', 'YouTube uploads');
  return `<p class="feed-summary">${headline} — ${esc(channels)}</p>
    <p class="note">${label}</p><ol>${docs.map((doc, i) =>
    `<li><span class="ref-number">[${i + 1}]</span><div><b>${esc(doc.text)}</b>
     <small>${link(doc.source, attribution(doc))}</small></div></li>`,
  ).join('')}</ol>`;
}

export function evidenceBox(host, feed, topic, mature, signal) {
  const provider = feed.source;
  const prompts = [...examples[provider]];
  if (provider === 'youtube' && topic === 'poker') {
    prompts[1] = t('Что опубликовал PokerStars?', 'What did PokerStars publish?');
  }
  const hint = provider === 'kick'
    ? t('Канал, язык или слово из названия', 'Channel, language or title keyword')
    : t('Канал, слово из названия или описания', 'Channel, title or description keyword');
  const scope = localEngine
    ? t('Локальный RAG · метаданные и свои субтитры', 'Local RAG · metadata and imported captions')
    : t('Поиск в браузере · метаданные', 'Browser search · metadata');
  host.innerHTML = `<form class="feed-ask panel">
    <div class="ask-heading"><label for="feed-question">${t('Вопрос по ленте', 'Ask this feed')}</label>
      <small>${scope}${localEngine ? '' : ' · ' + link('https://github.com/troyanoff97/riverscope-engine/blob/main/docs/stream-rag.md', t('Как работает RAG', 'How RAG works'))}</small></div>
    <div class="ask-row"><input id="feed-question" type="search" autocomplete="off" minlength="2" maxlength="180" required placeholder="${hint}">
      <button type="submit" class="primary">${ico('search', 16)}${localEngine ? t('Спросить', 'Ask') : t('Найти', 'Search')}</button></div>
    <div class="ask-examples">${prompts.map((q) => `<button type="button">${esc(q)}</button>`).join('')}</div>
    <div class="feed-reply" role="status"></div>
  </form>`;
  const form = $('form', host), input = $('input', form), reply = $('.feed-reply', form);
  let request;
  form.querySelectorAll('.ask-examples button').forEach((b) => {
    b.onclick = () => {
      input.setCustomValidity('');
      input.value = b.textContent;
      form.requestSubmit();
    };
  });
  input.oninput = () => {
    request?.abort();
    reply.replaceChildren();
    input.setCustomValidity('');
  };
  form.onsubmit = async (event) => {
    event.preventDefault();
    const question = input.value.trim();
    if (question.length < 2) {
      input.setCustomValidity(t('Введите хотя бы два символа.', 'Enter at least two characters.'));
      input.reportValidity();
      return;
    }
    request?.abort();
    request = new AbortController();
    const stop = AbortSignal.any([signal, request.signal]);
    if (!localEngine) {
      reply.innerHTML = results('search', searchFeed(feed, topic, question, { mature }), question);
      return;
    }
    reply.textContent = t('Ищу подтверждения в локальном индексе…', 'Checking the local index…');
    try {
      const response = await fetch('api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: AbortSignal.any([stop, AbortSignal.timeout(40000)]),
        body: JSON.stringify({ domain: 'streams', provider, topic, question, mature }),
      });
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!stop.aborted) reply.innerHTML = results(data.mode, data.sources, question);
    } catch {
      if (!stop.aborted) reply.textContent = t('Не удалось получить ответ от локального сервера.', 'Local engine unavailable.');
    }
  };
}
