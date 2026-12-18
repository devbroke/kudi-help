// Builds links that respect the configured base path (e.g. GitHub Pages sub-path).
const BASE = import.meta.env.BASE_URL.replace(/\/?$/, '/');

export function url(path = ''): string {
  return BASE + path.replace(/^\//, '');
}
