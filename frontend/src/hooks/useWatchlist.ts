import { useCallback, useState } from "react";

export interface WatchlistItem {
  companyId: number;
  name: string;
  ticker: string | null;
  sector: string | null;
  addedAt: string;
}

interface WatchlistStorageEnvelope {
  version: 1;
  items: WatchlistItem[];
}

const WATCHLIST_KEY = "finnews_watchlist_v1";
const MAX_WATCHLIST_ITEMS = 100;
const MAX_RAW_STORAGE_BYTES = 65_536;

function isValidWatchlistItem(value: unknown): value is WatchlistItem {
  if (!value || typeof value !== "object") return false;
  const obj = value as Record<string, unknown>;
  return (
    typeof obj.companyId === "number" &&
    Number.isInteger(obj.companyId) &&
    obj.companyId > 0 &&
    typeof obj.name === "string" &&
    obj.name.trim().length > 0 &&
    (obj.ticker === null || typeof obj.ticker === "string") &&
    (obj.sector === null || typeof obj.sector === "string") &&
    typeof obj.addedAt === "string"
  );
}

function loadWatchlist(): WatchlistItem[] {
  try {
    const raw = window.localStorage.getItem(WATCHLIST_KEY);
    if (!raw || raw.length > MAX_RAW_STORAGE_BYTES) {
      if (raw) window.localStorage.removeItem(WATCHLIST_KEY);
      return [];
    }
    const parsed: unknown = JSON.parse(raw);
    if (
      !parsed ||
      typeof parsed !== "object" ||
      (parsed as Record<string, unknown>).version !== 1 ||
      !Array.isArray((parsed as Record<string, unknown>).items)
    ) {
      // Reset unrecognized or corrupted schemas safely without crashing.
      window.localStorage.removeItem(WATCHLIST_KEY);
      return [];
    }
    return ((parsed as WatchlistStorageEnvelope).items ?? [])
      .filter(isValidWatchlistItem)
      .slice(0, MAX_WATCHLIST_ITEMS);
  } catch {
    try {
      window.localStorage.removeItem(WATCHLIST_KEY);
    } catch {
      // Ignore storage access failures.
    }
    return [];
  }
}

function persistWatchlist(items: WatchlistItem[]): void {
  try {
    const envelope: WatchlistStorageEnvelope = { version: 1, items };
    window.localStorage.setItem(WATCHLIST_KEY, JSON.stringify(envelope));
  } catch {
    // Ignore quota/storage errors.
  }
}

export function useWatchlist() {
  const [items, setItems] = useState<WatchlistItem[]>(loadWatchlist);

  const addCompany = useCallback(
    (entry: Omit<WatchlistItem, "addedAt">) => {
      setItems((prev) => {
        if (prev.some((i) => i.companyId === entry.companyId)) return prev;
        const next: WatchlistItem[] = [
          { ...entry, addedAt: new Date().toISOString() },
          ...prev,
        ].slice(0, MAX_WATCHLIST_ITEMS);
        persistWatchlist(next);
        return next;
      });
    },
    []
  );

  const removeCompany = useCallback((companyId: number) => {
    setItems((prev) => {
      const next = prev.filter((i) => i.companyId !== companyId);
      persistWatchlist(next);
      return next;
    });
  }, []);

  const isSaved = useCallback(
    (companyId: number) => items.some((i) => i.companyId === companyId),
    [items]
  );

  return { items, addCompany, removeCompany, isSaved };
}
