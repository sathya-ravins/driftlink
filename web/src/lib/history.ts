import type { Link } from "./api";

/**
 * Links created in this browser. The API has no "list my links" route, since it
 * has no accounts, so the dashboard remembers what you made here.
 */
export interface SavedLink {
  code: string;
  short_url: string;
  url: string;
  created_at: string;
}

const KEY = "driftlink.links";
const LIMIT = 50;

export function parseSaved(raw: string | null): SavedLink[] {
  if (!raw) return [];
  try {
    const value: unknown = JSON.parse(raw);
    return Array.isArray(value) ? value.filter(isSavedLink) : [];
  } catch {
    return [];
  }
}

function isSavedLink(value: unknown): value is SavedLink {
  if (typeof value !== "object" || value === null) return false;
  const record = value as Record<string, unknown>;
  return ["code", "short_url", "url", "created_at"].every((key) => typeof record[key] === "string");
}

export function remember(saved: SavedLink[], link: Link): SavedLink[] {
  const entry = { code: link.code, short_url: link.short_url, url: link.url, created_at: link.created_at };
  return [entry, ...saved.filter((item) => item.code !== link.code)].slice(0, LIMIT);
}

export function loadSaved(storage: Pick<Storage, "getItem">): SavedLink[] {
  try {
    return parseSaved(storage.getItem(KEY));
  } catch {
    return [];
  }
}

export function storeSaved(storage: Pick<Storage, "setItem">, saved: SavedLink[]): void {
  try {
    storage.setItem(KEY, JSON.stringify(saved));
  } catch {
    // Private windows and full quotas throw; the list is a convenience, so skip it.
  }
}
