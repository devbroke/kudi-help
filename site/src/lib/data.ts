// Loads shared data from ../data (the same files the bot reads).
import fs from 'node:fs';
import path from 'node:path';
import { load } from 'js-yaml';
import { marked } from 'marked';

export const LANGS = ['en', 'ka', 'ru'] as const;
export type Lang = (typeof LANGS)[number];
type Tr = Record<Lang, string>;

export interface Org {
  id: string;
  name: string;
  cities: string[];
  species: string[];
  services: string[];
  languages: string[];
  description: Tr;
  intake: Tr;
  kind?: 'organisation' | 'clinic';
  address?: string;
  open_24h?: boolean;
  contacts: Partial<Record<'website' | 'telegram' | 'facebook' | 'instagram' | 'phone', string>>;
  extra_links?: { label: string; url: string }[];
  donate?: string;
  consent: boolean;
  checked: string;
}

export interface Labels {
  cities: Record<string, Tr>;
  species: Record<string, Tr>;
  services: Record<string, Tr>;
}

const DATA_DIR = path.resolve(process.cwd(), '..', 'data');

function readYaml<T>(file: string): T {
  return load(fs.readFileSync(path.join(DATA_DIR, file), 'utf8')) as T;
}

export function getOrgs(): Org[] {
  return readYaml<Org[]>('orgs.yaml').sort((a, b) => a.name.localeCompare(b.name));
}

export function getLabels(): Labels {
  return readYaml<Labels>('labels.yaml');
}

export function getPage(lang: Lang, slug: string) {
  const raw = fs.readFileSync(path.join(DATA_DIR, 'content', lang, `${slug}.md`), 'utf8');
  const m = raw.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
  const meta = (m ? load(m[1]) : {}) as { title?: string; updated?: string; draft?: boolean };
  const body = m ? m[2] : raw;
  return { meta, html: marked.parse(body, { async: false }) as string };
}
