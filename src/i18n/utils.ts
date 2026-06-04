import en from './en.json';
import fr from './fr.json';
import ru from './ru.json';
import es from './es.json';
import zh from './zh.json';

export const locales = ['en', 'fr', 'ru', 'es', 'zh'] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = 'en';

export const localeNames: Record<Locale, string> = {
  en: 'EN', fr: 'FR', ru: 'RU', es: 'ES', zh: 'ZH',
};
// BCP-47 codes for <html lang> / hreflang.
export const localeLang: Record<Locale, string> = {
  en: 'en', fr: 'fr', ru: 'ru', es: 'es', zh: 'zh-Hans',
};

const dicts: Record<Locale, any> = { en, fr, ru, es, zh };

/** First path segment if it's a known non-default locale, else the default. */
export function getLangFromUrl(url: URL): Locale {
  const seg = url.pathname.split('/')[1];
  return (locales as readonly string[]).includes(seg) ? (seg as Locale) : defaultLocale;
}

/** Strip a leading /<locale> segment, returning the canonical (EN) path. */
export function stripLocale(pathname: string): string {
  const parts = pathname.split('/');
  if ((locales as readonly string[]).includes(parts[1]) && parts[1] !== defaultLocale) {
    parts.splice(1, 1);
    const p = parts.join('/');
    return p === '' ? '/' : p;
  }
  return pathname;
}

/** Build the URL for `path` (canonical, no locale) under `locale`. */
export function localizedPath(locale: Locale, path: string): string {
  const clean = stripLocale(path);
  if (locale === defaultLocale) return clean;
  return `/${locale}${clean === '/' ? '' : clean}` || `/${locale}`;
}

type Plural = 'one' | 'few' | 'many' | 'other';
function pluralCategory(locale: Locale, n: number): Plural {
  if (locale === 'zh') return 'other';
  const m10 = n % 10, m100 = n % 100;
  if (locale === 'ru') {
    if (m100 >= 11 && m100 <= 14) return 'many';
    if (m10 === 1) return 'one';
    if (m10 >= 2 && m10 <= 4) return 'few';
    return 'many';
  }
  return n === 1 ? 'one' : 'other'; // en, fr, es (close enough for short UI labels)
}

function lookup(dict: any, key: string): any {
  return key.split('.').reduce((o, k) => (o == null ? undefined : o[k]), dict);
}

/**
 * useTranslations(locale) → t(key, vars?). Plain strings support {var}
 * substitution; plural objects ({one,few,many,other}) select by vars.n.
 * Missing keys fall back to the EN dictionary, then to the key itself.
 */
export function useTranslations(locale: Locale) {
  const dict = dicts[locale] ?? dicts[defaultLocale];
  const fb = dicts[defaultLocale];
  return function t(key: string, vars?: Record<string, string | number>): string {
    let val = lookup(dict, key);
    if (val == null) val = lookup(fb, key);
    if (val == null) return key;
    if (val && typeof val === 'object') {
      const cat = pluralCategory(locale, Number(vars?.n ?? 0));
      val = val[cat] ?? val.other ?? val.many ?? Object.values(val)[0];
    }
    let s = String(val);
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
    return s;
  };
}
