import { $, main, esc, num, btn, ico, title, share, controls, timeline, link } from './base.js';
import { ru, locale, t } from './i18n.js';

const audio = [new Audio('assets/card-place-2.ogg'), new Audio('assets/chips-collide-2.ogg')];
let sound = false;
const variants = {
  Razz: 'Разз',
  'Seven-card stud': 'Семикарточный стад',
  'Stud Hi-Lo': 'Стад хай-лоу',
  'Omaha Hi-Lo': 'Омаха хай-лоу',
  'Pot-limit Omaha': 'Пот-лимитная омаха',
  'No-limit Texas Hold’em': 'Безлимитный холдем',
  'Limit Texas Hold’em': 'Лимитный холдем',
  '2-7 triple draw': '2-7 трипл-дро',
  '2-7 single draw': '2-7 сингл-дро',
};
export const variantName = (variant) => t(variants[variant] ?? variant, variant);
const streets = {
  Preflop: 'Префлоп',
  Flop: 'Флоп',
  Turn: 'Тёрн',
  River: 'Ривер',
  Showdown: 'Вскрытие',
  'Third street': '3-я улица',
  'Fourth street': '4-я улица',
  'Fifth street': '5-я улица',
  'Sixth street': '6-я улица',
  'Seventh street': '7-я улица',
  'Before draw': 'До обмена',
  'First draw': '1-й обмен',
  'Second draw': '2-й обмен',
  'Third draw': '3-й обмен',
};
const suits = { d: '♦', h: '♥', c: '♣', s: '♠' };
const ranks = {
  A: t('Туз', 'Ace'),
  K: t('Король', 'King'),
  Q: t('Дама', 'Queen'),
  J: t('Валет', 'Jack'),
  T: '10',
};
const suitNames = {
  d: t('бубен', 'of diamonds'),
  h: t('червей', 'of hearts'),
  c: t('треф', 'of clubs'),
  s: t('пик', 'of spades'),
};
const rank = (c) => (c[0] === 'T' ? '10' : c[0]);
function cards(hand) {
  return hand
    .map((c, i) => {
      const face = suits[c[1]];
      const tilt = (i - (hand.length - 1) / 2) * Math.min(5, 19 / hand.length);
      const label = face
        ? `${ranks[c[0]] ?? c[0]} ${suitNames[c[1]]}`
        : t('Карта закрыта', 'Hidden card');
      return `<span role="img" aria-label="${esc(label)}" style="--tilt:${tilt}deg;--lift:${Math.abs(tilt) * 0.4}px" class="card ${face ? '' : 'hidden-card'} ${'hd'.includes(c[1]) ? 'red' : ''}">${face ? `<b>${esc(rank(c))}</b><i>${face}</i><em>${face}</em>` : ''}</span>`;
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
 }</b><div><strong>${esc(name)}</strong><span>${num(step.stacks[i])} ${win ? t('· Победа', '· WIN') : ''}</span></div></div></div>`;
}
function field(hand, step, last) {
  return (
    `<div class="center-pot">${step.board.length ? `<div class="holding board">${cards(step.board)}</div>` : chips}<div class="pot"><small>${t('Банк', 'Pot')}</small>${num(step.pot)}</div></div>` +
    hand.players
      .map((name, i) => person(name, i, step, last && hand.winner?.includes(name)))
      .join('')
  );
}
const actions = {
  folds: 'пасует',
  checks: 'пропускает ход',
  'posts the bring-in': 'ставит бринг-ин',
  'stands pat': 'оставляет карты',
  shows: 'показывает карты',
  mucks: 'сбрасывает карты втёмную',
  'raises to': 'повышает до',
  calls: 'уравнивает',
  bets: 'ставит',
};
function actionText(h, i) {
  const { action, actor, cards } = h.steps[i];
  const name = h.players[actor];
  if (action.startsWith('Deal to ')) {
    const dealt = cards[actor].length - (h.steps[i - 1]?.cards[actor].length ?? 0);
    return t(dealt === 1 ? 'получает карту' : 'получает карты', 'is dealt in');
  }
  const text = name ? action.slice(name.length + 1) : action;
  if (!ru) return text;
  const [move, result] = text.split(' · ');
  let label = actions[move];
  if (move.startsWith('Deal board ')) {
    const board = move.slice('Deal board '.length).match(/../g);
    label = 'На столе ' + board.map((c) => rank(c) + suits[c[1]]).join(' ');
  } else if (!label) {
    const [verb, value] = move.split(/ (?=\d)/);
    const amount = Number(value?.replaceAll(',', ''));
    if (verb === 'discards') {
      label = `сбрасывает ${amount} ${amount === 1 ? 'карту' : amount < 5 ? 'карты' : 'карт'}`;
    } else if (actions[verb]) label = actions[verb] + ' ' + num(amount);
  }
  if (!label) return text;
  if (!result) return label;
  const winners = h.winner.split(' / ');
  if (winners.length > 1) {
    return winners.includes(name)
      ? `${label} и делит банк с ${winners.find((p) => p !== name)}`
      : `${label} · ${winners.join(' и ')} делят банк`;
  }
  return name === h.winner ? label + ' и забирает банк' : `${label} · ${h.winner} забирает банк`;
}
const streetName = (street) => t(streets[street] ?? street, street);
function stepLabel(h, i) {
  const name = h.players[h.steps[i].actor];
  return (name ? `<strong>${esc(name)}</strong> ` : '') + esc(actionText(h, i));
}
function logRows(h) {
  return h.steps
    .map(
      (
        s,
        i,
      ) => `${s.street !== h.steps[i - 1]?.street ? `<div class="street">${esc(streetName(s.street))}</div>` : ''}
 <button data-step="${i}"><span>${String(i + 1).padStart(2, '0')}</span><span>${stepLabel(h, i)}</span></button>`,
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
        [x.id, x.number, ...x.players, x.variant, variantName(x.variant)]
          .join(' ')
          .toLowerCase()
          .includes(
            input.value
              .toLowerCase()
              .trim()
              .replace(/^[#№]\s*/, ''),
          ),
    );
    const count = Math.max(1, Math.ceil(list.length / 8));
    page = Math.min(page, count - 1);
    $('#rows').innerHTML =
      list
        .slice(page * 8, page * 8 + 8)
        .map(
          (x) =>
            `<a href="#poker/${x.number}" class="hand-row ${x.id === h.id ? 'selected' : ''}"><b>${t('№', '#')}${x.number}</b><span>${esc(variantName(x.variant))}</span><span class="lineup">${esc(x.players.map((p) => p.split(' ').at(-1)).join(' · '))}</span><span>${num(x.pot)}</span>${ico('right', 16)}</a>`,
        )
        .join('') ||
      `<p class="empty">${t('По этим условиям раздач нет.', 'No hands match these filters.')}</p>`;
    $('#pages').textContent = t(
      `Всего ${list.length} · Стр. ${page + 1} из ${count}`,
      `${list.length} ${list.length === 1 ? 'hand' : 'hands'} · Page ${page + 1} of ${count}`,
    );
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
    const label = enabled
      ? t('Свернуть стол', 'Exit focus mode')
      : t('Развернуть стол', 'Focus mode');
    $('#expand').setAttribute('aria-label', label);
    $('#expand').title = label;
  }
}
export function poker(data, id) {
  const { hands } = data;
  const h = hands.find((x) => x.number === Number(id)) || hands[0];
  const date = new Date(h.date).toLocaleDateString(locale, { timeZone: 'UTC' });
  main.innerHTML =
    title(
      t('Повтор раздачи', 'Poker replay'),
      t(
        'WSOP 2023  /  Poker Players Championship · $50 000',
        'WSOP 2023  /  $50,000 Poker Players Championship',
      ),
      `<label class="select"><span class="sr">${t('Выбрать раздачу', 'Choose hand')}</span>${ico('layers')}<select id="hand">${hands.map((x) => `<option value="${x.number}" ${x.id === h.id ? 'selected' : ''}>${t('Раздача №', 'Hand #')}${x.number}</option>`).join('')}</select>${ico('down', 15)}</label>${btn('share', t('Скопировать ссылку на раздачу', 'Copy hand link'), 'link')}`,
    ) +
    `<div class="split"><section id="theatre" class="panel theatre" aria-label="${t('Повтор раздачи', 'Hand replay')}">
 <div class="arena"><div class="stage-info"><span><i></i>${esc(variantName(h.variant))}</span><time datetime="${esc(h.date)}">${esc(date)}</time></div>${btn('expand', t('Развернуть стол', 'Focus mode'), 'expand')}
 <div class="felt"></div><div class="seats n${h.players.length}" id="table"></div>
 <div id="stage" class="stage"></div></div>
 ${controls(btn('sound', t('Звук', 'Toggle sound'), sound ? 'sound' : 'mute'))}</section>
 <section class="panel history"><div class="box-title"><h2>${ico('clock')} ${t('Ход раздачи', 'Action log')}</h2><span id="street-label"></span></div>
 <div id="log">${logRows(h)}</div></section></div>
 <div class="section-head"><h2>${t('История раздач', 'Hand history')} <small>${hands.length}</small></h2><div class="actions"><label class="filter">${ico('search', 16)}<input id="filter" placeholder="${t('Игрок или № раздачи', 'Player or hand #')}" aria-label="${t('Фильтр по игроку или номеру раздачи', 'Filter by player or hand number')}"></label>
 <label class="select"><select id="variant" aria-label="${t('Фильтр по игре', 'Filter by game')}"><option value="">${t('Все игры', 'All games')}</option>${[...new Set(hands.map((x) => x.variant))].map((v) => `<option value="${esc(v)}">${esc(variantName(v))}</option>`).join('')}</select>${ico('down', 14)}</label></div></div>
 <div class="panel archive"><div class="hand-row legend"><span>${t('№', 'Hand')}</span><span>${t('Игра', 'Game')}</span><span class="lineup">${t('Игроки', 'Players')}</span><span>${t('Банк', 'Final pot')}</span></div><div id="rows"></div>
 <div class="pager"><span id="pages"></span>${btn('back', t('Предыдущая страница', 'Previous page'), 'left')}${btn('forward', t('Следующая страница', 'Next page'), 'right')}</div></div>
 <p class="note">${t('83 раздачи из трансляции финального стола турнира №43. Суммы указаны в турнирных фишках. Карты показаны как в исходной записи.', '83 televised hands · Event #43, final table. Chip counts are tournament units. Cards follow the source record.')} ${link(data.source, 'Juho Kim / PHH')}</p>`;
  $('h1').insertAdjacentHTML(
    'beforeend',
    `<a class="volume" href="#pipeline" title="${t('Полный отчёт о загрузке', 'Full import ledger')}">` +
      ico('pipeline', 15) +
      ' ' +
      new Intl.NumberFormat(locale, { notation: 'compact', maximumFractionDigits: 1 }).format(
        data.stats.unique,
      ) +
      t(' в индексе</a>', ' indexed</a>'),
  );
  $('#hand').onchange = (e) => (location.hash = 'poker/' + e.target.value);
  $('#sound').setAttribute('aria-pressed', String(sound));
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
  const ctrl = timeline(
    h.steps.length,
    h.number === 85 ? 9 : Math.floor(h.steps.length / 2),
    (i) => {
      const s = h.steps[i];
      $('#table').innerHTML = field(h, s, i === h.steps.length - 1);
      const street = streetName(s.street);
      $('#stage').innerHTML =
        `<span>${esc(street)}</span><b>${ru ? stepLabel(h, i) : esc(s.action)}</b>`;
      $('#street-label').textContent = street;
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
    },
  );
  rows.forEach((row, i) => (row.onclick = () => ctrl.jump(i)));
  return () => {
    ctrl.stop();
    focusMode(false);
    document.removeEventListener('keydown', leave);
  };
}
