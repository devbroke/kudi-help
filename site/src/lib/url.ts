// Builds links that respect the configured base path (e.g. GitHub Pages sub-path).
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const BASE = import.meta.env.BASE_URL.replace(/\/?$/, '/');

export function url(p = ''): string {
  return BASE + p.replace(/^\//, '');
}

// The stylesheet URL carries a content hash, so browsers never mix new pages with an old cached style.
const css = fs.readFileSync(path.resolve(process.cwd(), 'public', 'style.css'));
export const STYLESHEET = `${url('style.css')}?v=${crypto.createHash('sha256').update(css).digest('hex').slice(0, 10)}`;
