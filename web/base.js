import { t, locale } from './i18n.js';
const paths = {
  poker: 'M12 2C9 6 3 8 3 13a5 5 0 0 0 8 4l-2 5h6l-2-5a5 5 0 0 0 8-4c0-5-6-7-9-11Z',
  cs2: 'M12 2v5m0 10v5M2 12h5m10 0h5M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0ZM12 12h.1',
  casino: 'M3 20h18M5 16V9m5 7V9m5 7V9m4 7V9M2 6l10-4 10 4Z',
  live: 'M8 8a6 6 0 0 0 0 8m8-8a6 6 0 0 1 0 8M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14M14 12a2 2 0 1 0-4 0 2 2 0 0 0 4 0Z',
  pipeline: 'M2 12h5l3-9 4 18 3-9h5',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6',
  github:
    'M9 21v-3c-3 .8-4.5-1-5-2m11 5v-3c0-1-.3-1.8-.9-2.2 3.6-.4 6.4-2 6.4-6A5.3 5.3 0 0 0 19 6c.3-1 .4-2 0-3.5-1 0-2.5.7-4 1.7A12 12 0 0 0 9 4.2C7.5 3.2 6 2.5 5 2.5 4.6 4 4.7 5 5 6a5.3 5.3 0 0 0-1.5 3.8c0 4 2.8 5.6 6.4 6-.6.4-.9 1.2-.9 2.2',
  play: 'M6 4v16l14-8Z',
  pause: 'M7 5h3v14H7zm7 0h3v14h-3z',
  prev: 'M6 5v14m12 0L8 12l10-7Z',
  next: 'M18 5v14M6 19l10-7L6 5Z',
  restart: 'M3 12a9 9 0 1 1 3 7M3 5v7h7',
  end: 'M21 12a9 9 0 1 0-3 7m3-14v7h-7',
  left: 'm15 6-6 6 6 6',
  right: 'm9 6 6 6-6 6',
  down: 'm6 9 6 6 6-6',
  mute: 'M3 9h4l5-4v14l-5-4H3Zm13 1 5 5m0-5-5 5',
  sound: 'M3 9h4l5-4v14l-5-4H3Zm13-1q3 4 0 8m3-11q6 7 0 14',
  expand: 'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  close: 'M6 6l12 12M18 6 6 18',
  layers: 'm12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-5v5l4 2',
  trophy: 'M7 4h10v6q0 6-5 6t-5-6ZM7 6H3q0 6 5 6m9-6h4q0 6-5 6m-4 4v4m-4 1h8',
  link: 'M8 14a5 5 0 0 0 7 0l5-5a4 4 0 0 0-6-6l-3 3m5 4a5 5 0 0 0-7 0l-5 5a4 4 0 0 0 6 6l3-3',
  external: 'M6 18 18 6M8 6h10v10',
  filter: 'M3 6h8m4 0h6M3 12h3m4 0h11M3 18h12m4 0h2M11 4v4M6 10v4m5 2v4',
};
export const ico = (name, size = 18) =>
  `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="${['play', 'pause'].includes(name) ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
export const $ = (sel, root = document) => root.querySelector(sel);
export const main = $('main');
export const esc = (s) =>
  String(s ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
export const num = (n) => Number(n).toLocaleString(locale);
export const safe = (url) => {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' ? esc(parsed.href) : '#';
  } catch {
    return '#';
  }
};
export const link = (url, name) =>
  `<a class="source" target="_blank" rel="noopener noreferrer" href="${safe(url)}">${esc(name)} ${ico('external', 14)}</a>`;
export const btn = (id, name, icon) =>
  `<button type="button" class="icon" id="${id}" aria-label="${name}" title="${name}">${ico(icon)}</button>`;
const cache = new Map();
export async function dataset(name) {
  if (!cache.has(name)) {
    const r = await fetch('data/' + name + '.json');
    if (!r.ok) throw Error('Cannot load ' + name);
    cache.set(name, await r.json());
  }
  return cache.get(name);
}
let timer;
export function toast(msg) {
  $('#toast').textContent = msg;
  clearTimeout(timer);
  timer = setTimeout(() => ($('#toast').textContent = ''), 2400);
}
export function title(heading, sub, actions = '') {
  return `<div class="head"><div><h1>${esc(heading)}</h1><p>${esc(sub)}</p></div><div class="actions">${actions}</div></div>`;
}
export function share() {
  $('#share').onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      toast(t('Ссылка скопирована', 'Link copied'));
    } catch {
      window.prompt(t('Скопируйте ссылку', 'Copy this link'), location.href);
    }
  };
}
export function timeline(total, current, render, delay = 1400) {
  let clock,
    speed = 1;
  const play = $('#play'),
    range = $('#range'),
    speedBtn = $('#speed');
  range.max = total - 1;
  function show(index) {
    current = Math.max(0, Math.min(index, total - 1));
    range.value = current;
    range.style.setProperty('--percent', (current * 100) / Math.max(1, total - 1) + '%');
    $('#prev').disabled = current === 0;
    $('#next').disabled = current === total - 1;
    $('#counter').textContent =
      String(current + 1).padStart(2, '0') + ' / ' + String(total).padStart(2, '0');
    render(current);
    if (current === total - 1) stop();
  }
  function stop() {
    clearInterval(clock);
    clock = 0;
    play.innerHTML = ico('play', 20);
    play.setAttribute('aria-label', t('Воспроизвести', 'Play'));
    play.title = t('Воспроизвести (Пробел)', 'Play (Space)');
  }
  function run() {
    stop();
    if (current === total - 1) show(0);
    play.innerHTML = ico('pause', 20);
    play.setAttribute('aria-label', t('Пауза', 'Pause'));
    play.title = t('Пауза', 'Pause');
    clock = setInterval(() => show(current + 1), delay / speed);
  }
  const jump = (i) => {
    stop();
    show(i);
  };
  play.onclick = () => (clock ? stop() : run());
  $('#prev').onclick = () => jump(current - 1);
  $('#next').onclick = () => jump(current + 1);
  $('#reset').onclick = () => jump(0);
  range.oninput = () => jump(Number(range.value));
  speedBtn.onclick = () => {
    speed = { 1: 1.5, 1.5: 2, 2: 0.5, 0.5: 1 }[speed];
    speedBtn.textContent = num(speed) + '×';
    if (clock) run();
  };
  document.onkeydown = (e) => {
    if (
      $('dialog[open]') ||
      e.target.closest('input,select,textarea,button,a') ||
      e.metaKey ||
      e.ctrlKey
    )
      return;
    if (e.key === 'ArrowLeft') jump(current - 1);
    else if (e.key === 'ArrowRight') jump(current + 1);
    else if (e.code === 'Space') {
      e.preventDefault();
      play.click();
    }
  };
  show(current);
  return { stop, jump };
}
export function controls(extra = '') {
  return `<div class="transport"><input aria-label="${t('Позиция повтора', 'Replay position')}" id="range" type="range" min="0"><div class="deck"><div class="group">${btn('reset', t('В начало', 'Restart'), 'restart')}<span id="counter"></span></div><div class="group center">${btn('prev', t('Предыдущий шаг', 'Previous step'), 'prev')}${btn('play', t('Воспроизвести', 'Play'), 'play')}${btn('next', t('Следующий шаг', 'Next step'), 'next')}</div><div class="group"><button id="speed" title="${t('Скорость', 'Playback speed')}" aria-label="${t('Изменить скорость', 'Change playback speed')}">1×</button>${extra}</div></div></div>`;
}
