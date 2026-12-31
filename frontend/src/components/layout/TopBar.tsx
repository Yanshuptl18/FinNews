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
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-border-subtle bg-canvas/95 px-4 backdrop-blur-md sm:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="rounded-lg border border-border-subtle bg-surface p-2 text-ink-secondary hover:bg-surface-hover lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>
        <h1 className="truncate text-base font-semibold tracking-tight text-ink-primary sm:text-lg">
          {pageTitle}
        </h1>
      </div>

      <div className="flex items-center gap-2.5">
        <button
          type="button"
          onClick={onOpenSearch}
          aria-label="Open global search"
          className="inline-flex items-center gap-2.5 rounded-xl border border-border-subtle bg-surface px-3 py-2 text-xs text-ink-muted hover:border-border-strong hover:bg-surface-hover hover:text-ink-primary sm:min-w-[180px] sm:justify-between"
        >
          <span className="inline-flex items-center gap-2">
            <Search className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
            <span className="hidden sm:inline">Search research...</span>
          </span>
          <kbd className="hidden rounded-md border border-border-subtle bg-surface-tint px-1.5 py-0.5 font-mono text-[10px] font-medium text-ink-muted md:inline">
            Ctrl+K
          </kbd>
        </button>

        <Link
          to="/watchlist"
          aria-label={`Open watchlist (${watchlistItems.length} saved)`}
          className="relative inline-flex items-center gap-1.5 rounded-xl border border-border-subtle bg-surface px-3 py-2 text-xs font-medium text-ink-secondary shadow-card hover:border-border-strong hover:bg-surface-hover hover:text-ink-primary"
        >
          <Bookmark className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
          <span className="hidden md:inline">Watchlist</span>
          <span className="rounded-full bg-surface-hover px-1.5 py-0.5 font-mono text-[10px] font-semibold text-ink-primary">
            {watchlistItems.length}
          </span>
        </Link>

        <button
          type="button"
          onClick={toggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          className="rounded-xl border border-border-subtle bg-surface p-2 text-ink-secondary shadow-card hover:border-border-strong hover:bg-surface-hover hover:text-ink-primary"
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
