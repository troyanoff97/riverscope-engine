import { $, main, dataset, title, ico, link, safe, num, esc } from './base.js';
import { t } from './i18n.js';
import { bindQuestion, clock, hostedEngine, hostedOrigin } from './evidence.js';

export const speechLabel = t('Речь с таймкодами', 'Timestamped speech');
const lang = t('ru', 'en');
const youtubeWatch = /^https:\/\/www\.youtube\.com\/watch\?v=[\w-]{11}$/;

function passage(doc) {
  const original = `<span lang="en">${esc(doc.text)}</span>`;
  return lang === 'ru' && doc.translation ? `${esc(doc.translation)}<small>${original}</small>` : original;
}

function quotes(data, recording) {
  if (!data.sources.length) return `<p class="note">${t(
    'В этой расшифровке совпадений нет. Попробуйте ключевое слово на английском.',
    'No match in this transcript. Try a different English keyword.',
  )}</p>`;
  const credit = data.mode === 'hosted model · extractive' || data.mode === 'hosted model · cited'
    ? `<strong>${esc(data.model)}</strong> · ${t('Цитаты из записи', 'Quotes from the recording')}`
    : t('Поиск по индексу без модели', 'Index results without model selection');
  return `<p class="note">${credit}</p><ol>${data.sources.map((doc, i) => {
    const start = doc.start_seconds;
    const url = recording.source + '&t=' + Math.floor(start) + 's';
    if (doc.kind !== 'caption' || doc.source !== url || !Number.isFinite(start) ||
        start < 0 || start >= recording.duration) throw Error('Invalid transcript reference');
    return `<li><span class="ref-number">[${i + 1}]</span><div>
      <p>${passage(doc)}</p><div class="speech-links">
        <button type="button" data-seek="${start}">${ico('play', 14)}${t('Слушать', 'Listen')} ${clock(start)}</button>
        ${link(url, 'YouTube')}
      </div></div></li>`;
  }).join('')}</ol>`;
}

