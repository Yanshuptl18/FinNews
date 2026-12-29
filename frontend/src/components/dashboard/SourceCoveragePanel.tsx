import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { Card } from "../ui/Card";
import { Badge, type BadgeTone } from "../ui/Badge";
import { ErrorState, LoadingSkeleton } from "../common/StateViews";
import { fetchSourceCatalog, type SourceCatalogEntry } from "../../services/sourceApi";
import { humanizeToken } from "../../utils/format";

const HEALTH_TONE: Record<SourceCatalogEntry["health_status"], BadgeTone> = {
  healthy: "success",
  degraded: "warning",
  temporarily_unavailable: "danger",
  disabled: "neutral",
  license_verification_required: "warning",
};

const HEALTH_LABEL: Record<SourceCatalogEntry["health_status"], string> = {
  healthy: "Active",
  degraded: "Degraded",
  temporarily_unavailable: "Unavailable",
  disabled: "Disabled",
  license_verification_required: "License Required",
};

export function SourceCoveragePanel() {
  const catalogQuery = useQuery({
    queryKey: ["sources", "catalog"],
    queryFn: ({ signal }) => fetchSourceCatalog(signal),
    retry: 0,
    staleTime: 60_000,
  });

  const data = catalogQuery.data;
  const indianEnabled = data?.sources.filter((s) => s.enabled && s.country === "IN") ?? [];
  const globalEnabled = data?.sources.filter((s) => s.enabled && s.country !== "IN") ?? [];
  const disabledSources = data?.sources.filter((s) => !s.enabled) ?? [];

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-accent" aria-hidden="true" />
          <h3 className="text-sm font-semibold text-ink-primary">
            Global &amp; Indian Source Coverage
          </h3>
        </div>
        {data ? (
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <Badge tone="success">{data.summary.enabled_sources} enabled</Badge>
            <Badge tone="info">{data.summary.indian_enabled_sources} India</Badge>
            <Badge tone="neutral">{data.summary.global_enabled_sources} Global</Badge>
            <Badge tone="warning">
              {data.summary.restricted_or_license_required} license-restricted
            </Badge>
          </div>
        ) : null}
      </div>

      {catalogQuery.isLoading ? (
        <LoadingSkeleton rows={3} />
      ) : catalogQuery.isError ? (
        <ErrorState error={catalogQuery.error} onRetry={() => void catalogQuery.refetch()} />
      ) : !data ? null : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div>
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              India Official Sources ({indianEnabled.length})
            </p>
            <ul className="space-y-1.5 text-xs">
              {indianEnabled.map((src) => (
                <li
                  key={src.source_id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-border-subtle bg-surface-elevated/40 px-2.5 py-1.5"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink-primary">{src.name}</p>
                    <p className="truncate text-[10px] text-ink-muted">
                      {humanizeToken(src.category)}
                    </p>
                  </div>
                  <Badge tone={HEALTH_TONE[src.health_status]}>
                    {HEALTH_LABEL[src.health_status]}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Global Official &amp; API Sources ({globalEnabled.length})
            </p>
            <ul className="space-y-1.5 text-xs">
              {globalEnabled.map((src) => (
                <li
                  key={src.source_id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-border-subtle bg-surface-elevated/40 px-2.5 py-1.5"
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink-primary">{src.name}</p>
                    <p className="truncate text-[10px] text-ink-muted">
                      {src.country} · {humanizeToken(src.category)}
                    </p>
                  </div>
                  <Badge tone={HEALTH_TONE[src.health_status]}>
                    {HEALTH_LABEL[src.health_status]}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
              Audited &amp; Disabled ({disabledSources.length})
            </p>
            <ul className="space-y-1.5 text-xs">
              {disabledSources.map((src) => (
                <li
                  key={src.source_id}
                  className="flex items-center justify-between gap-2 rounded-lg border border-border-subtle bg-surface-elevated/20 px-2.5 py-1.5"
                  title={src.license_notes}
                >
                  <div className="min-w-0">
                    <p className="truncate font-medium text-ink-secondary">{src.name}</p>
                    <p className="truncate text-[10px] text-ink-muted">{src.license_notes}</p>
                  </div>
                  <Badge tone={HEALTH_TONE[src.health_status]}>
                    {HEALTH_LABEL[src.health_status]}
                  </Badge>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </Card>
  );
}
