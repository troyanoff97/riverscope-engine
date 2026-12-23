import { $, main, esc, ico, link, num, dataset, title } from './base.js';
import { ru, t, locale } from './i18n.js';
import { sourceHealth } from './status.js';
import { poker, variantName } from './poker.js';
import { cs2, casino, pipeline } from './explore.js';
import { attribution, hostedEngine, localEngine } from './evidence.js';
import { origin, streams } from './streams.js';
import { speech, speechLabel, notesLabel } from './speech.js';

const tabs = {
  poker: t('Покер', 'Poker'),
  cs2: t('Киберспорт', 'Esports'),
  casino: t('Казино', 'Casino'),
  live: t('Эфиры', 'Streams'),
  pipeline: t('Сбор данных', 'Pipeline'),
};
const lang = $('#lang');
if (!ru) {
  lang.innerHTML = 'RU<i>/</i><b>EN</b>';
  lang.hreflang = 'ru';
  lang.setAttribute('aria-label', 'Переключить на русский');
  $('#edition').textContent = 'Data explorer';
} else {
  $('.skip').textContent = 'Перейти к содержимому';
  $('nav').setAttribute('aria-label', 'Разделы');
  $('#github').setAttribute('aria-label', 'Код проекта на GitHub');
  $('#search').setAttribute('aria-label', 'Поиск по архиву');
  $('#search').title = 'Поиск по архиву (/)';
  const links = document.querySelectorAll('footer a');
  links[0].textContent = 'Источники и конфиденциальность';
  links[1].textContent = 'Сборщик на Go ↗';
  links[2].textContent = 'Обработка на Python ↗';
  $('#finder').setAttribute('aria-label', 'Поиск по архиву');
  $('#lookup input').placeholder = 'Раздача, игрок, карта или месяц…';
  $('#lookup input').setAttribute('aria-label', 'Найти раздачу, раунд или отчёт');
  $('.close').setAttribute('aria-label', 'Закрыть поиск');
}
$('nav').innerHTML = Object.entries(tabs)
  .map(([key, name]) => `<a href="#${key}">${ico(key)}${name}</a>`)
  .join('');
$('#search').innerHTML = ico('search', 16) + '<span>' + t('Поиск', 'Search') + '</span><kbd>/</kbd>';
$('#github').innerHTML = ico('github', 22);
const dialog = $('#finder'),
  query = $('#lookup input'),
  out = $('#results');
const mediaPages = { poker, cs2, casino, live: streams, pipeline };
let cleanup,
  revision = 0;
