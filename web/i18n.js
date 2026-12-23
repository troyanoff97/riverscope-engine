// Keep language in the link so a shared replay opens in the same language.
export const ru = new URLSearchParams(location.search).get('lang') !== 'en';
export const t = (russian, english) => (ru ? russian : english);
export const locale = t('ru-RU', 'en-US');
document.documentElement.lang = t('ru', 'en');
