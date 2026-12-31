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
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-chrome-border bg-chrome px-4 text-chrome-ink sm:px-7 lg:px-9">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="rounded-lg border border-chrome-border bg-chrome-surface p-1.5 text-chrome-muted hover:text-chrome-ink lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>
        <div className="flex min-w-0 items-center gap-2 text-xs">
          <span className="hidden text-chrome-muted sm:inline">FinNews</span>
          <span className="hidden text-chrome-border sm:inline" aria-hidden="true">
            /
          </span>
          <h1 className="truncate text-sm font-semibold tracking-tight text-chrome-ink">
            {pageTitle}
          </h1>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onOpenSearch}
          aria-label="Open global search"
          className="inline-flex h-8 items-center gap-2.5 rounded-lg border border-chrome-border bg-chrome-surface px-2.5 text-xs text-chrome-muted hover:border-[#415048] hover:text-chrome-ink sm:min-w-[210px] sm:justify-between sm:px-3"
        >
          <span className="inline-flex items-center gap-2">
            <Search className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">Search companies, news...</span>
          </span>
          <kbd className="hidden rounded border border-chrome-border bg-chrome px-1.5 py-0.5 font-mono text-[10px] font-medium text-chrome-muted md:inline">
            Ctrl K
          </kbd>
        </button>

        <Link
          to="/watchlist"
          aria-label={`Open watchlist (${watchlistItems.length} saved)`}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-chrome-border bg-chrome-surface px-2.5 text-xs font-medium text-chrome-ink hover:border-[#415048]"
        >
          <Bookmark className="h-3.5 w-3.5 text-[#4aa988]" aria-hidden="true" />
          <span className="hidden md:inline">Watchlist</span>
          <span className="rounded bg-chrome px-1.5 py-0.5 font-mono text-[10px] font-semibold text-chrome-ink">
            {watchlistItems.length}
          </span>
        </Link>

        <button
          type="button"
          onClick={toggleTheme}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          title={`Switch to ${theme === "dark" ? "light" : "dark"} appearance`}
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-chrome-border bg-chrome-surface text-chrome-muted hover:border-[#415048] hover:text-chrome-ink"
        >
          {theme === "dark" ? (
            <Sun className="h-3.5 w-3.5" aria-hidden="true" />
          ) : (
            <Moon className="h-3.5 w-3.5" aria-hidden="true" />
          )}
        </button>
      </div>
    </header>
  );
}
