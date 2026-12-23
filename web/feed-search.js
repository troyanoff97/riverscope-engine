// The collector returns a single topic and provider per snapshot, in display order.
const links = {
  kick: /^https:\/\/kick\.com\/[\w-]{1,180}$/,
  youtube: /^https:\/\/www\.youtube\.com\/watch\?v=[\w-]{1,180}$/,
};
const filler = new Set(
  `кто что где когда какие какой какая какое каких как ведет ведут с на в из у по про о об от за и
   сейчас есть ищи найди найти покажи дай мне для прямой прямые описании вышло вышли последние последний
   новые свежие who what where when which the a an is are has did in by from at on about of with for
   and now right currently show find me new latest list titles any`.split(/\s+/),
);
const scopes = new Map([
  ['kick', 'kick'], ['кик', 'kick'], ['кике', 'kick'], ['кика', 'kick'],
  ['youtube', 'youtube'], ['ютуб', 'youtube'], ['ютубе', 'youtube'], ['ютуба', 'youtube'],
  ['cs2', 'cs2'], ['poker', 'poker'], ['покер', 'poker'], ['покера', 'poker'],
  ['покере', 'poker'], ['покеру', 'poker'], ['casino', 'casino'], ['казино', 'casino'],
]);
const languages = new Map([
  ['русском', 'ru'], ['русский', 'ru'], ['russian', 'ru'], ['ru', 'ru'],
  ['английском', 'en'], ['английский', 'en'], ['english', 'en'], ['en', 'en'],
  ['казахском', 'kk'], ['казахский', 'kk'], ['kazakh', 'kk'], ['kk', 'kk'],
]);

function words(value) {
  return value.toLowerCase().replaceAll('ё', 'е').match(/[\p{L}\p{N}_]+/gu) || [];
}

function parse(question, provider, topic) {
  const tokens = words(question.replace(/counter[- ]?strike\s*2|(?:cs|кс)\s*2/gi, 'cs2'));
  const keys = new Set(tokens.filter((key) => !filler.has(key)));
  if (!keys.size) return;
  const query = { terms: [], live: false };
  for (const key of keys) {
    if (/^(говорил|сказал|говорят|субтитр[ыахов]*|captions?|said)$/.test(key)) return;
    if (scopes.has(key)) {
      if (![provider, topic].includes(scopes.get(key))) return;
    } else if (languages.has(key)) {
      if (query.language && query.language !== languages.get(key)) return;
      query.language = languages.get(key);
    } else if (/^(live|streams?|streaming|стрим(ит|ят|ы|е|ов)?|эфир[аые]?|трансляци[ияю])$/.test(key)) {
      query.live = true;
    } else if (
      !/^(videos?|uploads?|publish(ed)?|posted|uploaded|channels?)$/.test(key) &&
      !/^(видео|ролик[иа]?|опубликовал[аи]?|выложил[аи]?|канал[ыа]?)$/.test(key)
    ) {
      query.terms.push(key === 'мираж' ? 'mirage' : key);
    }
  }
  query.uploads = !query.live && tokens.some((s) => /^(видео|ролик[аи]?|videos?|uploads?|опубликовал[аи]?|publish(ed)?)$/.test(s));
  return query;
}

// The start is part of a chapter line written by the publisher.
function chapter(description, terms) {
  if (!terms.length) return;
  for (const line of description.split(/\r?\n/)) {
    const match = line.match(/^[ \t]*(?:(\d{1,2}):)?(\d{1,2}):([0-5]\d)[ \t]+(.{1,300})$/);
    if (!match || +match[2] >= 60) continue;
    const label = words(match[4]);
    if (terms.every((term) => label.some((word) => word.startsWith(term)))) {
      return { seconds: +(match[1] || 0) * 3600 + +match[2] * 60 + +match[3], text: line.trim() };
    }
  }
}

// Return a verbatim passage, never a generated account of what happened in a video.
function passage(description, term) {
  for (const line of description.split(/\n|(?<=[.!?])\s+/)) {
    const tokens = line.toLowerCase().replaceAll('ё', 'е').matchAll(/[\p{L}\p{N}_]+/gu);
    for (const hit of tokens) {
      if (hit[0] === term) return line.slice(Math.max(0, hit.index - 80), hit.index + 180).trim();
    }
  }
}

export function searchFeed(feed, topic, question, { mature = false, limit = 3 } = {}) {
  const provider = feed?.source;
  const age = Date.now() - Date.parse(feed?.fetched_at);
  if (
    !Object.hasOwn(links, provider) ||
    !Array.isArray(feed.items) ||
    !(age >= -5000 && age < 86400000) ||
    !['cs2', 'poker', 'casino'].includes(topic) ||
    (topic === 'casino' && mature !== true) ||
    !Number.isInteger(limit) || limit < 1 ||
    typeof question !== 'string' || question.length > 180
  ) return [];
  const query = parse(question, provider, topic);
  if (!query) return [];

  const matches = new Map();
  for (const row of feed.items) {
    if (!row || (row.mature && mature !== true) || (query.live && (row.live !== true || age > 360000)) || (query.uploads && row.live)) continue;
    const { url, channel, title, description = '', language = '', published_at, started_at } = row;
    if (typeof url !== 'string' || !links[provider].test(url) || matches.has(url)) continue;
    if (![channel, title, description, language].every((s) => typeof s === 'string')) continue;
    if (!channel.trim()) continue;
    if (query.language && query.language !== language.toLowerCase().split('-')[0]) continue;
    const names = words(channel),
      headline = words(title),
      details = words(description);
    const scores = query.terms.map((term) =>
      names.includes(term) ? 5 : headline.includes(term) ? 3 : details.includes(term) ? 1 : 0,
    );
    if (scores.includes(0)) continue;
    const detail = query.terms[scores.indexOf(1)];
    const cue = provider === 'youtube' && !row.live && chapter(description, query.terms);
    const text = cue?.text || (detail && passage(description, detail)) || title || channel;
    const doc = {
      id: url, kind: 'metadata', provider, topic, source: url, title,
      channel, text, fetched_at: feed.fetched_at, language, published_at, started_at,
    };
    if (cue) {
      doc.kind = 'chapter';
      doc.source = url + '&t=' + cue.seconds + 's';
      doc.start_seconds = cue.seconds;
    }
    matches.set(url, { score: scores.reduce((a, b) => a + b, cue ? 8 : 0), doc });
  }
  return [...matches.values()]
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((m) => m.doc);
}
