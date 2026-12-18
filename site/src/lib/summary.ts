// Public report summary (data/public/summary.json), produced by `python -m straylink_bot.store summary`.
// Counts only, delayed and thresholded; absent until report storage is enabled.
import fs from 'node:fs';
import path from 'node:path';

export interface Summary {
  generated: string;
  from: string;
  to: string;
  threshold: number;
  cities: Record<string, { total: number; districts: Record<string, number>; other: number }>;
}

export function getSummary(): Summary | null {
  const file = path.resolve(process.cwd(), '..', 'data', 'public', 'summary.json');
  if (!fs.existsSync(file)) return null;
  const s = JSON.parse(fs.readFileSync(file, 'utf8')) as Summary;
  return Object.keys(s.cities).length ? s : null;
}
