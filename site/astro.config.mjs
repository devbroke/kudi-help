import { defineConfig } from 'astro/config';

// Статический сайт: никакого серверного кода, никаких сторонних скриптов и счётчиков.
export default defineConfig({
  output: 'static',
  trailingSlash: 'always',
  build: { format: 'directory' },
});