function ask(recording) {
  const live = recording.id === 'live';
  if (!hostedEngine) return `<p class="note">${t(
    'Поиск по тексту работает в браузере. Для вопросов модели откройте',
    'Text search runs in your browser. To ask the model, open the',
  )} ${link(`https://troyanoff97.github.io/riverscope-engine/?lang=${lang}#speech/${recording.id}`,
    t('публичную версию', 'public version'))}.</p>`;
  return `<form class="feed-ask panel">
    <div class="ask-heading"><label for="speech-question"><span class="rag-mark">${ico('layers', 15)} RAG</span>
      ${live ? t('Вопрос по эфиру', 'Ask about the broadcast') : t('Вопрос по записи', 'Ask about the recording')}</label></div>
    <p class="ask-help">${live ? t(
      'Ищем в последних 15 минутах эфира. Цитаты на английском. Для точного поиска попробуйте wind или temperature.',
      'Search the last 15 minutes of speech. Answers quote the original English. Try wind or temperature.',
    ) : t(
      'Спросите по-русски или по-английски. Модель подберёт цитаты с таймкодами.',
      'Ask in English or Russian. The model will select passages in the original language.',
    )}</p>
    <div class="ask-row"><input id="speech-question" type="search" autocomplete="off" minlength="2" maxlength="180"
      required placeholder="${live ? t('О чём говорили?', 'Ask about recent passages') : t('О чём говорил спикер?', 'What did the speaker say?')}">
      <button type="submit" class="primary">${ico('search', 16)}${t('Спросить', 'Ask')}</button></div>
    <div class="ask-examples">${recording.questions[lang].map(q => `<button type="button">${esc(q)}</button>`).join('')}</div>
    <div class="feed-reply" role="status"></div>
  </form>`;
}

function player(host, recording, signal) {
  const { segments, audio, source, duration } = recording;
  if (!/^https:\/\/cdn\.media\.ccc\.de\/events\/[\w./-]+\.mp3$/.test(audio) ||
      !youtubeWatch.test(source) ||
      !Number.isFinite(duration) || !segments.length) throw Error('Invalid recording');
  const translated = lang === 'ru' && segments.some(s => s.translation);
  const filterLabel = translated ? 'Поиск по переводу и оригиналу' : t('Поиск по английскому тексту', 'Search the English transcript');
  host.innerHTML = `<div class="speech-grid"><div>
    <section class="panel recording">
      <div class="feed-status"><span>${esc(recording.channel)}</span><span>${clock(duration)} · EN</span></div>
      <h2 lang="en">${esc(recording.title)}</h2><p>${esc(recording.author)}</p>
      <audio controls preload="none" aria-label="${esc(recording.title)}" src="${safe(audio)}"></audio>
      <div class="ask-error" role="status"></div>
      <div class="speech-links">${link(recording.original, t('Оригинал', 'Original'))}
        ${link(source, 'YouTube')} ${link(recording.license_url, recording.license)}</div>
    </section>
    ${ask(recording)}
  </div>
  <section class="panel transcript">
    <h2>${t('Расшифровка', 'Transcript')} <small>${num(segments.length)}</small></h2>
    <p class="ask-help">${t(translated ? 'Whisper распознал речь. В тексте и машинном переводе возможны ошибки.' :
      'Whisper распознал речь автоматически. Возможны ошибки.', 'Whisper transcript with selected edits. Errors are possible.')}</p>
    <label class="filter">${ico('search', 16)}<input type="search" aria-label="${filterLabel}" placeholder="${filterLabel}"></label>
    <div class="cues"></div>
  </section></div>`;
  const media = $('audio', host);
  const filter = $('.filter input', host);
  const cues = $('.cues', host);
  const error = $('.ask-error', host);
  function show() {
    const query = filter.value.trim().toLowerCase();
    const matches = segments.filter(s => s.text.toLowerCase().includes(query) ||
      (translated && s.translation?.toLowerCase().includes(query)));
    cues.innerHTML = matches.map(s =>
      `<button data-seek="${esc(s.start_seconds)}" data-end="${esc(s.end_seconds)}"><span>${ico('play', 13)}${clock(s.start_seconds)}</span>
       <span>${passage(s)}</span></button>`,
    ).join('') || `<p class="empty" role="status">${t('Совпадений нет.', 'No matches.')}</p>`;
    cues.scrollTop = 0;
  }
  show();
  filter.oninput = show;
  media.ontimeupdate = () => {
    const time = media.currentTime;
    const current = $('[aria-current]', cues);
    if (current && time >= +current.dataset.seek && time < +current.dataset.end) return;
    current?.removeAttribute('aria-current');
    const row = [...cues.children].find(c => time >= +c.dataset.seek && time < +c.dataset.end);
    row?.setAttribute('aria-current', 'time');
  };
  media.onerror = () => {
    error.textContent = t('Аудио недоступно. Откройте оригинал.', 'Audio unavailable. Open the original.');
  };
  host.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-seek]');
    if (!button) return;
    if (!cues.contains(button)) {
      if (filter.value) {
        filter.value = '';
        show();
      }
      const cue = $(`button[data-seek="${button.dataset.seek}"]`, cues);
      if (cue) cues.scrollTop += cue.getBoundingClientRect().top - cues.getBoundingClientRect().top;
    }
    media.currentTime = Number(button.dataset.seek);
    media.play().catch(err => {
      if (!signal.aborted && err.name !== 'AbortError') media.onerror();
    });
  }, { signal });
  signal.addEventListener('abort', () => {
    media.pause();
    media.removeAttribute('src');
    media.load();
  }, { once: true });
  if (hostedEngine) bindQuestion(host, {
    signal, endpoint: hostedOrigin + '/v1/ask',
    scope: { domain: 'speech', recording: recording.id, mature: recording.id === 'casino' },
    render: data => quotes(data, recording),
  });
}

const stationPage = station => 'https://bemidjiwx.org/youtube-livestreams.php#' + station.toLowerCase();

function timestamp(segment) {
  const start = new Date(segment.start_at), end = new Date(segment.end_at);
  if (!(end > start) || typeof segment.text !== 'string' || !segment.text) throw Error('Invalid radio segment');
  const iso = start.toISOString();
  return `<time datetime="${iso}">${iso.slice(0, 10)} · ${iso.slice(11, 19)}–${end.toISOString().slice(11, 19)} UTC</time>`;
}

function radioAnswer(data, station) {
  if (!data.sources.length) return `<p class="note">${t('В последних фрагментах совпадений нет.', 'No matches in recent passages.')}</p>`;
  const credit = data.mode === 'hosted model · extractive' ? esc(data.model)
    : t('Поиск по индексу без модели', 'Index results without model selection');
  return `<p class="note">${credit} · ${station}</p><ol>${data.sources.map((doc, i) => {
    const youtube = youtubeWatch.test(doc.source);
    if (doc.kind !== 'radio' || doc.station !== station || (!youtube && doc.source !== stationPage(station)))
      throw Error('Invalid radio reference');
    return `<li><span class="ref-number">[${i + 1}]</span><div>
      <p lang="en">${esc(doc.text)}</p><div class="speech-links">${timestamp(doc)}
      ${link(doc.source, youtube ? 'YouTube' : 'Bemidji WX')}</div></div></li>`;
  }).join('')}</ol>`;
}

function radio(host, signal) {
  const loading = t('Подключаемся… Первый запуск может занять минуту.', 'Connecting… First load may take a minute.');
  const unavailable = t('Обновления временно недоступны', 'Updates unavailable');
  const scope = { domain: 'radio' };
  host.innerHTML = `<div class="speech-grid radio"><div>
    <section class="panel recording">
      <div class="feed-status" role="status">${loading}</div>
      <h2>NOAA Weather Radio · Bemidji WX</h2>
      <p>${t('Синтезированная речь на английском. Неофициальная авторасшифровка может содержать ошибки. Прогнозы и предупреждения проверяйте на',
        'Synthetic speech in English. This unofficial transcript may contain errors. Check forecasts and alerts at')}
        ${link('https://www.weather.gov/', 'weather.gov')}.</p>
      <div class="speech-links"></div>
    </section>
    <div id="radio-question"></div>
  </div>
  <section class="panel transcript">
    <h2>${t('Последние фрагменты', 'Recent passages')} <small></small></h2>
    <p class="ask-help">${t('Обновляем каждые 12 секунд. Время приёма сигнала указано примерно и может отличаться от времени на YouTube.',
      'Updates every 12 seconds. Radio timestamps are approximate and may differ from YouTube.')}</p>
    <div class="cues" tabindex="0" role="region" aria-label="${t('Речь на английском', 'English speech')}"></div>
  </section></div>`;
  const status = $('.feed-status', host), links = $('.speech-links', host), cues = $('.cues', host);
  const question = $('#radio-question', host);
  const statuses = {
    warming: t('Подключаемся к радио', 'Connecting to radio'),
    listening: t('Распознаём речь', 'Transcribing'),
    retrying: t('Восстанавливаем связь', 'Reconnecting'),
    offline: unavailable,
  };
  let expiry, videoExpiry, pending = false;
  function showPassages(rows) {
    if (cues.innerHTML === rows) return;
    // Keep the same passage in view while someone reads earlier entries.
    const prior = $('time', cues);
    const top = prior?.getBoundingClientRect().top;
    cues.innerHTML = rows;
    if (prior && cues.scrollTop) {
      const anchor = $(`time[datetime="${prior.dateTime}"]`, cues);
      if (anchor) cues.scrollTop += anchor.getBoundingClientRect().top - top;
    }
  }
  function reset() {
    clearTimeout(videoExpiry);
    status.textContent = scope.station ? scope.station + ' · ' + unavailable : unavailable;
    links.innerHTML = scope.station ? link(stationPage(scope.station), 'Bemidji WX') : '';
  }
  async function poll() {
    if (pending) return;
    pending = true;
    try {
      const response = await fetch(hostedOrigin + '/v1/radio', {
        cache: 'no-store', redirect: 'error', signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
      });
      if (!response.ok) throw Error();
      const { station, status: state, youtube, segments } = await response.json();
      if (signal.aborted) return;
      if (!['WWG98', 'WWF83', 'WXM99'].includes(station) || !Object.hasOwn(statuses, state)) throw Error();
      const latest = Date.parse(segments.at(-1)?.end_at);
      const rows = segments.reverse().map(doc =>
        `<div>${timestamp(doc)}<p lang="en">${esc(doc.text)}</p></div>`,
      ).join('') || `<p class="empty">${t('Пока нет фрагментов.', 'No passages yet.')}</p>`;
      if (!scope.station) {
        question.innerHTML = ask({ id: 'live', questions: {
          ru: ['Что прозвучало последним?', 'Что говорили про ветер?'],
          en: ['What was said most recently?', 'What did they say about wind?'],
        } });
        bindQuestion(question, { signal, endpoint: hostedOrigin + '/v1/ask', scope,
          render: data => radioAnswer(data, scope.station) });
      } else if (scope.station !== station) {
        $('#speech-question', host).dispatchEvent(new Event('input'));
        cues.scrollTop = 0;
      }
      scope.station = station;
      showPassages(rows);
      $('.transcript small', host).textContent = num(segments.length);
      const now = Date.now(), checked = Date.parse(youtube?.checked_at);
      const fresh = (time, ttl) => time <= now + 30000 && now - time < ttl;
      const confirmed = state !== 'offline' && youtubeWatch.test(youtube?.url) && fresh(checked, 300000) &&
        Date.parse(youtube.started_at) <= now;
      const label = state === 'listening' && !fresh(latest, 90000) ? t('Ждём новую речь', 'Waiting for speech') : statuses[state];
      const message = `<strong>${station} · EN</strong><span>${label}</span>`;
      if (status.innerHTML !== message) status.innerHTML = message;
      const sources = link(stationPage(station), 'Bemidji WX') + (confirmed
        ? link(youtube.url, t('YouTube · В эфире', 'YouTube · Live')) : '');
      if (links.innerHTML !== sources) links.innerHTML = sources;
      clearTimeout(expiry);
      clearTimeout(videoExpiry);
      expiry = setTimeout(reset, 30000);
      if (confirmed) videoExpiry = setTimeout(() => links.lastElementChild?.remove(), checked + 300000 - now);
    } catch {
      if (!signal.aborted) reset();
    } finally {
      pending = false;
    }
  }
  poll();
  const interval = setInterval(poll, 12000);
  signal.addEventListener('abort', () => {
    clearInterval(interval);
    clearTimeout(expiry);
    clearTimeout(videoExpiry);
  }, { once: true });
}

export function speech(id) {
  const live = id === 'live';
  const mature = id === 'casino';
  const key = mature ? 'casino' : 'godot';
  const controller = new AbortController();
  const { signal } = controller;
  main.innerHTML = title(speechLabel, live ? t(
    'Распознаём звук радиостанции, которая также вещает на YouTube. Аудио не сохраняем.',
    'We transcribe a radio feed also broadcast on YouTube. Audio is not archived.',
  ) : t(
    'Две открытые записи конференций. Нажмите на время, чтобы услышать фрагмент.',
    'Two open conference recordings. Select a timestamp to hear the original passage.',
  ), `<a class="source" href="#live">${ico('left')}${t('К эфирам', 'Back to streams')}</a>`) +
    `<div class="providers speech-tabs">
      <a class="primary" href="#speech" ${live || mature ? '' : 'aria-current="page"'}>GodotFest</a>
      <a class="primary" href="#speech/casino" ${mature ? 'aria-current="page"' : ''}>${t('Игры для казино', 'Casino games')} · 18+</a>
      <a class="primary" href="#speech/live" ${live ? 'aria-current="page"' : ''}>${ico('live', 16)}${t('Радио NOAA', 'NOAA Radio')}</a>
    </div><div id="speech"></div>`;
  const host = $('#speech');
  async function open() {
    host.innerHTML = `<p class="empty" role="status">${t('Открываем запись…', 'Opening recording…')}</p>`;
    try {
      const recording = await dataset('speech/' + key);
      if (signal.aborted) return;
      if (recording.id !== key) throw Error('Wrong recording');
      player(host, recording, signal);
      if (mature) $('audio', host).focus({ preventScroll: true });
    } catch {
      if (signal.aborted) return;
      host.innerHTML = `<p class="empty" role="status">${t('Не удалось открыть запись.', 'Could not open recording.')}
        <button class="primary">${t('Повторить', 'Retry')}</button></p>`;
      $('button', host).onclick = open;
    }
  }
  if (live) {
    if (hostedEngine) radio(host, signal);
    else host.innerHTML = `<p class="note">${t('Радио доступно в', 'Radio is available in the')}
      ${link(`https://troyanoff97.github.io/riverscope-engine/?lang=${lang}#speech/live`, t('публичной версии', 'public version'))}.</p>`;
  } else if (mature) {
    host.innerHTML = `<div class="age-prompt panel"><p>${t(
      'Доклад о разработке игр для казино доступен только совершеннолетним.',
      'This talk on casino game development is for adults only.',
    )}</p><button class="primary" id="age">${t('Мне 18 лет или больше', 'I am 18 or older')}</button></div>`;
    $('#age').onclick = open;
  } else open();
  return () => controller.abort();
}
