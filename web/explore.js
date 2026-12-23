import { $, main, esc, num, btn, ico, title, share, controls, timeline, link } from './base.js';
import { ru, locale, t } from './i18n.js';

const metrics = (arr) =>
  `<div class="metrics panel">${arr.map(([key, value]) => `<div><span class="label">${esc(key)}</span><strong>${esc(value)}</strong></div>`).join('')}</div>`;
const decimal = (n, digits) =>
  n.toLocaleString(locale, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
const seconds = (n) => decimal(n, 1) + t(' с', ' s');
const dateFormat = new Intl.DateTimeFormat(locale, {
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
});
function month(m) {
  const label = dateFormat.format(new Date(m + '-01T12:00Z'));
  return label[0].toUpperCase() + label.slice(1);
}
function chooser(id, label, list, value) {
  return `<label class="select"><select aria-label="${esc(label)}" id="${id}">${list.map(([v, text]) => `<option value="${esc(v)}" ${v === value ? 'selected' : ''}>${esc(text)}</option>`).join('')}</select>${ico('down', 15)}</label>`;
}
const shareButton = () => btn('share', t('Скопировать ссылку', 'Copy link'), 'link');

export function cs2(data, id) {
  const x = data.examples.find((k) => k.id === id) || data.examples[0];
  const reasons = {
    bomb_exploded: t('Взрыв бомбы', 'Bomb exploded'),
    bomb_defused: t('Бомба обезврежена', 'Bomb defused'),
    t_killed: t('Все T выбыли', 'T eliminated'),
    ct_killed: t('Все CT выбыли', 'CT eliminated'),
    time_ran_out: t('Время вышло', 'Time expired'),
  };
  const controlsMap = chooser(
    'map',
    t('Карта', 'Map'),
    data.maps.filter((m) => data.examples.some((k) => k.map === m.name)).map((m) => [m.name, m.name]),
    x.map,
  );
  const controlsRound = chooser(
    'round',
    t('Матч и раунд', 'Match and round'),
    data.examples
      .filter((k) => k.map === x.map)
      .map((r) => [r.id, `${t('№', '#')}${r.match} · ${t('Р', 'R')}${r.round}`]),
    x.id,
  );
  main.innerHTML =
    title(
      t('Клатчи 1 в 3', 'Clutch explorer'),
      t(
        'Counter-Strike 2  /  Раунды, выигранные в одиночку против троих',
        'Counter-Strike 2  /  Winning rounds from a 1v3 position',
      ),
      controlsMap + controlsRound + shareButton(),
    ) +
    `<div class="split"><section class="panel"><div class="maparea"><div class="label">${esc(x.map)} · ${t('Раунд', 'Round')} ${num(x.round)}</div><div id="radar" role="img"></div><div id="score"></div></div>${controls()}</section>
 <section class="panel"><div class="box-title"><h2>${t('Детали раунда', 'Round details')}</h2>${ico('cs2')}</div>
 <div class="detail">
 <p>${t('Победитель', 'Winning side')} <b>${esc(x.side)}</b></p>
 <p>${t('Исход', 'Win condition')} <b>${esc(reasons[x.reason] || t('Неизвестно', 'Unknown'))}</b></p>
 <p>${t('Интервал снимков', 'Sample interval')} <b>${t('≈5 с', '~5 seconds')}</b></p>
 <p>${t('Точка установки', 'Bomb site')} <b id="bomb"></b></p></div>
 <div class="box-title"><h2>${t('Победы 1 в 3 по картам', '1v3 wins by map')}</h2></div><div class="bars">${data.maps.map((m) => `<a href="#cs2/${esc(data.examples.find((k) => k.map === m.name)?.id)}"><span>${esc(m.name)}</span><i style="--w:${(100 * m.clutches) / Math.max(...data.maps.map((k) => k.clutches))}%"></i><b>${num(m.clutches)}</b></a>`).join('')}</div></section></div>
 <p class="note">${t('На радаре показаны относительные позиции игроков в момент снимка. Синие круги обозначают CT, оранжевые ромбы — T. Цифры показывают запас здоровья. Имена игроков в данных отсутствуют.', 'The radar shows relative positions at each sample. Blue circles represent CT, amber diamonds represent T. Numbers are health points. Player identities are unavailable.')} ${link(data.url, t('Данные CS2RB', 'CS2RB dataset'))}</p>
 ${metrics([
   [t('Снимки', 'Snapshots'), num(data.states)],
   [t('Раунды', 'Rounds'), num(data.rounds)],
   [t('Матчи', 'Matches'), num(data.matches)],
   [t('Победы 1 в 3', '1v3 wins'), num(data.clutches)],
 ])}`;
  $('#map').onchange = (e) =>
    (location.hash = 'cs2/' + data.examples.find((k) => k.map === e.target.value).id);
  $('#round').onchange = (e) => (location.hash = 'cs2/' + e.target.value);
  share();
  const ctrl = timeline(x.frames.length, x.start, (i) => {
    const frame = x.frames[i];
    const marker = (pos, cls, label) =>
      `<span class="${cls}" style="left:${pos[0]}%;top:${pos[1]}%">${esc(label)}</span>`;
    const teams = ['ct', 't'];
    const elapsed = num(frame.s) + t(' с', 's');
    const health = teams.map(
      (team) => team.toUpperCase() + ' ' + (frame[team].map((pos) => num(pos[2])).join(', ') || '0'),
    );
    $('#radar').setAttribute(
      'aria-label',
      t('Здоровье игроков', 'Player health') + ' · ' + health.join(' · '),
    );
    $('#radar').innerHTML =
      Object.entries(x.sites)
        .map(([site, pos]) => marker(pos, 'site', site))
        .join('') +
      teams.map((team) => frame[team].map((pos) => marker(pos, team, num(pos[2]))).join('')).join('');
    $('#score').innerHTML =
      `<b>CT · ${num(frame.ct.length)}</b><strong>${elapsed}</strong><b>T · ${num(frame.t.length)}</b>`;
    $('#bomb').textContent = frame.bomb || '—';
  });
  return ctrl.stop;
}

export function casino(data, id) {
  const m = data.months.find((r) => r.month === id) || data.months[0];
  const types = [
    ['slots', t('Слоты', 'Slots')],
    ['table', t('Настольные игры', 'Table games')],
    ['poker', t('Покер', 'Poker')],
  ];
  const usd = new Intl.NumberFormat(locale, { style: 'currency', currency: 'USD' }).format;
  const percent = new Intl.NumberFormat(locale, { style: 'percent', minimumFractionDigits: 2 }).format;
  const monthly = chooser(
    'month',
    t('Отчётный месяц', 'Reporting month'),
    data.months.map((x) => [x.month, month(x.month)]),
    m.month,
  );
  main.innerHTML =
    title(
      t('Отчёты казино', 'Casino reports'),
      t(
        'Пенсильвания  /  Доход онлайн-казино по месяцам',
        'Pennsylvania  /  Monthly interactive gaming revenue',
      ),
      monthly + shareButton(),
    ) +
    metrics([
      [t('Общий доход', 'Total revenue'), usd(m.total)],
      ...types.map(([k, label]) => [label, usd(m[k])]),
    ]) +
    `<div class="split"><section class="panel"><div class="box-title"><h2>${t('Доход по месяцам', 'Monthly revenue')}</h2>${chooser('type', t('Категория игр', 'Game category'), [['total', t('Все игры', 'All games')], ...types], 'total')}</div>
 <div class="plot"><div id="hover"></div><div id="columns"></div><div class="axis"><span>${month(data.months.at(-1).month)}</span><span>${month(data.months[0].month)}</span></div></div></section>
 <section class="panel"><div class="box-title"><h2>${month(m.month)}</h2>${ico('casino')}</div>
 <div class="detail">${types.map(([k, n]) => `<p>${n}<b>${percent(m[k] / m.total)}</b></p>`).join('')}
 <p>${t('Сверка с PDF', 'PDF cross-check')} <b>${m.verified ? t('Совпадает', 'Verified') : t('Есть расхождения', 'Review')}</b></p>
 <p>${link(m.pdf, t('Открыть PDF', 'View PDF'))} ${link(m.xlsx, t('Скачать XLSX', 'Download XLSX'))}</p></div></section></div>
 <p class="note">${t('Валовой доход в долларах США. Значения из XLSX показаны до цента. Для сверки с PDF суммы округлены до целых долларов.', 'Gross revenue in USD. Spreadsheet values are shown to the cent. The PDF checks use whole dollars.')} ${link(m.page, t('Комиссия по контролю за азартными играми Пенсильвании', 'Pennsylvania Gaming Control Board'))}</p>`;
  share();
  $('#month').onchange = (e) => (location.hash = 'casino/' + e.target.value);
  const graph = () => {
    const type = $('#type').value,
      rows = data.months.toReversed(),
      max = Math.max(...rows.map((x) => x[type]));
    const display = (x) => ($('#hover').textContent = month(x.month) + '   ·   ' + usd(x[type]));
    display(m);
    $('#columns').innerHTML = rows
      .map(
        (x) =>
          `<a href="#casino/${x.month}" aria-label="${month(x.month)} ${usd(x[type])}" style="--h:${Math.max(1, (x[type] / max) * 100)}%" class="${m === x ? 'chosen' : ''}"></a>`,
      )
      .join('');
    [...$('#columns').children].forEach((a, i) => {
      a.onmouseenter = a.onfocus = () => display(rows[i]);
      a.onmouseleave = a.onblur = () => display(m);
      a.onclick = () => {
        sessionStorage.setItem('metric', type);
      };
    });
  };
  $('#type').onchange = graph;
  const last = sessionStorage.getItem('metric');
  if (last) {
    $('#type').value = last;
    sessionStorage.removeItem('metric');
  }
  graph();
}

export function pipeline([p, c, m, l, media]) {
  const rows = [
    [t('Покер · PHH', 'Poker · PHH'), p.stats, t('раздачи', 'records'), t('записей/с', 'records/s')],
    ['CS2 · Parquet', c.stats, t('снимки', 'snapshots'), t('снимков/с', 'snapshots/s')],
    ['PGCB · XLSX & PDF', m.stats, t('месяцы', 'months')],
    [t('Открытые медиа', 'Open media'), media.stats, t('файлы', 'files')],
  ];
  const completed = new Intl.DateTimeFormat(locale, {
    dateStyle: 'short',
    timeStyle: 'short',
    timeZone: 'UTC',
    hourCycle: 'h23',
  }).format;
  const size = (bytes) =>
    bytes >= 1e9
      ? decimal(bytes / 1e9, 2) + t(' ГБ', ' GB')
      : decimal(bytes / 1e6, 2) + t(' МБ', ' MB');
  const headers = ru
    ? ['Источник', 'Прочитано', 'Уникальные ключи', 'Повторы', 'Отклонено', 'Время', 'Завершено']
    : ['Source', 'Read', 'Unique keys', 'Repeated keys', 'Rejected', 'Time', 'Completed'];
  const f = l.recovery;
  const events = [
    t(
      `Обрыв связи после загрузки ${num(f.resumed_bytes)} байт`,
      `Connection dropped after ${num(f.resumed_bytes)} bytes`,
    ),
    t('HTTP 429 · Пауза перед повтором', 'HTTP 429 · Delayed retry'),
    t(
      `Попытка №${num(f.attempts)} · Смещение в байтах — ${num(f.resumed_bytes)}`,
      `Attempt ${num(f.attempts)} · Resumed at offset ${num(f.resumed_bytes)}`,
    ),
    `${num(f.bytes)} ${t('байт', 'bytes')} · SHA-256 ${f.sha256_verified ? t('совпал', 'matched') : t('не совпал', 'mismatch')}`,
  ];
  main.innerHTML =
    title(
      t('Сбор данных', 'Pipeline'),
      t(
        'Результаты импорта и тестов с имитацией сбоев. Время указано по UTC.',
        'Recorded imports and controlled failure tests. All timestamps are UTC.',
      ),
      link(
        'https://github.com/troyanoff97/riverscope-collector',
        t('Сборщик на GitHub', 'Collector on GitHub'),
      ),
    ) +
    `<div class="panel counts"><div class="box-title"><h2>${t('Журнал импорта', 'Import ledger')}</h2>${ico('layers')}</div><div class="scroll"><table><thead><tr>${headers.map((h) => `<th scope="col">${h}</th>`).join('')}</tr></thead>
 <tbody>${rows
   .map(
     ([
       name,
       s,
       unit,
       rate,
     ]) => `<tr><th scope="row">${esc(name)}<small>${size(s.bytes)} · ${unit}</small></th>
 ${['rows', 'unique', 'duplicates', 'rejected'].map((k) => `<td>${num(s[k])}</td>`).join('')}
 <td>${seconds(s.seconds)}${rate && s.seconds > 0 ? `<small>${num(Math.round(s.rows / s.seconds))} ${rate}</small>` : ''}</td>
 <td>${completed(new Date(s.processed_at))}</td></tr>`,
   )
   .join('')}</tbody></table></div></div>
 <p class="note">${t('Скорость обработки архивов рассчитана без времени на скачивание. Если источник повторно использует номер раздачи, индекс сохраняет все записи.', 'Import rates exclude network transfers. The poker index keeps additional records when a source reuses the same hand ID.')}
 ${t(`В открытой подборке можно посмотреть покерные раздачи (${num(p.hands.length)}) и раунды CS2 (${num(c.examples.length)}).`, `The public replay selection contains ${num(p.hands.length)} poker hands and ${num(c.examples.length)} esports rounds.`)}
 <a class="source" href="#sources">${t('Об источниках', 'Source notes')} ↗</a></p>
 <div class="section-head"><h2>${t('Сборщик на Go · Нагрузочный тест', 'Go collector · Load test')}</h2>${link('https://github.com/troyanoff97/riverscope-collector/blob/main/reports/loopback.json', t('Отчёт в JSON', 'Raw report'))}</div>
 ${metrics([
   [t('Запросов/с', 'Requests / sec'), num(Math.round(l.achieved_rps))],
   [t('Задержка p95', 'p95 latency'), decimal(l.p95_ms, 3) + t(' мс', ' ms')],
   [t('Запросы', 'Requests'), num(l.requests)],
   [t('Ошибки', 'Errors'), num(l.errors)],
 ])}
 <div class="split"><section class="panel"><div class="box-title"><h2>${t('Обрыв загрузки', 'Interrupted download')}</h2><button class="primary" id="simulate">${ico('play', 15)} ${t('Повтор теста', 'Replay test')}</button></div>
 <ol class="events">${events.map((s) => `<li>${esc(s)}</li>`).join('')}</ol></section>
 <section class="panel"><div class="box-title"><h2>${t('Условия теста', 'Test conditions')}</h2></div><div class="detail">
 <p>${t('Трафик', 'Traffic')}<b>${t('Локальный HTTP', 'Local HTTP only')}</b></p>
 <p>${t('В ответе', 'Response')}<b>${num(l.records_per_response)} ${t('тестовых записей', 'synthetic entries')}</b></p>
 <p>${t('Длительность', 'Duration')}<b>${seconds(l.duration_s)}</b></p>
 <p>${t('Воркеры', 'Workers')}<b>${num(l.workers)} · ${esc(l.go)}</b></p></div></section></div>
 <p class="note">${t('В нагрузочном тесте локальный сервер имитировал ответы Kick. Восстановление загрузки проверяли отдельно. Кнопка воспроизводит ход этой проверки.', 'The load test used a simulated Kick response on localhost. The recovery test was run separately and is replayed here in sequence.')}</p>`;
  let ticking;
  $('#simulate').onclick = () => {
    clearInterval(ticking);
    let i = 0;
    const steps = [...document.querySelectorAll('.events li')];
    steps.forEach((el) => el.classList.add('pending'));
    const reveal = () => {
      steps[i++].classList.remove('pending');
      if (i === steps.length) clearInterval(ticking);
    };
    reveal();
    ticking = setInterval(reveal, (1000 * f.duration_s) / (steps.length - 1));
  };
  return () => clearInterval(ticking);
}
