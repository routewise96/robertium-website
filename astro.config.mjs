import { defineConfig } from 'astro/config';
import sitemap from '@astrojs/sitemap';

export default defineConfig({
  site: 'https://robertium.com',
  output: 'static',
  i18n: {
    defaultLocale: 'en',
    locales: ['en', 'fr', 'ru', 'es', 'zh'],
    routing: {
      prefixDefaultLocale: false, // EN stays at root: /, /hypothesis, /drugs… unchanged
      // Serve the EN page directly under the localized URL instead of emitting a
      // meta-refresh redirect stub (which caused the "Redirecting…" bounce).
      fallbackType: 'rewrite',
    },
    // Any non-EN URL without its own localized page serves the EN page (no 404).
    fallback: { fr: 'en', ru: 'en', es: 'en', zh: 'en' },
  },
  build: {
    format: 'directory',
    inlineStylesheets: 'always',
  },
  compressHTML: true,
  integrations: [sitemap()],
});
