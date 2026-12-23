import { $, main, dataset, title, ico, link, safe, num, esc } from './base.js';
import { t } from './i18n.js';
import { watch, watchLabel } from './watch.js';
import { bindQuestion, clock, hostedEngine, hostedOrigin } from './evidence.js';

export const speechLabel = t('Речь с таймкодами', 'Timestamped speech');
export const notesLabel = t('Заметки об эфире WildsBet', 'WildsBet stream notes');
const lang = t('ru', 'en');
const wptFile = 'Incredibly_Unbelievable_Fold_on_the_World_Poker_Tour.webm';
const wptVideo = 'https://upload.wikimedia.org/wikipedia/commons/f/fd/' + wptFile;
const wptPoster = `https://thumb.wikimedia.org/wikipedia/commons/thumb/f/fd/${wptFile}/960px-${wptFile}.jpg`;
const wptLabel = t('Покер WPT · 18+', 'WPT Poker · 18+');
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
        <button type="button" data-seek="${start}">${ico('play', 14)}${recording.id === 'wpt' ? t('Смотреть', 'Watch') : t('Слушать', 'Listen')} ${clock(start)}</button>
        ${link(url, 'YouTube')}
      </div></div></li>`;
  }).join('')}</ol>`;
}

function ask(recording) {
  const notes = recording.id === 'wildsbet';
  const monitoring = recording.id === 'watch';
  const live = monitoring || recording.id === 'live';
  const wpt = recording.id === 'wpt';
  const placeholder = notes ? t('Что было на экране?', 'What was on screen?') : live ? t('О чём говорили?', 'Ask about recent passages')
    : wpt ? t('Вопрос о раздаче', 'Ask about this hand') : t('О чём говорил спикер?', 'What did the speaker say?');
  if (!hostedEngine) return `<p class="note">${t(
    'Поиск по тексту работает в браузере. Для вопросов модели откройте',
    'Text search runs in your browser. To ask the model, open the',
  )} ${link(`https://troyanoff97.github.io/riverscope-engine/?lang=${lang}#speech/${recording.id}`,
    t('публичную версию', 'public version'))}.</p>`;
  return `<form class="feed-ask panel">
    <div class="ask-heading"><label for="speech-question"><span class="rag-mark">${ico('layers', 15)} RAG</span>
      ${notes ? t('Вопрос об эфире', 'Ask about the stream') : live ? t('Вопрос по эфиру', 'Ask about the broadcast') :
        wpt ? t('Вопрос по раздаче', 'Ask about the hand') : t('Вопрос по записи', 'Ask about the recording')}</label></div>
    <p class="ask-help">${notes ? t(
      'Нажмите на время в ответе, чтобы выделить заметку в ленте.',
      'Select a visual observation to highlight its note on the timeline.',
    ) : monitoring ? t(
      'Распознаём речь на английском. Для поиска подойдут английские слова и русские игровые термины.',
      'We transcribe English speech. Search using English keywords.',
    ) : live ? t(
      'Ищем в последних 15 минутах эфира. Цитаты на английском. Для точного поиска попробуйте wind или temperature.',
      'Search the last 15 minutes of speech. Answers quote the original English. Try wind or temperature.',
    ) : wpt ? t(
      'Нажмите на время в цитате, чтобы увидеть этот момент раздачи.',
      'Select a timestamp in a quote to watch that moment in the hand.',
    ) : t(
      'Спросите по-русски или по-английски. Модель подберёт цитаты с таймкодами.',
      'Ask in English or Russian. The model will select passages in the original language.',
    )}</p>
    <div class="ask-row"><input id="speech-question" type="search" autocomplete="off" minlength="2" maxlength="180"
      required placeholder="${placeholder}">
      <button type="submit" class="primary">${ico('search', 16)}${t('Спросить', 'Ask')}</button></div>
    <div class="ask-examples">${recording.questions[lang].map(q => `<button type="button">${esc(q)}</button>`).join('')}</div>
    <div class="feed-reply" role="status"></div>
  </form>`;
}

function observationTime(note) {
  const iso = new Date(note.observed_at).toISOString();
  return `<time datetime="${iso}">${iso.slice(11, 19)} UTC</time>`;
}

function observations(host, recording, signal) {
  const { segments, source } = recording;
  if (source !== 'https://www.youtube.com/watch?v=JcPFo0ikwEY' || recording.author !== 'WildsBet' ||
      recording.method !== 'manual' || recording.kind !== 'observation' || !segments.length || segments.some(s => !s.text || !s.translation || !Number.isFinite(Date.parse(s.observed_at)))) {
    throw Error('Invalid observations');
  }
  const day = new Date(segments[0].observed_at).toISOString().slice(0, 10);
  const search = t('Поиск по заметкам и времени', 'Search notes or timestamps');
  host.innerHTML = `<div class="speech-grid observations"><div>
    <section class="panel recording">
      <div class="feed-status"><span>YouTube · 18+</span><span>${day} · UTC</span></div>
      <h2 tabindex="-1" lang="en">${esc(recording.title)}</h2>
      <p>${t('В эфире показывали записи демоигр. Во время просмотра мы вручную составили семь заметок по кадрам. Видео и голос автоматически не распознавали.',
        'The stream showed recordings of demo games. We took seven notes by hand while watching. No automatic video or voice recognition was used.')}</p>
      <div class="speech-links">${link(source, t('Эфир WildsBet', 'WildsBet stream'))}
        ${link('https://support.google.com/youtube/answer/2797468', 'CC BY')}</div>
    </section>
    ${ask(recording)}
  </div>
  <section class="panel transcript">
    <h2>${t('Лента наблюдений', 'Observation timeline')} <small></small></h2>
    <p class="ask-help">${t('Время наблюдения указано в UTC. Перемотка эфира недоступна.',
      'Times indicate when we observed each event in UTC. The stream cannot be rewound.')}</p>
    <label class="filter">${ico('search', 16)}<input type="search" aria-label="${search}" placeholder="${search}"></label>
    <div class="cues"></div>
  </section></div>`;
  const filter = $('.filter input', host), cues = $('.cues', host);
  const normalize = value => value.toLowerCase().replaceAll('ё', 'е');
  function show() {
    const terms = normalize(filter.value.trim()).split(/\s+/);
    const rows = segments.map((s, i) => {
      const text = normalize(`${s.translation} ${s.text} ${s.observed_at}`);
      if (!terms.every(term => text.includes(term))) return '';
      return `<button type="button" data-note="${i}"><span>${observationTime(s)}</span>
        <span>${esc(t(s.translation, s.text))}</span></button>`;
    }).filter(Boolean);
    $('.transcript small', host).textContent = num(rows.length);
    cues.innerHTML = rows.join('') || `<p class="empty" role="status">${t('Совпадений нет.', 'No matches.')}</p>`;
    cues.scrollTop = 0;
  }
  show();
  filter.oninput = show;
  host.addEventListener('click', event => {
    const button = event.target.closest('button[data-note]');
    if (!button) return;
    if (!cues.contains(button) && filter.value) {
      filter.value = '';
      show();
    }
    const target = $(`button[data-note="${button.dataset.note}"]`, cues);
    $('[aria-current]', cues)?.removeAttribute('aria-current');
    target.setAttribute('aria-current', 'true');
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: 'nearest' });
  }, { signal });
  if (!hostedEngine) return;
  bindQuestion(host, {
    signal, endpoint: hostedOrigin + '/v1/ask',
    scope: { domain: 'speech', recording: recording.id, mature: true },
    render: data => {
      if (!data.sources.length) return `<p class="note">${t('Подтверждений по этому вопросу нет.', 'No evidence found for this question.')}</p>`;
      const doc = data.sources[0];
      if (doc.kind === 'broadcast') {
        if (doc.id !== 'youtube-JcPFo0ikwEY' || doc.source !== source || !Number.isFinite(Date.parse(doc.started_at)) ||
            !doc.text || !doc.translation || data.sources.length !== 1) throw Error('Invalid broadcast');
        const checked = new Date(doc.observed_at).toISOString();
        return `<p>${esc(t(doc.translation, doc.text))}</p><p class="note">${t('Проверено', 'Checked')}
          <time datetime="${checked}">${checked.slice(0, 10)} · ${checked.slice(11, 19)} UTC</time></p>
          <div class="speech-links">${link(source, 'YouTube · WildsBet')}</div>`;
      }
      const credit = data.mode === 'hosted model · extractive' ? esc(data.model) :
        t('Поиск по индексу', 'Index search');
      return `<p class="note">${credit} · ${t('Заметки по кадрам', 'Visual notes')}</p><ol>${data.sources.map(doc => {
        const i = segments.findIndex((s, n) => doc.id === `speech-wildsbet-${n + 1}` &&
          doc.observed_at === s.observed_at && doc.text === s.text);
        if (doc.kind !== 'observation' || doc.source !== source || i < 0) throw Error('Invalid observation');
        const note = segments[i];
        return `<li><button type="button" data-note="${i}">
          <span>${ico('clock', 15)}${observationTime(note)} · ${t('К заметке', 'Show note')} ${ico('right', 14)}</span>
          ${esc(t(note.translation, note.text))}</button></li>`;
      }).join('')}</ol>`;
    },
  });
}

function subtitles(media, segments) {
  if (!window.VTTCue) return;
  for (const code of ['en', 'ru']) {
    const russian = code === 'ru';
    const track = media.addTextTrack(russian ? 'subtitles' : 'captions', russian ? 'Русский' : 'English', code);
    for (const segment of segments) {
      const text = russian ? segment.translation || segment.text : segment.text;
      const cue = new VTTCue(segment.start_seconds, segment.end_seconds,
        text.replaceAll('&', '&amp;').replaceAll('<', '&lt;'));
      cue.line = 0; // Keep captions at the top, clear of cards and chip counts.
      track.addCue(cue);
    }
    track.mode = code === lang ? 'showing' : 'disabled';
  }
}

function player(host, recording, signal) {
  const { segments, audio, source, duration } = recording;
  const video = recording.id === 'wpt';
  const validMedia = video ? audio === wptVideo && source === 'https://www.youtube.com/watch?v=InFMhKlDIxU'
    : /^https:\/\/cdn\.media\.ccc\.de\/events\/[\w./-]+\.mp3$/.test(audio) && youtubeWatch.test(source);
  if (!validMedia || !Number.isFinite(duration) || !segments.length) throw Error('Invalid recording');
  const translated = lang === 'ru' && segments.some(s => s.translation);
  const filterLabel = translated ? 'Поиск по переводу и оригиналу' : t('Поиск по английскому тексту', 'Search the English transcript');
  const playerCard = `<section class="panel recording">
      <div class="feed-status"><span>${video ? t('Архив', 'Archive') + ' · ' + esc(recording.author) : esc(recording.channel)}</span>
        <span>${clock(video ? Math.round(duration) : duration)} · EN</span></div>
      ${video ? `<h2>WPT Rolling Thunder 2018</h2>
        <p>${t('Иэн Стайнман против Джо Маккиена', 'Ian Steinman vs. Joe McKeehen')}</p>
        <video controls playsinline preload="metadata" aria-label="${esc(recording.title)}" poster="${wptPoster}" src="${safe(audio)}"></video>`
      : `<h2 lang="en">${esc(recording.title)}</h2><p>${esc(recording.author)}</p>
        <audio controls preload="none" aria-label="${esc(recording.title)}" src="${safe(audio)}"></audio>`}
      <div class="ask-error" role="status"></div>
      <div class="speech-links">${link(recording.original, video ? 'Wikimedia' : t('Оригинал', 'Original'))}
        ${link(source, 'YouTube')} ${link(recording.license_url, recording.license)}</div>
    </section>`;
  const transcript = `<section class="panel transcript">
    <h2>${t('Расшифровка', 'Transcript')} <small>${num(segments.length)}</small></h2>
    <p class="ask-help">${video ? t(
      'Комментарии на английском с русским переводом. В автоматическую расшифровку и перевод внесены правки.',
      'English commentary with optional Russian subtitles. Automatic transcription and translation with edits.',
    ) : t(translated ? 'Whisper распознал речь. В тексте и машинном переводе возможны ошибки.' :
      'Whisper распознал речь автоматически. Возможны ошибки.', 'Whisper transcript with selected edits. Errors are possible.')}</p>
    <label class="filter">${ico('search', 16)}<input type="search" aria-label="${filterLabel}" placeholder="${filterLabel}"></label>
    <div class="cues"></div>
  </section>`;
  host.innerHTML = video
    ? `<div class="speech-grid wpt">${playerCard}<div>${ask(recording)}${transcript}</div></div>`
    : `<div class="speech-grid"><div>${playerCard}${ask(recording)}</div>${transcript}</div>`;
  const media = $('audio, video', host);
  if (video) subtitles(media, segments);
  const filter = $('.filter input', host);
  const cues = $('.cues', host);
  const error = $('.ask-error', host);
  function show() {
    const query = filter.value.trim().toLowerCase();
    const matches = segments.filter(s => s.text.toLowerCase().includes(query) ||
      (translated && s.translation?.toLowerCase().includes(query)));
    cues.innerHTML = matches.map(s => {
      const start = s.start_seconds;
      const cue = `<button data-seek="${esc(start)}" data-end="${esc(s.end_seconds)}"><span>${ico('play', 13)}${clock(start)}</span>
        <span>${passage(s)}</span></button>`;
      if (!video) return cue;
      const label = `YouTube · ${clock(start)}`;
      return `<div class="video-cue">${cue}<a class="source" title="${label}" aria-label="${label}" target="_blank"
        rel="noopener noreferrer" href="${safe(source + '&t=' + Math.floor(start) + 's')}">${ico('external', 16)}</a></div>`;
    }).join('') || `<p class="empty" role="status">${t('Совпадений нет.', 'No matches.')}</p>`;
    cues.scrollTop = 0;
  }
  show();
  filter.oninput = show;
  media.ontimeupdate = () => {
    const time = media.currentTime;
    const current = $('[aria-current]', cues);
    if (current && time >= +current.dataset.seek && time < +current.dataset.end) return;
    current?.removeAttribute('aria-current');
    const row = [...cues.querySelectorAll('button')].find(c => time >= +c.dataset.seek && time < +c.dataset.end);
    row?.setAttribute('aria-current', 'time');
  };
  media.onerror = () => {
    error.textContent = video ? t('Видео недоступно. Откройте запись на YouTube.', 'Video unavailable. Open the recording on YouTube.')
      : t('Аудио недоступно. Откройте оригинал.', 'Audio unavailable. Open the original.');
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
    if (video) media.scrollIntoView({ block: 'nearest' });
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
    scope: { domain: 'speech', recording: recording.id, mature: video || recording.id === 'casino' },
    render: data => quotes(data, recording),
  });
}

const stationPage = station => 'https://bemidjiwx.org/youtube-livestreams.php#' + station.toLowerCase();

function timestamp(segment) {
  const start = new Date(segment.start_at), end = new Date(segment.end_at);
  if (!(end > start) || typeof segment.text !== 'string' || !segment.text) throw Error('Invalid speech segment');
  const iso = start.toISOString();
  return `<time datetime="${iso}">${iso.slice(0, 10)} · ${iso.slice(11, 19)}–${end.toISOString().slice(11, 19)} UTC</time>`;
}

function liveAnswer(data, { station, stream }) {
  if (!data.sources.length) return `<p class="note">${t('В последних фрагментах совпадений нет.', 'No matches in recent passages.')}</p>`;
  const credit = data.mode === 'hosted model · extractive' ? esc(data.model)
    : t('Поиск по индексу без модели', 'Index results without model selection');
  return `<p class="note">${credit} · ${esc(stream ? stream.channel : station)}</p><ol>${data.sources.map((doc, i) => {
    const youtube = youtubeWatch.test(doc.source);
    const matches = stream
      ? doc.kind === 'watch' && doc.stream_id === stream.id && doc.source === stream.source
      : doc.kind === 'radio' && doc.station === station && (youtube || doc.source === stationPage(station));
    if (!matches) throw Error('Invalid speech reference');
    return `<li><span class="ref-number">[${i + 1}]</span><div>
      <p lang="en">${esc(doc.text)}</p><div class="speech-links">${timestamp(doc)}
      ${link(doc.source, youtube ? 'YouTube' : stream ? 'Kick' : 'Bemidji WX')}</div></div></li>`;
  }).join('')}</ol>`;
}

function showPassages(cues, segments) {
  const rows = segments.slice().reverse().map(doc =>
    `<div>${timestamp(doc)}<p lang="en">${esc(doc.text)}</p></div>`,
  ).join('') || `<p class="empty">${t('Пока нет фрагментов.', 'No passages yet.')}</p>`;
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

function openStream(host, stream, signal, heading) {
  const keyword = stream.topic === 'poker' ? t('Ривер', 'river') : t('Джекпот', 'jackpot');
  const question = ask({ id: 'watch', questions: {
    ru: ['Что прозвучало последним?', keyword], en: ['What was said most recently?', keyword],
  } });
  host.innerHTML = `<div class="speech-grid radio"><div>
    <section class="panel recording">
      <div class="feed-status">${heading}</div>
      <h2 tabindex="-1">${esc(stream.channel)}</h2>
      <div class="speech-links">${link(stream.source, t('Перейти к эфиру', 'Open stream'))}
        ${link(stream.proof, stream.credit ? 'RSS' : t('Разрешение автора', 'Creator permission'))}</div>
      ${stream.credit ? `<p class="ask-help">${esc(stream.credit)}</p>
        <div class="speech-links">${link(stream.audio_source, t('Звук автора', 'Original audio'))}
          ${link(stream.license_url, stream.license)}</div>` : ''}
    </section>${question}</div>
    <section class="panel transcript">
      <h2>${t('Последние фрагменты', 'Recent passages')}</h2>
      <p class="ask-help">${t('Автоматическая расшифровка. Время приёма звука указано примерно.',
        'Automatic transcript. Audio reception times are approximate.')}</p>
      <div class="cues" tabindex="0" role="region" aria-label="${t('Речь на английском', 'English speech')}"></div>
    </section></div>`;
  bindQuestion(host, { signal, endpoint: hostedOrigin + '/v1/ask',
    scope: { domain: 'watch', stream_id: stream.id, mature: true },
    render: data => liveAnswer(data, { stream }) });
  return segments => showPassages($('.cues', host), segments);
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
      if (!scope.station) {
        question.innerHTML = ask({ id: 'live', questions: {
          ru: ['Что прозвучало последним?', 'Что говорили про ветер?'],
          en: ['What was said most recently?', 'What did they say about wind?'],
        } });
        bindQuestion(question, { signal, endpoint: hostedOrigin + '/v1/ask', scope,
          render: data => liveAnswer(data, scope) });
      } else if (scope.station !== station) {
        $('#speech-question', host).dispatchEvent(new Event('input'));
        cues.scrollTop = 0;
      }
      scope.station = station;
      showPassages(cues, segments);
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
  const monitoring = id === 'watch';
  const live = id === 'live';
  const wpt = id === 'wpt';
  const notes = id === 'wildsbet';
  const mature = wpt || notes || id === 'casino';
  const key = mature ? id : 'godot';
  const controller = new AbortController();
  const { signal } = controller;
  main.innerHTML = title(notes ? notesLabel : speechLabel, notes ? t(
    'Ручная разметка кадров с таймкодами UTC. Время начала эфира сверяем с YouTube.',
    'Manual observations with UTC timestamps. We check the stream start time against YouTube.',
  ) : monitoring ? t(
    'Ищем трансляции покера и казино на YouTube и Kick, для которых авторы разрешили распознавание речи.',
    'Check which poker and casino streams on YouTube and Kick have permission for speech recognition.',
  ) : live ? t(
    'Распознаём звук радиостанции, которая также вещает на YouTube. Аудио не сохраняем.',
    'We transcribe a radio feed also broadcast on YouTube. Audio is not archived.',
  ) : wpt ? t(
    'Фрагмент трансляции с финального стола WPT. Выберите таймкод или задайте вопрос о раздаче.',
    'Archived clip from a WPT final table. Pick a timestamp or ask about the hand.',
  ) : t(
    'Выберите запись и нажмите на время, чтобы услышать фрагмент.',
    'Choose a recording and select a timestamp to hear the original passage.',
  ), `<a class="source" href="#live">${ico('left')}${t('К эфирам', 'Back to streams')}</a>`) +
    `<div class="providers speech-tabs">
      <a class="primary" href="#speech" ${monitoring || live || mature ? '' : 'aria-current="page"'}>GodotFest</a>
      <a class="primary" href="#speech/wpt" ${wpt ? 'aria-current="page"' : ''}>${wptLabel}</a>
      <a class="primary" href="#speech/casino" ${id === 'casino' ? 'aria-current="page"' : ''}>${t('Игры для казино', 'Casino games')} · 18+</a>
      <a class="primary" href="#speech/live" ${live ? 'aria-current="page"' : ''}>${ico('live', 16)}${t('Радио NOAA', 'NOAA Radio')}</a>
      <a class="primary" href="#speech/watch" ${monitoring ? 'aria-current="page"' : ''}>${ico('pipeline', 16)}${watchLabel}</a>
      <a class="primary" href="#speech/wildsbet" ${notes ? 'aria-current="page"' : ''}>${t('Заметки WildsBet', 'WildsBet notes')} · 18+</a>
    </div><div id="speech"></div>`;
  const host = $('#speech');
  async function open() {
    host.innerHTML = `<p class="empty" role="status">${notes ? t('Открываем заметки…', 'Loading notes…') : t('Открываем запись…', 'Opening recording…')}</p>`;
    try {
      const recording = await dataset('speech/' + key);
      if (signal.aborted) return;
      if (recording.id !== key) throw Error('Wrong recording');
      if (notes) observations(host, recording, signal);
      else player(host, recording, signal);
      if (mature) $(notes ? '.recording h2' : 'audio, video', host).focus({ preventScroll: true });
      if ((wpt || notes) && matchMedia('(max-width: 800px)').matches) $('.recording', host).scrollIntoView();
    } catch {
      if (signal.aborted) return;
      host.innerHTML = `<p class="empty" role="status">${notes ? t('Не удалось открыть заметки.', 'Could not load notes.') : t('Не удалось открыть запись.', 'Could not open recording.')}
        <button class="primary">${t('Повторить', 'Retry')}</button></p>`;
      $('button', host).onclick = open;
    }
  }
  if (monitoring || live) {
    if (!hostedEngine) host.innerHTML = `<p class="note">${t('Откройте раздел в', 'Open this section in the')}
      ${link(`https://troyanoff97.github.io/riverscope-engine/?lang=${lang}#speech/${id}`, t('публичной версии', 'public version'))}.</p>`;
    else if (monitoring) watch(host, signal, openStream);
    else radio(host, signal);
  } else if (mature) {
    host.innerHTML = `<div class="age-prompt panel"><p>${notes ? t(
      'Заметки об эфире WildsBet с записями демоигр доступны только совершеннолетним.',
      'Notes on the WildsBet stream of recorded demo games are for adults only.',
    ) : wpt ? t(
      'Архив WPT Rolling Thunder 2018 доступен с 18 лет. После подтверждения браузер загрузит видео с Wikimedia Commons.',
      'The WPT Rolling Thunder 2018 archive is for adults only. After confirmation your browser loads video from Wikimedia Commons.',
    ) : t(
      'Доклад о разработке игр для казино доступен только совершеннолетним.',
      'This talk on casino game development is for adults only.',
    )}</p><button class="primary" id="age">${t('Мне 18 лет или больше', 'I am 18 or older')}</button></div>`;
    $('#age').onclick = open;
  } else open();
  return () => controller.abort();
}
