import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { GlobalSearchModal } from "../common/GlobalSearchModal";

interface AppShellProps {
  pageTitle: string;
  children: ReactNode;
}

export function AppShell({ pageTitle, children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    const handleShortcut = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handleShortcut);
    return () => window.removeEventListener("keydown", handleShortcut);
  }, []);

  return (
    <div className="relative flex min-h-screen bg-canvas text-ink-primary">
      {/* Subtle fixed ambient background lighting matching the About page */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-0 overflow-hidden opacity-0 dark:opacity-100"
      >
        <div className="fn-ambient-orb absolute -right-40 top-12 h-[420px] w-[420px] rounded-full bg-[#277F78]/14 blur-[130px]" />
        <div className="absolute -left-32 bottom-10 h-[340px] w-[340px] rounded-full bg-[#277F78]/08 blur-[120px]" />
      </div>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-lg focus:bg-accent focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-white"
      >
        Skip to main content
      </a>

      <Sidebar
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((prev) => !prev)}
      />

      <div className="flex min-w-0 flex-1 flex-col bg-canvas">
        <TopBar
          pageTitle={pageTitle}
          onOpenMobileMenu={() => setMobileOpen(true)}
          onOpenSearch={() => setSearchOpen(true)}
        />
        <main
          id="main-content"
          className="mx-auto w-full max-w-[1380px] flex-1 animate-page-in px-4 py-6 sm:px-7 lg:px-9 lg:py-8"
        >
          {children}
        </main>
        <footer className="border-t border-border-subtle px-4 py-4 sm:px-7 lg:px-9">
          <div className="mx-auto flex max-w-[1380px] flex-col items-center justify-between gap-2 text-[11px] text-ink-muted sm:flex-row">
            <span>FinNews Financial Intelligence Platform</span>
            <span className="flex items-center gap-4">
              <Link to="/" className="font-medium text-ink-secondary hover:text-accent-soft hover:underline">
                About FinNews
              </Link>
              <span>Informational research only. Not investment advice.</span>
            </span>
          </div>
        </footer>
      </div>

      <GlobalSearchModal open={searchOpen} onClose={() => setSearchOpen(false)} />
    </div>
  );
}
