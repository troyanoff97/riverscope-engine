import { $, main, esc, num, btn, ico, title, share, controls, timeline, link } from './base.js';

const audio = [new Audio('assets/card-place-2.ogg'), new Audio('assets/chips-collide-2.ogg')];
let sound = false;
const suits = { d: '♦', h: '♥', c: '♣', s: '♠' };
function cards(hand) {
  return hand
    .map((c, i) => {
      const face = suits[c[1]];
      const tilt = (i - (hand.length - 1) / 2) * Math.min(5, 19 / hand.length);
      return `<span style="--tilt:${tilt}deg;--lift:${Math.abs(tilt) * 0.4}px" class="card ${face ? '' : 'hidden-card'} ${'hd'.includes(c[1]) ? 'red' : ''}">${face ? `<b>${esc(c[0] === 'T' ? '10' : c[0])}</b><i>${face}</i><em>${face}</em>` : '<span class="sr">Hidden</span>'}</span>`;
    })
    .join('');
}
const chips =
  '<div class="chips" aria-hidden="true">' +
  [3, 6, 4]
    .map(
      (n, i) =>
        `<span class="pile color${i}">${Array.from({ length: n }, (_, j) => `<i style="bottom:${j * 3}px"></i>`).join('')}</span>`,
    )
    .join('') +
  '</div>';
