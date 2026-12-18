import { defineConfig } from 'astro/config';

// Static site: no server code, no third-party scripts or counters.
// SITE_URL and BASE_PATH are set when the site is served from a sub-path,
// for example GitHub Pages: SITE_URL=https://user.github.io BASE_PATH=/repo/
export default defineConfig({
  site: process.env.SITE_URL || undefined,
  base: process.env.BASE_PATH || '/',
  output: 'static',
  trailingSlash: 'always',
  build: { format: 'directory' },
});
