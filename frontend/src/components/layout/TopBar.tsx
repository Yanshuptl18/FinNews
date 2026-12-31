import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, Menu, Moon, Search, Sun } from "lucide-react";
import { useThemeContext, useWatchlistContext } from "../../app/appContexts";
import { useReducedMotion } from "../../hooks/useMotion";

interface TopBarProps {
  pageTitle: string;
  onOpenMobileMenu: () => void;
  onOpenSearch: () => void;
}

export function TopBar({ pageTitle, onOpenMobileMenu, onOpenSearch }: TopBarProps) {
  const { theme, toggleTheme } = useThemeContext();
  const { items: watchlistItems } = useWatchlistContext();
  const reduced = useReducedMotion();
  const [searchFocused, setSearchFocused] = useState(false);
  const [squashKey, setSquashKey] = useState(0);

  useEffect(() => {
    if (reduced) return;
    setSquashKey((k) => k + 1);
  }, [theme, reduced]);

  const isDark = theme === "dark";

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
        {/* Search Expand control: widens smoothly on hover/focus */}
        <button
          type="button"
          onClick={onOpenSearch}
          onMouseEnter={() => setSearchFocused(true)}
          onMouseLeave={() => setSearchFocused(false)}
          onFocus={() => setSearchFocused(true)}
          onBlur={() => setSearchFocused(false)}
          aria-label="Open global search"
          className={`inline-flex h-8 items-center justify-between gap-2.5 overflow-hidden rounded-lg border bg-chrome-surface px-2.5 text-xs transition-all duration-200 ease-out sm:px-3 ${
            searchFocused
              ? "border-accent text-chrome-ink sm:w-[270px]"
              : "border-chrome-border text-chrome-muted hover:border-border-strong hover:text-chrome-ink sm:w-[196px]"
          }`}
        >
          <span className="inline-flex min-w-0 items-center gap-2">
            <Search
              className={`h-3.5 w-3.5 shrink-0 transition-colors ${
                searchFocused ? "text-accent-soft" : "text-chrome-muted"
              }`}
              aria-hidden="true"
            />
            <span className="hidden truncate sm:inline">
              {searchFocused ? "Search companies, news, reports..." : "Search..."}
            </span>
          </span>
          <kbd className="hidden shrink-0 rounded border border-chrome-border bg-chrome px-1.5 py-0.5 font-mono text-[10px] font-medium text-chrome-muted md:inline">
            Ctrl K
          </kbd>
        </button>

        <Link
          to="/watchlist"
          aria-label={`Open watchlist (${watchlistItems.length} saved)`}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-chrome-border bg-chrome-surface px-2.5 text-xs font-medium text-chrome-ink transition-colors hover:border-accent"
        >
          <Bookmark className="h-3.5 w-3.5 text-accent-soft" aria-hidden="true" />
          <span className="hidden md:inline">Watchlist</span>
          <span className="rounded bg-chrome px-1.5 py-0.5 font-mono text-[10px] font-semibold text-chrome-ink">
            {watchlistItems.length}
          </span>
        </Link>

        {/* Theme Switch with Toggle Squash animation */}
        <button
          type="button"
          onClick={toggleTheme}
          aria-label={`Switch to ${isDark ? "light" : "dark"} mode`}
          title={`Switch to ${isDark ? "light" : "dark"} appearance`}
          className="relative inline-flex h-8 w-14 shrink-0 items-center rounded-full border border-chrome-border bg-chrome-surface p-1 transition-colors hover:border-accent"
        >
          <span
            key={squashKey}
            className={`inline-flex h-6 w-6 items-center justify-center rounded-full shadow-sm transition-transform duration-200 ease-out ${
              isDark
                ? "translate-x-6 bg-[#277F78] text-[#F2F6F6]"
                : "translate-x-0 bg-[#155B52] text-[#FFFFFF]"
            } ${!reduced && squashKey > 1 ? "fn-toggle-squash" : ""}`}
          >
            {isDark ? (
              <Moon className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <Sun className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </span>
        </button>
      </div>
    </header>
  );
}
