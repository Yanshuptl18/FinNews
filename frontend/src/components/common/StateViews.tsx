import type { ReactNode } from "react";
import { AlertCircle, Info, Inbox, RefreshCw } from "lucide-react";
import { Badge, type BadgeTone } from "../ui/Badge";
import { humanizeToken } from "../../utils/format";
import { parseApiError } from "../../services/apiClient";

export function ContentReveal({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={`fn-content-handoff ${className}`}>{children}</div>;
}

export function LoadingSkeleton({
  rows = 4,
  variant = "rows",
}: {
  rows?: number;
  variant?: "rows" | "wire" | "table" | "chart" | "timeline";
}) {
  if (variant === "wire") {
    return (
      <div className="divide-y divide-border-subtle" role="status" aria-live="polite" aria-label="Loading articles">
        {Array.from({ length: rows }).map((_, idx) => (
          <div key={idx} className="space-y-2.5 py-4 first:pt-0 last:pb-0">
            <div className="flex items-center justify-between gap-4">
              <div className="fn-skeleton h-3 w-44 rounded" />
              <div className="fn-skeleton h-5 w-24 rounded-md" />
            </div>
            <div className="fn-skeleton h-4 w-5/6 rounded" />
            <div className="fn-skeleton h-3 w-2/3 rounded" />
          </div>
        ))}
        <span className="sr-only">Loading...</span>
      </div>
    );
  }

  if (variant === "table") {
    return (
      <div className="overflow-hidden rounded-xl border border-border-subtle bg-surface" role="status" aria-live="polite" aria-label="Loading table">
        <div className="fn-skeleton h-10 w-full border-b border-border-subtle opacity-60" />
        <div className="divide-y divide-border-subtle px-5">
          {Array.from({ length: rows }).map((_, idx) => (
            <div key={idx} className="flex items-center justify-between gap-4 py-3.5">
              <div className="fn-skeleton h-4 w-44 rounded" />
              <div className="fn-skeleton h-5 w-16 rounded-md" />
              <div className="hidden fn-skeleton h-3.5 w-28 rounded sm:block" />
              <div className="hidden fn-skeleton h-3.5 w-20 rounded md:block" />
              <div className="fn-skeleton h-7 w-16 rounded-md" />
            </div>
          ))}
        </div>
        <span className="sr-only">Loading...</span>
      </div>
    );
  }

  if (variant === "chart") {
    return (
      <div className="space-y-4" role="status" aria-live="polite" aria-label="Loading chart">
        <div className="fn-skeleton h-2 w-full rounded-full" />
        <div className="grid grid-cols-3 gap-3">
          <div className="fn-skeleton h-10 rounded-lg" />
          <div className="fn-skeleton h-10 rounded-lg" />
          <div className="fn-skeleton h-10 rounded-lg" />
        </div>
        <div className="fn-skeleton h-48 w-full rounded-lg" />
        <span className="sr-only">Loading...</span>
      </div>
    );
  }

  if (variant === "timeline") {
    return (
      <div className="space-y-4 border-l border-border-subtle pl-5" role="status" aria-live="polite" aria-label="Loading timeline">
        {Array.from({ length: rows }).map((_, idx) => (
          <div key={idx} className="space-y-2 rounded-lg border border-border-subtle bg-surface-tint/40 p-3.5">
            <div className="flex items-center justify-between gap-3">
              <div className="fn-skeleton h-4 w-28 rounded-md" />
              <div className="fn-skeleton h-3 w-20 rounded" />
            </div>
            <div className="fn-skeleton h-4 w-3/4 rounded" />
          </div>
        ))}
        <span className="sr-only">Loading...</span>
      </div>
    );
  }

  return (
    <div className="space-y-3" role="status" aria-live="polite" aria-label="Loading content">
      {Array.from({ length: rows }).map((_, idx) => (
        <div
          key={idx}
          className="fn-skeleton h-14 w-full rounded-xl border border-border-subtle"
        />
      ))}
      <span className="sr-only">Loading...</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="fn-content-handoff flex flex-col items-center justify-center rounded-xl border border-dashed border-border-strong bg-surface-tint/60 px-6 py-12 text-center">
      <div className="mb-3 rounded-lg border border-border-subtle bg-surface p-2.5 text-ink-muted shadow-card">
        <Inbox className="h-5 w-5" aria-hidden="true" />
      </div>
      <h3 className="text-sm font-semibold text-ink-primary">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-ink-muted">{description}</p>
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}

export function ErrorState({
  error,
  title = "Unable to load data",
  onRetry,
}: {
  error: unknown;
  title?: string;
  onRetry?: () => void;
}) {
  const info = parseApiError(error);
  return (
    <div
      role="alert"
      className="fn-content-handoff flex flex-col gap-3 rounded-xl border border-negative-border bg-negative-muted p-4 text-sm text-ink-primary sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-negative-soft" aria-hidden="true" />
        <div>
          <p className="text-[13px] font-semibold">{title}</p>
          <p className="mt-0.5 text-xs text-ink-secondary">{info.message}</p>
          {info.statusCode ? (
            <p className="mt-1 font-mono text-[11px] text-ink-muted">
              HTTP {info.statusCode} · {info.code}
            </p>
          ) : null}
        </div>
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-medium text-ink-primary shadow-card hover:bg-surface-tint"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function DisclaimerBanner({ text }: { text: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-border-subtle bg-surface-tint px-3.5 py-2.5 text-xs leading-relaxed text-ink-muted">
      <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent-soft" aria-hidden="true" />
      <p>{text}</p>
    </div>
  );
}

export function CompletenessBadge({ value }: { value: string }) {
  const tone: BadgeTone =
    value === "permitted_full_text"
      ? "success"
      : value === "snippet_only"
        ? "info"
        : "neutral";
  return <Badge tone={tone}>{humanizeToken(value)}</Badge>;
}

export function ConfidenceBadge({ value }: { value: string }) {
  const tone: BadgeTone =
    value === "strong_evidence"
      ? "success"
      : value === "moderate_evidence"
        ? "info"
        : value === "limited_evidence"
          ? "warning"
          : "neutral";
  return <Badge tone={tone}>{humanizeToken(value)}</Badge>;
}

export function ImpactBadge({ value }: { value: string }) {
  const tone: BadgeTone =
    value === "potentially_positive"
      ? "success"
      : value === "potentially_negative"
        ? "danger"
        : value === "mixed"
          ? "warning"
          : "neutral";
  return <Badge tone={tone}>{humanizeToken(value)}</Badge>;
}
