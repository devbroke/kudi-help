// Renders the repository documentation (../docs/<lang>/*.md) as site pages.
import fs from 'node:fs';
import path from 'node:path';
import { marked } from 'marked';
import type { Lang } from './data';

const DOCS_DIR = path.resolve(process.cwd(), '..', 'docs');

// File name in docs/<lang>/ → URL slug. The order is the order in the docs index.
export const DOCS = [
  { file: 'ROADMAP.md', slug: 'roadmap' },
  { file: 'THREAT_MODEL.md', slug: 'threat-model' },
  { file: 'CONTRIBUTING.md', slug: 'contributing' },
  { file: 'DEPLOY.md', slug: 'deploy' },
  { file: 'PLATFORM.md', slug: 'platform' },
] as const;

const SLUG_BY_FILE = Object.fromEntries(DOCS.map((d) => [d.file, d.slug]));

export interface Doc {
  slug: string;
  title: string;
  html: string;
}

export function getDoc(lang: Lang, slug: string): Doc {
  const entry = DOCS.find((d) => d.slug === slug);
  if (!entry) throw new Error(`Unknown doc: ${slug}`);
  let md = fs.readFileSync(path.join(DOCS_DIR, lang, entry.file), 'utf8');
  // The first line is the language switcher for GitHub; the site has its own.
  md = md.replace(/^.*·.*·.*\n+/, '');
  const title = md.match(/^# (.+)$/m)?.[1] ?? slug;
  md = md.replace(/^# .+\n+/m, '');
  // Links between docs (FILE.md or FILE.md#anchor) become links between pages.
  md = md.replace(/\]\(([A-Z_]+\.md)(#[^)]*)?\)/g, (all, file: string, anchor = '') =>
    SLUG_BY_FILE[file] ? `](../${SLUG_BY_FILE[file]}/${anchor})` : all,
  );
  return { slug, title, html: marked.parse(md, { async: false }) as string };
}
