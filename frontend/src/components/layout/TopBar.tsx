import { Link } from "react-router-dom";
import { Bookmark, Menu, Moon, Search, Sun } from "lucide-react";
import { useThemeContext, useWatchlistContext } from "../../app/appContexts";

interface TopBarProps {
  pageTitle: string;
  onOpenMobileMenu: () => void;
  onOpenSearch: () => void;
}

export function TopBar({ pageTitle, onOpenMobileMenu, onOpenSearch }: TopBarProps) {
  const { theme, toggleTheme } = useThemeContext();
  const { items: watchlistItems } = useWatchlistContext();

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-border-subtle bg-surface/90 px-4 backdrop-blur-sm sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="rounded-md p-1.5 text-ink-secondary hover:bg-surface-hover lg:hidden"
        >
          <Menu className="h-5 w-5" />
        </button>
        <h1 className="truncate text-sm font-semibold text-ink-primary sm:text-base">
          {pageTitle}
        </h1>
      </div>

      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onOpenSearch}
          aria-label="Open global search"
          className="inline-flex items-center gap-2 rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-muted hover:border-border-strong hover:text-ink-primary"
        >
          <Search className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="hidden sm:inline">Search</span>
          <kbd className="hidden rounded border border-border-subtle px-1 py-0.5 font-mono text-[10px] md:inline">
            Ctrl+K
          </kbd>
        </button>

        <Link
          to="/watchlist"
          aria-label={`Open watchlist (${watchlistItems.length} saved)`}
          className="relative inline-flex items-center gap-1.5 rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-xs text-ink-secondary hover:border-border-strong hover:text-ink-primary"
        >
          <Bookmark className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="hidden md:inline">Watchlist</span>
          <span className="rounded bg-accent-muted px-1 font-mono text-[10px] font-semibold text-accent-strong">
            {watchlistItems.length}
          </span>
        </Link>

        <button
          type="button"
          onClick={toggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          className="rounded-lg border border-border-subtle bg-surface-elevated p-1.5 text-ink-secondary hover:border-border-strong hover:text-ink-primary"
        >
          {theme === "dark" ? (
            <Sun className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Moon className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
      </div>
    </header>
  );
}
