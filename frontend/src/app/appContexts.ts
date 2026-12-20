import { createContext, useContext } from "react";
import { QueryClient } from "@tanstack/react-query";
import type { ThemeMode } from "../hooks/useTheme";
import type { WatchlistItem } from "../hooks/useWatchlist";

export interface ThemeContextValue {
  theme: ThemeMode;
  setTheme: (mode: ThemeMode) => void;
  toggleTheme: () => void;
}

export interface WatchlistContextValue {
  items: WatchlistItem[];
  addCompany: (entry: Omit<WatchlistItem, "addedAt">) => void;
  removeCompany: (companyId: number) => void;
  isSaved: (companyId: number) => boolean;
}

export const ThemeContext = createContext<ThemeContextValue | null>(null);
export const WatchlistContext = createContext<WatchlistContextValue | null>(null);

export function createAppQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        retry: 1,
        refetchOnWindowFocus: false,
      },
    },
  });
}

export function useThemeContext(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useThemeContext must be used inside AppProviders.");
  }
  return ctx;
}

export function useWatchlistContext(): WatchlistContextValue {
  const ctx = useContext(WatchlistContext);
  if (!ctx) {
    throw new Error("useWatchlistContext must be used inside AppProviders.");
  }
  return ctx;
}