function person(name, i, step, win) {
  const total = step.cards[i].length;
  return `<div class="seat seat${i} ${step.actor === i ? 'active' : ''} ${win ? 'won' : ''}">
 <div class="holding count${total}">${cards(step.cards[i])}</div>
 <div class="plate"><b class="avatar">${
   win
     ? ico('trophy')
     : esc(
         name
           .split(' ')
           .map((t) => t[0])
           .join(''),
       )
 }</b><div><strong>${esc(name)}</strong><span>${num(step.stacks[i])} ${win ? '· WIN' : ''}</span></div></div></div>`;
}
function field(hand, step, last) {
  return (
    `<div class="center-pot">${step.board.length ? `<div class="holding board">${cards(step.board)}</div>` : chips}<div class="pot"><small>Pot</small>${num(step.pot)}</div></div>` +
    hand.players.map((name, i) => person(name, i, step, last && hand.winner?.includes(name))).join('')
  );
}
const stepLabel = (step, h) => {
  const name = h.players[step.actor];
  if (!name) return esc(step.action);
  const text = step.action.replace(name, '').trim();
  return `<strong>${esc(name)}</strong> ${esc(text === 'Deal to' ? 'is dealt in' : text)}`;
};
function logRows(h) {
  return h.steps
    .map(
      (
        s,
        i,
      ) => `${s.street !== h.steps[i - 1]?.street ? `<div class="street">${esc(s.street)}</div>` : ''}
 <button data-step="${i}"><span>${String(i + 1).padStart(2, '0')}</span><span>${stepLabel(s, h)}</span></button>`,
    )
    .join('');
}
function handLibrary(hands, h) {
  let page = 0;
  const filter = $('#variant'),
    input = $('#filter');
  function show() {
    const list = hands.filter(
      (x) =>
        (!filter.value || x.variant === filter.value) &&
        [x.id, x.number, ...x.players, x.variant]
          .join(' ')
          .toLowerCase()
          .includes(input.value.toLowerCase().trim().replace(/^#/, '')),
    );
    const count = Math.max(1, Math.ceil(list.length / 8));
    page = Math.min(page, count - 1);
    $('#rows').innerHTML =
      list
        .slice(page * 8, page * 8 + 8)
        .map(
          (x) =>
            `<a href="#poker/${x.number}" class="hand-row ${x.id === h.id ? 'selected' : ''}"><b>#${x.number}</b><span>${esc(x.variant)}</span><span class="lineup">${esc(x.players.map((p) => p.split(' ').at(-1)).join(' · '))}</span><span>${num(x.pot)}</span>${ico('right', 16)}</a>`,
        )
        .join('') || '<p class="empty">No hands match these filters.</p>';
    $('#pages').textContent = `${list.length} hands · Page ${page + 1} of ${count}`;
    $('#back').disabled = !page;
    $('#forward').disabled = page >= count - 1;
  }
  input.oninput = filter.onchange = () => {
    page = 0;
    show();
  };
  $('#back').onclick = () => {
    page--;
    show();
  };
  $('#forward').onclick = () => {
    page++;
    show();
  };
  show();
}
function focusMode(enabled) {
  $('#theatre')?.classList.toggle('expanded', enabled);
  document.body.classList.toggle('focus-mode', enabled);
  if ($('#expand')) {
    $('#expand').innerHTML = ico(enabled ? 'close' : 'expand');
    $('#expand').setAttribute('aria-label', enabled ? 'Exit focus mode' : 'Focus mode');
  }
}
export function poker(data, id) {
  const { hands } = data;
  const h = hands.find((x) => x.number === Number(id)) || hands[0];
  main.innerHTML =
    title(
      'Poker replay',
      'WSOP 2023  /  $50,000 Poker Players Championship',
      `<label class="select"><span class="sr">Choose hand</span>${ico('layers')}<select id="hand">${hands.map((x) => `<option value="${x.number}" ${x.id === h.id ? 'selected' : ''}>Hand #${x.number}</option>`).join('')}</select>${ico('down', 15)}</label>${btn('share', 'Copy hand link', 'link')}`,
    ) +
    `<div class="split"><section id="theatre" class="panel theatre" aria-label="Hand replay">
 <div class="arena"><div class="stage-info"><span><i></i>${esc(h.variant)}</span><time>${esc(h.date)}</time></div>${btn('expand', 'Focus mode', 'expand')}
 <div class="felt"></div><div class="seats n${h.players.length}" id="table"></div>
 <div id="stage" class="stage"></div></div>
 ${controls(btn('sound', 'Toggle sound', sound ? 'sound' : 'mute'))}</section>
 <section class="panel history"><div class="box-title"><h2>${ico('clock')} Action log</h2><span id="street-label"></span></div>
 <div id="log">${logRows(h)}</div></section></div>
 <div class="section-head"><h2>Hand history <small>${hands.length}</small></h2><div class="actions"><label class="filter">${ico('search', 16)}<input id="filter" placeholder="Player or hand #" aria-label="Filter by player or hand number"></label>
 <label class="select"><select id="variant" aria-label="Filter by game"><option value="">All games</option>${[...new Set(hands.map((x) => x.variant))].map((v) => `<option>${esc(v)}</option>`).join('')}</select>${ico('down', 14)}</label></div></div>
 <div class="panel archive"><div class="hand-row legend"><span>Hand</span><span>Game</span><span class="lineup">Players</span><span>Final pot</span></div><div id="rows"></div>
 <div class="pager"><span id="pages"></span>${btn('back', 'Previous page', 'left')}${btn('forward', 'Next page', 'right')}</div></div>
 <p class="note">83 televised hands · Event #43, final table. Chip counts are tournament units. Cards follow the source record. ${link(data.source, 'Juho Kim / PHH')}</p>`;
  $('h1').insertAdjacentHTML(
    'beforeend',
    '<a class="volume" href="#pipeline" title="Full import ledger">' +
      ico('pipeline', 15) +
      ' ' +
      new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 }).format(
        data.stats.unique,
      ) +
      ' indexed</a>',
  );
  $('#hand').onchange = (e) => (location.hash = 'poker/' + e.target.value);
  $('#sound').onclick = () => {
    sound = !sound;
    $('#sound').innerHTML = ico(sound ? 'sound' : 'mute');
    $('#sound').setAttribute('aria-pressed', String(sound));
    if (sound) audio[0].play().catch(() => {});
  };
  $('#expand').onclick = () => focusMode(!$('#theatre').classList.contains('expanded'));
  const leave = (e) => {
    if (e.key === 'Escape') focusMode(false);
  };
  document.addEventListener('keydown', leave);
  share();
  handLibrary(hands, h);
  let before = -1;
  const rows = [...document.querySelectorAll('#log button')];
  const ctrl = timeline(h.steps.length, h.number === 85 ? 9 : Math.floor(h.steps.length / 2), (i) => {
    const s = h.steps[i];
    $('#table').innerHTML = field(h, s, i === h.steps.length - 1);
    $('#stage').innerHTML = `<span>${esc(s.street)}</span><b>${esc(s.action)}</b>`;
    $('#street-label').textContent = s.street;
    rows.forEach((row, n) => {
      row.classList.toggle('future', n > i);
      row.setAttribute('aria-current', String(i === n));
    });
    const log = $('#log');
    log.scrollTop = rows[i].offsetTop - log.clientHeight / 2 + 22;
    if (sound && before >= 0 && i > before) {
      const a = audio[Number(!s.action.startsWith('Deal'))];
      a.currentTime = 0;
      a.play().catch(() => {});
    }
    before = i;
  });
  rows.forEach((row, i) => (row.onclick = () => ctrl.jump(i)));
  return () => {
    ctrl.stop();
    focusMode(false);
    document.removeEventListener('keydown', leave);
  };
}
