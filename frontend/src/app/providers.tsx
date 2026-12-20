import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useTheme } from "../hooks/useTheme";
import { useWatchlist } from "../hooks/useWatchlist";
import {
  ThemeContext,
  WatchlistContext,
  createAppQueryClient,
} from "./appContexts";

const defaultQueryClient = createAppQueryClient();

export function AppProviders({
  children,
  queryClient = defaultQueryClient,
}: {
  children: ReactNode;
  queryClient?: QueryClient;
}) {
  const themeState = useTheme();
  const watchlistState = useWatchlist();

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeContext.Provider value={themeState}>
        <WatchlistContext.Provider value={watchlistState}>
          {children}
        </WatchlistContext.Provider>
      </ThemeContext.Provider>
    </QueryClientProvider>
  );
}
