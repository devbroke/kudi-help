import { defineConfig } from 'astro/config';

// Static site: no server code, no third-party scripts or counters.
export default defineConfig({
  output: 'static',
  trailingSlash: 'always',
  build: { format: 'directory' },
});
