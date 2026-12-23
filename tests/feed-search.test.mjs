import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { searchFeed } from '../web/feed-search.js';

const fetched_at = new Date(Date.now() - 3000).toISOString();
const kick = (name, language = 'ru') => ({
  url: 'https://kick.com/' + name,
  channel: name,
  title: 'Final day',
  live: true,
  language,
});
const live = { source: 'kick', fetched_at, items: [kick('Alice', 'en'), kick('Bob')] };
const video = {
  url: 'https://www.youtube.com/watch?v=abcdefghijk',
  channel: 'PokerStars',
  title: 'WSOP highlights',
  description: 'Welcome to PokerStars!\nThe showdown starts at 02:36. Subscribe for more.',
  published_at: '2025-01-01T12:00:00Z',
  live: false,
};
const uploads = { source: 'youtube', fetched_at, items: [video] };

test('Questions respect provider, topic, live status and declared language', () => {
  for (const q of ['Кто стримит CS2 на Kick?', 'Who is streaming Counter-Strike 2?']) {
    assert.equal(searchFeed(live, 'cs2', q).length, 2);
  }
  const hit = searchFeed(live, 'cs2', 'Кто ведёт эфир на русском?');
  assert.deepEqual(hit.map((r) => r.channel), ['Bob']);
  assert.equal(hit[0].text, live.items[1].title);
  assert.equal(hit[0].source, live.items[1].url);
  assert.equal(hit[0].id, hit[0].source);
  for (const q of ['Кто на YouTube?', 'Кто стримит покер?', 'Что про Mirage?', 'Что?', '']) {
    assert.deepEqual(searchFeed(live, 'cs2', q), []);
  }
  assert.deepEqual(searchFeed(uploads, 'poker', 'Who is live?'), []);
});

test('Return original metadata and cite only words present in the selected source', () => {
  for (const q of [
    'Какие видео по покеру есть на YouTube?',
    'Что опубликовал PokerStars?',
    'What did PokerStars publish?',
    'Покажи последние видео PokerStars',
  ]) {
    const [hit] = searchFeed(uploads, 'poker', q);
    assert.equal(hit.text, video.title);
    assert.equal(hit.kind, 'metadata');
    assert.equal(hit.published_at, video.published_at);
  }
  const [fact] = searchFeed(uploads, 'poker', 'PokerStars showdown');
  assert.equal(fact.text, 'The showdown starts at 02:36.');
  assert.equal(fact.source, video.url);
  assert.deepEqual(searchFeed(uploads, 'poker', 'PokerStars unknown'), []);
  assert.deepEqual(searchFeed(uploads, 'poker', 'Что сказали в субтитрах?'), []);
  assert.deepEqual(searchFeed(uploads, 'poker', 'What does the caption say?'), []);
});

test('Exact channel names outrank titles and descriptions, duplicate links are omitted', () => {
  const feed = { ...live, items: [
    { ...kick('AAA'), description: 'Map Mirage' },
    { ...kick('BBB'), title: 'Match on Mirage' },
    kick('Mirage'), kick('Mirage'),
  ] };
  assert.deepEqual(searchFeed(feed, 'cs2', 'Что про Mirage?').map((r) => r.channel), ['Mirage', 'BBB', 'AAA']);
  assert.equal(searchFeed(feed, 'cs2', 'Мираж', { limit: 1 }).length, 1);
});

test('Age checks run before ranking and unsafe links and stale sources are rejected', () => {
  const items = [
    { ...kick('AAA'), mature: true },
    ...['javascript:alert(1)', 'https://kick.com@evil.invalid/link', video.url, 'https://kick.com/../x']
      .map((url) => ({ ...kick('Bad'), url })),
  ];
  const feed = { ...live, items };
  assert.deepEqual(searchFeed(feed, 'cs2', 'Kick'), []);
  assert.equal(searchFeed(feed, 'cs2', 'Kick', { mature: true }).length, 1);
  assert.deepEqual(searchFeed(live, 'casino', 'Kick'), []);
  for (const stamp of [Date.now() + 60000, Date.now() - 86400000]) {
    const outdated = { ...live, fetched_at: new Date(stamp).toISOString() };
    assert.deepEqual(searchFeed(outdated, 'cs2', 'Kick'), []);
  }
});

test('YouTube chapters and broadcasts have distinct evidence', () => {
  const row = { ...video, description: '01:06:50 Complete iGaming coverage\r\n06:70 Fake timestamp' };
  const feed = { ...uploads, items: [{ ...video, url:'https://www.youtube.com/watch?v=qwertyuiop1', live:true }, row] };
  const ask = (q) => searchFeed(feed, 'casino', q, { mature:true });
  assert.equal(ask('Кто сейчас в эфире?').length, 1);
  assert.equal(ask('Покажи последние видео').length, 1);
  const [cue] = ask('Что про iGaming?');
  assert.equal(cue.kind, 'chapter');
  assert.equal(cue.start_seconds, 4010);
  assert.equal(cue.source, video.url + '&t=4010s');
  assert.equal(ask('Fake')[0].kind, 'metadata');
  assert.deepEqual(searchFeed(feed, 'casino', 'iGaming'), []);
});