async function render() {
  const ticket = ++revision;
  lang.href = t('?lang=en', '?lang=ru') + location.hash;
  cleanup?.();
  cleanup = null;
  document.onkeydown = null;
  dialog.close();
  const [key, id, topic] = location.hash.substring(1).split('/');
  const tab = key === 'speech' ? 'live' : Object.hasOwn(tabs, key) ? key : key === 'sources' ? 'sources' : 'poker';
  const heading = id === 'wildsbet' ? notesLabel : speechLabel;
  document.title = 'RiverScope · ' + (key === 'speech' ? heading : tabs[tab] || t('Источники', 'Sources'));
  document.querySelectorAll('nav a').forEach((a) => {
    if (a.hash === '#' + tab) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  window.scrollTo(0, 0);
  if (tab === 'sources') {
    sources();
    return;
  }
  main.innerHTML = `<p class="empty" role="status">${t('Загружаем архив…', 'Opening the archive…')}</p>`;
  try {
    const data =
      tab === 'pipeline'
        ? await Promise.all(['poker', 'cs2', 'casino', 'loopback', 'media'].map(dataset))
        : tab === 'live'
          ? null
          : await dataset(tab);
    if (ticket !== revision) return;
    const release = key === 'speech' ? speech(id) : mediaPages[tab](data, id, topic);
    if (tab === 'pipeline') {
      const disconnect = sourceHealth();
      cleanup = () => {
        disconnect();
        release();
      };
    } else cleanup = release;
  } catch (e) {
    console.error(e);
    main.innerHTML = `<div class="empty"><p>${t('Не удалось открыть этот набор данных.', 'Unable to open this dataset.')}</p><button class="primary" id="retry">${t('Повторить', 'Try again')}</button></div>`;
    $('#retry').onclick = render;
  }
}
function sources() {
  const groups = [
    [
      t('Истории раздач', 'Hand histories'),
      t(
        'Juho Kim · Poker Hand Histories v2. Данные приведены к общему формату, ход каждой раздачи восстановлен по журналу действий. CC BY 4.0.',
        'Juho Kim · Poker Hand Histories v2. Normalized PHH records and reconstructed action timelines. CC BY 4.0.',
      ),
      'https://zenodo.org/records/13997158',
    ],
    [
      t('Наблюдения в раундах', 'Round snapshots'),
      t(
        'William Bishop · CS2RB v1.0. Отобраны раунды с клатчами, координаты приведены к общему масштабу, рассчитаны показатели матчей. CC BY 4.0.',
        'William Bishop · CS2RB v1.0. Filtered clutch rounds, scaled coordinates and aggregated match counts. CC BY 4.0.',
      ),
      'https://doi.org/10.5281/zenodo.22970589',
    ],
    [
      t('Ежемесячные отчёты', 'Monthly reports'),
      t(
        'Комиссия по контролю за азартными играми штата Пенсильвания. Суммы приведены в долларах США. Для каждого месяца доступны исходная таблица и отчёт.',
        'Pennsylvania Gaming Control Board. Aggregated monthly amounts in USD. Each period links to the original spreadsheet and report.',
      ),
      'https://gamingcontrolboard.pa.gov/taxonomy/term/55',
    ],
    [
      t('Звуки', 'Media'),
      t(
        'Kenney · Casino Audio. Два звуковых эффекта по лицензии CC0. Звук можно включить в плеере раздачи.',
        'Kenney · Casino Audio. Two CC0 sound effects. Play them with the sound control in the hand viewer.',
      ),
      'https://opengameart.org/content/54-casino-sound-effects-cards-dice-chips',
    ],
    [
      t('Анимация', 'Open media'),
      t(
        'Casint · Riffle shuffle, CC0. При загрузке проверены все 75 кадров GIF.',
        'Casint · Riffle shuffle, CC0. The collector verifies all 75 GIF frames.',
      ),
      'https://commons.wikimedia.org/wiki/File:Riffle_shuffle.gif',
    ],
    [
      t('Фотография', 'Photography'),
      t(
        'Julian Lupyan · Pile of Poker Chips, CC0. На сайте опубликованы только метаданные файла.',
        'Julian Lupyan · Pile of Poker Chips, CC0. Only file metadata is published here.',
      ),
      'https://commons.wikimedia.org/wiki/File:Pile_of_Poker_Chips.jpg',
    ],
    [
      t('Эфиры и видео', 'Live sources'),
      t(
        'Прямые эфиры Kick поступают через API платформы. Видео YouTube берём из лент каналов PokerStars, ESL Counter-Strike и Inside Asian Gaming. Когда доступен YouTube Data API, дополнительно показываем прямые эфиры по теме. В режиме Atom доступны только ролики каналов. Для поиска нужны названия, каналы, язык, даты и доступные описания. Сервис обновляет индекс при запросах и в фоне. Метаданные хранятся в памяти до 24 часов с момента сбора. В локальной версии индекс можно очистить в разделе «Сбор данных». Свои субтитры остаются на компьютере до удаления. Сайт не хранит видеозаписи.',
        'Live Kick listings come from the Kick API. YouTube uploads come from the PokerStars, ESL Counter-Strike and Inside Asian Gaming channels. When the YouTube Data API is available, we also show live streams for the selected topic. Atom feeds include channel uploads only. Search uses titles, channels, languages, dates and available descriptions. Requests and background refreshes update the index. Metadata stays in memory for up to 24 hours from collection. In the local edition, you can clear this index in Pipeline. Imported captions stay on your computer until removed. RiverScope stores no video files.',
      ),
      'https://www.youtube.com/t/terms',
    ],
  ];
  main.innerHTML =
    title(
      t('Источники и конфиденциальность', 'Sources & privacy'),
      t(
        'Независимый проект по анализу данных. Здесь нет ставок, регистрации и платежей.',
        'An independent data portfolio. No betting, login or payments.',
      ),
    ) +
    `<div class="panel prose">${groups.map(([name, text, url]) => `<h2>${link(url, name)}</h2><p>${text}</p>`).join('')}
 <p>${link('https://creativecommons.org/licenses/by/4.0/', 'CC BY 4.0')} · ${link('https://github.com/williambishop-research/cs2rb', t('Исследование и код CS2RB', 'CS2RB paper & code'))}</p>
 ${
   ru
     ? `<h2>Конфиденциальность</h2>
 <p>Когда вы задаёте вопрос модели на сайте, RiverScope отправляет его на свой сервер в Render. Модель работает там же. Приложение не записывает текст вопроса в журнал и не передаёт его сторонним API. В локальной версии вопросы обрабатываются на вашем компьютере. RiverScope не использует аналитические сервисы и файлы cookie для отслеживания. Хостинг обрабатывает технические данные запросов, в том числе IP-адреса. При просмотре превью в разделе «Эфиры» площадка может получить ваш IP-адрес. Ссылки открываются на сайтах площадок.</p>
 <p>В разделе <a class="source" href="#speech">«Речь с таймкодами»</a> представлены автоматические расшифровки открытых записей. Авторы и лицензии указаны у плеера. При воспроизведении браузер запрашивает аудио у media.ccc.de и его зеркал, которые могут получить ваш IP-адрес.</p>
 <p>После подтверждения возраста в <a class="source" href="#speech/wpt">архиве WPT · 18+</a> браузер запрашивает видео и обложку у Wikimedia Commons. Сервис может получить ваш IP-адрес. Автор записи «Incredibly Unbelievable Fold on the World Poker Tour» — World Poker Tour. Лицензия ${link('https://creativecommons.org/licenses/by/3.0/', 'CC BY 3.0')}. RiverScope добавил автоматическую расшифровку и перевод с правками.</p>
 <p><a class="source" href="#speech/wildsbet">Заметки WildsBet · 18+</a> составлены вручную по кадрам эфира WildsBet на YouTube. Лицензия ${link('https://support.google.com/youtube/answer/2797468', 'CC BY')}. Время отмечено в UTC. Аудио и видео не загружаются.</p>
 <p>Для <a class="source" href="#speech/live">радио NOAA</a> сервер распознаёт синтезированную речь из радиопотока ${link('https://bemidjiwx.org/youtube-livestreams.php', 'Bemidji WX')}. Аудио не архивируется. YouTube служит для проверки статуса параллельной трансляции. Браузер запрашивает текст на сервере RiverScope.</p>
 <p>Используя функции YouTube, вы принимаете ${link('https://www.youtube.com/t/terms', 'условия YouTube')}. Подробнее о защите данных читайте в политиках ${link('https://policies.google.com/privacy', 'Google')} и ${link('https://kick.com/privacy-policy', 'Kick')}.</p>
 <p>Для исправления или удаления данных ${link('https://github.com/troyanoff97/riverscope-engine/issues', 'создайте обращение на GitHub')}. Не указывайте в нём личные данные.</p>`
     : `<h2>Privacy</h2><p>When you ask the model a question on the public site, RiverScope sends it to its server on Render. The model runs on that server. The app does not log question text or forward it to third-party APIs. The local edition processes questions on your computer. RiverScope uses no tracking cookies or analytics. The site host processes technical request data such as IP addresses. Opening Streams may load thumbnails from the original provider and send your IP address to that provider. External links take you to the platform’s own site.</p>
 <p><a class="source" href="#speech">Timestamped speech</a> uses automatic transcripts of openly licensed recordings. See the player for credits and licenses. During playback the browser requests audio from media.ccc.de and its mirrors, which may receive your IP address.</p>
 <p>After age confirmation in the <a class="source" href="#speech/wpt">WPT archive · 18+</a>, your browser requests the video and poster from Wikimedia Commons, which may receive your IP address. “Incredibly Unbelievable Fold on the World Poker Tour” by World Poker Tour is licensed under ${link('https://creativecommons.org/licenses/by/3.0/', 'CC BY 3.0')}. RiverScope added automatic transcription and translation with edits.</p>
 <p><a class="source" href="#speech/wildsbet">WildsBet notes · 18+</a> are manual observations of frames from the WildsBet YouTube stream, licensed under ${link('https://support.google.com/youtube/answer/2797468', 'CC BY')}. Timestamps are in UTC. The page loads no audio or video.</p>
 <p>For <a class="source" href="#speech/live">NOAA Radio</a>, RiverScope transcribes synthetic speech from the ${link('https://bemidjiwx.org/youtube-livestreams.php', 'Bemidji WX')} radio feed. We do not archive audio. YouTube confirms the parallel broadcast status. Your browser requests text from the RiverScope server.</p>
 <p>By using the YouTube features, you agree to the ${link('https://www.youtube.com/t/terms', 'YouTube Terms of Service')}. See the ${link('https://policies.google.com/privacy', 'Google Privacy Policy')} and ${link('https://kick.com/privacy-policy', 'Kick privacy policy')}.</p>
 <p>For corrections or removal requests, ${link('https://github.com/troyanoff97/riverscope-engine/issues', 'open an issue')} without including private information.</p>`
 }</div>`;
}
// Local API responses contain short, deterministic fields. Keep IDs, names and facts intact.
function evidence(value) {
  if (!ru) return value;
  if (value === 'No matching record in the local archive.')
    return 'В локальном архиве нет подходящей записи.';
  return value
    .replace(/^([^.]+)\./, (_, v) => variantName(v) + '.')
    .replace(/(\d+) players\./g, 'Игроков $1.')
    .replace('Bets and raises:', 'Ставки и повышения —')
    .replace('Showdown: yes.', 'Было вскрытие.')
    .replace('Showdown: no.', 'Без вскрытия.')
    .replace('Board:', 'Общие карты —')
    .replace('Winner:', 'Победитель —')
    .replace('Players:', 'За столом —')
    .replace('Winning low:', 'Младшая комбинация —')
    .replace(/Pot: ([\d,]+) chips/g, (_, n) => 'Банк — ' + num(n.replaceAll(',', '')) + ' фишек')
    .replace(/(\d+)s: CT (\d+) vs T (\d+)/, '$1 с · CT $2 против T $3')
    .replace('Reason:', 'Исход —')
    .replace('bomb_exploded', 'взрыв бомбы')
    .replace('bomb_defused', 'бомба обезврежена')
    .replace('ct_killed', 'все CT выбыли')
    .replace('t_killed', 'все T выбыли')
    .replace('time_ran_out', 'время вышло')
    .replace(
      /(slots|table|poker|total): \$([\d,.]+)/g,
      (_, key, n) =>
        ({ slots: 'Слоты', table: 'Настольные игры', poker: 'Покер', total: 'Всего' })[key] +
        ' — ' +
        Number(n.replaceAll(',', '')).toLocaleString(locale, { style: 'currency', currency: 'USD' }),
    );
}
const sourceTitle = (s) =>
  ru
    ? s
        .replace('Pennsylvania', 'Пенсильвания')
        .replace(' · Match ', ' · Матч ')
        .replace(' · Round ', ' · Раунд ')
        .replace(' · Hand ', ' · Раздача №')
    : s;
function searchRows(p, c, g) {
  return [
    ...p.hands.map((h) => [
      'poker/' + h.number,
      'Poker покер ' + h.variant,
      t(`Раздача №${h.number}`, `Hand #${h.number}`) + ' · ' + variantName(h.variant),
      h.players.join(' · ') + (h.number === 85 ? t(' · Финал WSOP', ' · WSOP final') : ''),
    ]),
    ...c.examples.map((x) => [
      'cs2/' + x.id,
      'Esports киберспорт раунд round ' + x.id,
      `${x.map} · ${t('Раунд', 'Round')} ${x.round}`,
      `CS2 · 1v3 · ${x.side} · ${t('Матч', 'Match')} ${x.match}`,
    ]),
    ...g.months.map((m) => [
      'casino/' + m.month,
      'Casino казино Pennsylvania slots',
      `${t('Пенсильвания', 'Pennsylvania')} · ${m.month}`,
      t('Слоты, настольные игры и покер', 'Slots, tables & poker') +
        ' · ' +
        m.total.toLocaleString(locale, { style: 'currency', currency: 'USD' }),
    ]),
  ];
}
let rows, finalHand, request;

function hostedActions() {
  const examples = [
    t('Как Брайан Раст выиграл последнюю раздачу?', 'How did Brian Rast win the final hand?'),
    'Mirage 1v3',
    t('Выручка казино за 2024-12', 'Casino revenue for 2024-12'),
  ];
  return query.value.trim().length > 1
    ? `<div class="archive-tools"><button type="button" class="primary" id="hosted">${ico('layers',16)} ${t('Спросить Qwen', 'Ask Qwen')}</button></div>`
    : `<div class="label">${t('Спросить Qwen по архиву', 'Ask Qwen about the archive')}</div>
       <div class="ask-examples">${examples.map((q) => `<button type="button">${esc(q)}</button>`).join('')}</div>`;
}

async function askHosted() {
  const question = query.value.trim();
  if (question.length < 2) return;
  request?.abort();
  request = new AbortController();
  const { signal } = request;
  out.innerHTML = `<div class="ask-progress">${ico('clock', 16)}<span>${t(
    'Проверяем источники. Первый ответ может занять около минуты.',
    'Checking sources. The first reply can take about a minute.',
  )}</span><button type="button">${t('Отменить', 'Cancel')}</button></div>`;
  $('button', out).onclick = filter;
  try {
    const r = await fetch(origin + '/v1/ask', {
      signal: AbortSignal.any([signal, AbortSignal.timeout(85000)]),
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, domain: 'all', locale: t('ru', 'en') }),
    });
    if (!r.ok) throw Error();
    const data = await r.json();
    if (signal.aborted) return;
    const generated = ['hosted model · extractive', 'hosted model · cited'].includes(data.mode);
    const label = generated
      ? esc(data.model) + ' · ' + t('Модель выбрала записи', 'Model-selected records')
      : t('Поиск по индексу без модели', 'Index results without model selection');
    out.innerHTML = data.sources.length
      ? `<p class="label">${label} · ${num(data.elapsed_ms)} ${t('мс','ms')}</p>
         <p>${esc(data.answer).replaceAll('\n','<br>')}</p>` + data.sources.map((s, i) => {
          const route = /^#(?:poker|casino|cs2)\/[a-z0-9-]+$/.test(s.route)
            ? ` · <a class="source" href="${esc(s.route)}">${t('Открыть запись','View record')}</a>` : '';
          return `<article>${link(s.source, `[${i + 1}] ${s.provider ? attribution(s) : s.title}`)}${route}</article>`;
        }).join('')
      : `<p>${t('В подборке нет подтверждения. Попробуйте «WSOP 85» или «Mirage 1v3».',
        'No matching evidence. Try WSOP 85 or Mirage 1v3.')}</p>`;
    out.querySelectorAll('a[href^="#"]').forEach((a) => {
      a.onclick = () => {
        dialog.close();
        if (a.hash === location.hash) render();
      };
    });
  } catch {
    if (signal.aborted) return;
    out.textContent = t('Сервер занят или недоступен. Можно искать в подборке на сайте.',
      'The server is busy or unavailable. You can still search this page.');
  }
  out.insertAdjacentHTML('beforeend', `<div class="ask-examples"><button type="button">${t(
    'К результатам поиска', 'Back to search results',
  )}</button></div>`);
  $('button', out).onclick = filter;
}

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
  const keys = term.split(/\s+/);
  const list = final
    ? rows.filter((row) => row[0] === 'poker/85')
    : keys[0]
      ? /^hand #\d+$/.test(term)
        ? rows.filter((row) => row[0] === 'poker/' + Number(term.slice(6)))
        : rows.filter((row) => keys.every((k) => row.join(' ').toLowerCase().includes(k)))
      : [
          rows[0],
          rows.find((r) => r[0].startsWith('cs2/')),
          rows.find((r) => r[0].startsWith('casino/')),
        ];
  const results = list.filter(Boolean).slice(0, 20);
  out.innerHTML =
    (hostedEngine ? hostedActions() : '') +
    `<div class="label">${keys[0] ? t('Найдено ' + list.length, list.length + ' results') : t('Примеры из архива', 'Explore the archive')}</div>` +
    (final
      ? ru
        ? `<p>${esc(finalHand.winner)} выиграл банк в ${num(finalHand.pot)} фишек в разз. Лучшая младшая комбинация — ${esc(finalHand.winning_low.join(' '))}.</p>`
        : '<p>' +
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
      ? `<p class="muted">${t('В подборке совпадений нет. Попробуйте запрос «Раст», «Мираж» или «2026-11».', 'No matches in the published selection. Try Rast, Mirage or 2026-11.')}</p>`
      : '') +
    results
      .map(
        ([key, group, name, sub]) =>
          `<a class="hit" href="#${esc(key)}">${ico(key.split('/')[0])}<span><strong>${esc(name)}</strong><small>${esc(sub)}</small></span>${ico('right')}</a>`,
      )
      .join('') +
    (localEngine && term.length > 1
      ? `<div class="archive-tools"><button class="primary" id="full">${t('Поиск по полному архиву', 'Search local archive')}</button><button class="primary" id="ask">${t('Спросить локальную модель', 'Ask local model')}</button></div>`
      : '');
  if ($('#hosted')) $('#hosted').onclick = askHosted;
  out.querySelectorAll('.ask-examples button').forEach((example) => {
    example.onclick = () => {
      query.value = example.textContent;
      askHosted();
    };
  });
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
  out.textContent = t('Проверяем локальные данные…', 'Checking local sources…');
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
      out.innerHTML = `<p class="label">${esc(t({ 'local model · extractive': 'Локальная модель · Факты из архива', 'retrieved record': 'Запись из архива', 'no evidence': 'Нет данных' }[data.mode] || data.mode, data.mode))}</p><p>${esc(data.sources[0]?.provider ? data.answer : evidence(data.answer)).replaceAll('\n', '<br>')}</p>${data.sources.map((s,i) => `<p>${link(s.source, s.provider ? `[${i + 1}] ${attribution(s)}` : sourceTitle(s.title))}</p>`).join('')}`;
      return;
    }
    out.innerHTML =
      `<p class="label">${t('Локальный архив', 'Local archive')}</p>` +
      (data
        .map((s) => {
          if (s.provider) return `<article><p><strong>${esc(s.title)}</strong><br>${esc(s.text)}</p><p>${link(s.source, attribution(s))}</p></article>`;
          const replay = /^[a-z]+-\d+(?:-at-\d+-\d+)?$/i.test(s.id)
            ? ` · <a class="source" target="_blank" rel="noopener" href="api/hands/${encodeURIComponent(s.id)}">${t('Раздача в JSON', 'Replay JSON')} ↗</a>`
            : '';
          return `<article><p><strong>${esc(sourceTitle(s.title))}</strong><br>${esc(evidence(s.text))}</p><p>${link(s.source, t('Источник', 'Source'))}${replay}</p></article>`;
        })
        .join('') || '<p>' + evidence('No matching record in the local archive.') + '</p>');
  } catch {
    if (!signal.aborted)
      out.textContent = t(
        'Локальный сервер недоступен. Запустите FastAPI и повторите запрос.',
        'Local API unavailable. Start the engine with FastAPI and retry.',
      );
  }
}
dialog.onclose = () => request?.abort();
async function finder() {
  dialog.showModal();
  query.value = '';
  query.focus();
  out.textContent = t('Загружаем…', 'Loading…');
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
