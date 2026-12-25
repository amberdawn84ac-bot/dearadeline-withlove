// Import the old per-learner listing/stage format without discarding a
// different version saved on another device. Save first, then acknowledge
// only the exact local entry the server accepted.
type LegacyEntry = { item: { url: string; title?: string }; stage: string };
export type ImportIssue = { title: string; stage: string; reason: string };

function records(raw: string): Record<string, unknown> {
  const data: unknown = JSON.parse(raw);
  if (!data || typeof data !== 'object' || Array.isArray(data)) throw Error('Invalid browser save format');
  return data as Record<string, unknown>;
}

function describe(value: unknown, url: string): LegacyEntry {
  if (!value || typeof value !== 'object') throw Error('Invalid browser save');
  const entry = value as LegacyEntry;
  if (!entry.item || entry.item.url !== url || typeof entry.stage !== 'string') throw Error('Invalid listing or stage');
  return entry;
}

export async function importLegacyOpportunities(
  storage: Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>,
  key: string,
  owner: string,
  submit: (entry: object) => Promise<unknown>,
  active: () => boolean,
): Promise<ImportIssue[]> {
  if (key !== 'scout:v1:' + owner || !active()) return [];
  const issues: ImportIssue[] = [];
  let original: Record<string, unknown>;
  try {
    const raw = storage.getItem(key);
    if (!raw) return [];
    original = records(raw);
  } catch {
    return [{ title: 'Browser saves', stage: '', reason: 'Could not read the old saves. They have not been removed.' }];
  }
  for (const [url, value] of Object.entries(original)) {
    if (!active()) break;
    let entry: LegacyEntry | undefined;
    try {
      entry = describe(value, url);
      await submit({ owner, item: entry.item, stage: entry.stage, revision: 0, action: 'import' });
      if (!active()) break;
      const raw = storage.getItem(key);
      if (!raw) continue;
      const current = records(raw);
      if (!Object.prototype.hasOwnProperty.call(current, url)) continue;
      if (JSON.stringify(current[url]) !== JSON.stringify(value)) {
        issues.push({ title: entry.item.title || url, stage: entry.stage, reason: 'This browser save changed during sync. It remains on your device.' });
        continue;
      }
      delete current[url];
      if (Object.keys(current).length) storage.setItem(key, JSON.stringify(current));
      else storage.removeItem(key);
    } catch (error) {
      issues.push({ title: entry?.item.title || 'Old browser listing', stage: entry?.stage || '',
        reason: error instanceof Error ? error.message : 'Could not import this save.' });
    }
  }
  return issues;
}
