import { useQuery } from "@tanstack/react-query";
import { Menu, RefreshCw } from "lucide-react";
import { fetchHealthSummary } from "../../api/health";
import { Badge } from "../ui/Badge";

interface TopBarProps {
  onOpenMenu: () => void;
  pageTitle: string;
}

export function TopBar({ onOpenMenu, pageTitle }: TopBarProps) {
  const { data, isError, isFetching, refetch } = useQuery({
    queryKey: ["health-summary"],
    queryFn: fetchHealthSummary,
    retry: 0,
    refetchOnWindowFocus: false,
  });

  const apiBadge = (() => {
    if (isError) {
      return (
        <Badge variant="slate">
          <span className="h-1.5 w-1.5 rounded-full bg-slate-400" />
          API Offline
        </Badge>
      );
    }
    if (!data) {
      return (
        <Badge variant="slate">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-slate-400" />
          Checking API
        </Badge>
      );
    }
    if (data.status === "ok") {
      return (
        <Badge variant="emerald">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
          API &amp; DB Ready
        </Badge>
      );
    }
    return (
      <Badge variant="amber">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
        API Online · DB Unavailable
      </Badge>
    );
  })();

  return (
    <header className="flex h-16 shrink-0 items-center justify-between border-b border-border-subtle bg-canvas/90 px-4 backdrop-blur lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMenu}
          aria-label="Open navigation menu"
          className="rounded-lg border border-border-subtle bg-surface p-2 text-slate-300 hover:bg-surface-hover lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>
        <div className="min-w-0">
          <h1 className="truncate text-sm font-semibold text-slate-100 sm:text-base">
            {pageTitle}
          </h1>
          <p className="hidden text-[11px] text-slate-500 sm:block">
            Phase 1 Foundation · Informational research platform, not financial advice
          </p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2.5">
        {apiBadge}
        <button
          type="button"
          onClick={() => void refetch()}
          aria-label="Refresh backend status"
          className="rounded-lg border border-border-subtle bg-surface p-2 text-slate-400 transition-colors hover:bg-surface-hover hover:text-slate-100"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? "animate-spin" : ""}`} />
        </button>
      </div>
    </header>
  );
}
