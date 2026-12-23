import { $, main, esc, num, btn, ico, title, share, controls, timeline, link } from './base.js';
const short = (n) =>
  new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 }).format(n);
const metrics = (arr) =>
  `<div class="metrics panel">${arr.map(([key, value]) => `<div><span class="label">${esc(key)}</span><strong>${esc(value)}</strong></div>`).join('')}</div>`;
const month = (m) =>
  new Date(m + '-01T12:00Z').toLocaleDateString('en-US', {
    month: 'short',
    year: 'numeric',
    timeZone: 'UTC',
  });
function chooser(id, label, list, value) {
  return `<label class="select"><select aria-label="${label}" id="${id}">${list.map(([v, t]) => `<option value="${esc(v)}" ${v === value ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>${ico('down', 15)}</label>`;
}
export function cs2(data, id) {
  const x = data.examples.find((k) => k.id === id) || data.examples[0];
  const controlsMap = chooser(
    'map',
    'Map',
    data.maps.filter((m) => data.examples.some((k) => k.map === m.name)).map((m) => [m.name, m.name]),
    x.map,
  );
  const controlsRound = chooser(
    'round',
    'Round',
    data.examples.filter((k) => k.map === x.map).map((r) => [r.id, `#${r.match} · R${r.round}`]),
    x.id,
  );
  main.innerHTML =
    title(
      'Clutch explorer',
      'Counter-Strike 2  /  Winning rounds from a 1v3 position',
      controlsMap + controlsRound + btn('share', 'Copy link', 'link'),
    ) +
    `<div class="split"><section class="panel"><div class="maparea"><div class="label">${esc(x.map)} · Round ${x.round}</div><div id="radar"></div><div id="score"></div></div>${controls()}</section>
 <section class="panel"><div class="box-title"><h2>Round details</h2>${ico('cs2')}</div><div class="detail"><p>Winning side <b>${x.side}</b></p><p>Win condition <b>${esc(x.reason.replaceAll('_', ' '))}</b></p><p>Sample interval <b>~5 seconds</b></p><p>Bomb site <b id="bomb"></b></p></div>
 <div class="box-title"><h2>1v3 wins by map</h2></div><div class="bars">${data.maps.map((m) => `<a href="#cs2/${data.examples.find((k) => k.map === m.name)?.id}"><span>${esc(m.name)}</span><i style="--w:${(100 * m.clutches) / Math.max(...data.maps.map((k) => k.clutches))}%"></i><b>${num(m.clutches)}</b></a>`).join('')}</div></section></div>
 <p class="note">Relative positions from sampled frames. Blue circles represent CT, amber diamonds represent T. Numbers are health points. No player identifiers. ${link(data.url, 'CS2RB dataset')}</p>
 ${metrics([
   ['Snapshots', num(data.states)],
   ['Rounds', num(data.rounds)],
   ['Matches', num(data.matches)],
   ['1v3 wins', num(data.clutches)],
 ])}`;
  $('#map').onchange = (e) =>
    (location.hash = 'cs2/' + data.examples.find((k) => k.map === e.target.value).id);
  $('#round').onchange = (e) => (location.hash = 'cs2/' + e.target.value);
  share();
  const ctrl = timeline(x.frames.length, x.start, (i) => {
    const frame = x.frames[i];
    const marker = (pos, cls, label) =>
      `<span class="${cls}" style="left:${pos[0]}%;top:${pos[1]}%">${esc(label)}</span>`;
    $('#radar').innerHTML =
      Object.entries(x.sites)
        .map(([site, pos]) => marker(pos, 'site', site))
        .join('') +
      ['ct', 't'].map((team) => frame[team].map((pos) => marker(pos, team, pos[2])).join('')).join('');
    $('#score').innerHTML =
      `<b>CT · ${frame.ct.length}</b><strong>${frame.s}s</strong><b>T · ${frame.t.length}</b>`;
    $('#bomb').textContent = frame.bomb || '—';
  });
  return ctrl.stop;
}
export function casino(data, id) {
  const m = data.months.find((r) => r.month === id) || data.months[0];
  const types = [
    ['slots', 'Slots'],
    ['table', 'Table games'],
    ['poker', 'Poker'],
  ];
  const usd = (n) => n.toLocaleString('en-US', { style: 'currency', currency: 'USD' });
  const monthly = chooser(
    'month',
    'Reporting month',
    data.months.map((x) => [x.month, month(x.month)]),
    m.month,
  );
  main.innerHTML =
    title(
      'Casino reports',
      'Pennsylvania  /  Monthly interactive gaming revenue',
      monthly + btn('share', 'Copy link', 'link'),
    ) +
    metrics([['Total revenue', usd(m.total)], ...types.map(([k, t]) => [t, usd(m[k])])]) +
    `<div class="split"><section class="panel"><div class="box-title"><h2>Monthly revenue</h2>${chooser('type', 'Metric', [['total', 'All games'], ...types], 'total')}</div>
 <div class="plot"><div id="hover"></div><div id="columns"></div><div class="axis"><span>${month(data.months.at(-1).month)}</span><span>${month(data.months[0].month)}</span></div></div></section>
 <section class="panel"><div class="box-title"><h2>${month(m.month)}</h2>${ico('casino')}</div><div class="detail">${types.map(([k, n]) => `<p>${n}<b>${((100 * m[k]) / m.total).toFixed(2)}%</b></p>`).join('')}<p>PDF cross-check <b>${m.verified ? 'Verified' : 'Review'}</b></p><p>${link(m.pdf, 'View PDF')} ${link(m.xlsx, 'Download XLSX')}</p></div></section></div>
 <p class="note">Gross revenue in USD. Spreadsheet values are shown to the cent. The PDF checks use whole dollars. ${link(m.page, 'Pennsylvania Gaming Control Board')}</p>`;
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
    ['Poker · PHH', p.stats, 'records'],
    ['CS2 · Parquet', c.stats, 'snapshots'],
    ['PGCB · XLSX & PDF', m.stats, 'months'],
    ['Open media', media.stats, 'files'],
  ];
  const f = l.recovery;
  main.innerHTML =
    title(
      'Pipeline',
      'Recorded imports and controlled failure tests. All timestamps are UTC.',
      link('https://github.com/troyanoff97/riverscope-collector', 'Collector on GitHub'),
    ) +
    `<div class="panel counts"><div class="box-title"><h2>Import ledger</h2>${ico('layers')}</div><div class="scroll"><table><thead><tr><th>Source</th><th>Read</th><th>Unique keys</th><th>Repeated keys</th><th>Rejected</th><th>Time</th><th>Completed</th></tr></thead>
 <tbody>${rows.map(([name, s, unit]) => `<tr><th scope="row">${name}<small>${short(s.bytes)} bytes · ${unit}</small></th>${['rows', 'unique', 'duplicates', 'rejected'].map((k) => `<td>${num(s[k])}</td>`).join('')}<td>${Number(s.seconds).toFixed(1)}s</td><td>${esc(s.processed_at.slice(0, 16).replace('T', ' '))}</td></tr>`).join('')}</tbody></table></div></div>
 <p class="note">Local processing time excludes network transfers. The poker index keeps additional records when a source reuses the same hand ID. The public replay selection contains ${p.hands.length} poker hands and ${c.examples.length} esports rounds. <a class="source" href="#sources">Source notes ↗</a></p>
 <div class="section-head"><h2>Go collector · Load test</h2>${link('https://github.com/troyanoff97/riverscope-collector/blob/main/reports/loopback.json', 'Raw report')}</div>
 ${metrics([
   ['Requests / sec', num(Math.round(l.achieved_rps))],
   ['p95 latency', l.p95_ms.toFixed(3) + ' ms'],
   ['Requests', num(l.requests)],
   ['Errors', l.errors],
 ])}
 <div class="split"><section class="panel"><div class="box-title"><h2>Interrupted download</h2><button class="primary" id="simulate">${ico('play', 15)} Replay test</button></div>
 <ol class="events">${[`Connection dropped after ${num(f.resumed_bytes)} bytes`, 'HTTP 429 · Delayed retry', `Attempt ${f.attempts} · Resumed at offset ${num(f.resumed_bytes)}`, `${num(f.bytes)} bytes · SHA-256 ${f.sha256_verified ? 'matched' : 'mismatch'}`].map((s) => `<li>${s}</li>`).join('')}</ol></section>
 <section class="panel"><div class="box-title"><h2>Test conditions</h2></div><div class="detail"><p>Traffic<b>Local HTTP only</b></p><p>Response<b>${l.records_per_response} synthetic entries</b></p><p>Duration<b>${l.duration_s.toFixed(1)} s</b></p><p>Workers<b>${l.workers} · ${esc(l.go)}</b></p></div></section></div>
 <p class="note">The load test used a simulated Kick response on localhost. The recovery test was run separately and is replayed here in sequence.</p>`;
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
