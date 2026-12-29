import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Clock, Loader2, RefreshCw } from "lucide-react";
import { Card } from "../ui/Card";
import { Badge, type BadgeTone } from "../ui/Badge";
import { parseApiError } from "../../services/apiClient";
import {
  fetchRefreshStatus,
  fetchStorageStatus,
  triggerManualRefresh,
} from "../../services/sourceApi";
import { formatBytes, formatDateTime } from "../../utils/format";

const STATE_META: Record<
  string,
  { label: string; tone: BadgeTone }
> = {
  ready: { label: "Ready", tone: "success" },
  running: { label: "Updating", tone: "info" },
  rate_limited: { label: "Limit Reached", tone: "warning" },
  failed: { label: "Last Run Failed", tone: "danger" },
};

export function ManualRefreshCard({ onCompleted }: { onCompleted?: () => void }) {
  const queryClient = useQueryClient();
  const [feedback, setFeedback] = useState<{ tone: "info" | "error"; text: string } | null>(null);
  const wasRunningRef = useRef(false);

  const statusQuery = useQuery({
    queryKey: ["sources", "refresh", "status"],
    queryFn: ({ signal }) => fetchRefreshStatus(signal),
    retry: 0,
    refetchInterval: (query) => (query.state.data?.is_running ? 4_000 : false),
  });

  const storageQuery = useQuery({
    queryKey: ["sources", "storage-status"],
    queryFn: ({ signal }) => fetchStorageStatus(signal),
    retry: 0,
    staleTime: 60_000,
  });

  const status = statusQuery.data;

  // Automatically refresh dashboard queries once a running update finishes.
  useEffect(() => {
    const running = Boolean(status?.is_running);
    if (wasRunningRef.current && !running) {
      void queryClient.invalidateQueries({ queryKey: ["news"] });
      void queryClient.invalidateQueries({ queryKey: ["events"] });
      void queryClient.invalidateQueries({ queryKey: ["companies"] });
      void queryClient.invalidateQueries({ queryKey: ["sources"] });
      void queryClient.invalidateQueries({ queryKey: ["intelligence"] });
      onCompleted?.();
    }
    wasRunningRef.current = running;
  }, [status?.is_running, queryClient, onCompleted]);

  const mutation = useMutation({
    mutationFn: () => triggerManualRefresh(),
    onSuccess: (res) => {
      setFeedback({ tone: "info", text: res.message });
      queryClient.setQueryData(["sources", "refresh", "status"], res.status);
    },
    onError: (err) => {
      const parsed = parseApiError(err);
      setFeedback({ tone: "error", text: parsed.message });
      void statusQuery.refetch();
    },
  });

  const isDisabled =
    mutation.isPending ||
    Boolean(status?.is_running) ||
    (status !== undefined && status.remaining_last_hour <= 0);

  const badge = STATE_META[status?.state ?? "ready"] ?? STATE_META.ready;
  const storage = storageQuery.data;
  const storageTone: BadgeTone =
    storage?.warning_level === "critical"
      ? "danger"
      : storage?.warning_level === "warning"
        ? "warning"
        : storage?.warning_level === "info"
          ? "info"
          : "neutral";

  return (
    <Card className="p-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-ink-primary">
              Public Financial Data Refresh
            </h3>
            <Badge tone={badge.tone}>{badge.label}</Badge>
            {status ? (
              <span className="font-mono text-[11px] text-ink-muted">
                {status.remaining_last_hour}/{status.global_limit_per_hour} updates left this hour
              </span>
            ) : null}
          </div>
          <p className="text-[11px] text-ink-muted">
            Daily automated ingestion runs at 02:30 UTC (08:00 IST). Shared global limit: 5 manual
            updates per hour across all visitors.
            {status?.last_successful_update_at
              ? ` Last update: ${formatDateTime(status.last_successful_update_at)}.`
              : ""}
            {status?.quota_reset_at && status.remaining_last_hour <= 0
              ? ` Quota resets ${formatDateTime(status.quota_reset_at)}.`
              : ""}
          </p>
          {storage && storage.database_size_bytes !== null && storage.usage_percent !== null ? (
            <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[11px] text-ink-muted">
              <Badge tone={storageTone}>
                DB {formatBytes(storage.database_size_bytes)} /{" "}
                {formatBytes(storage.storage_limit_bytes)} ({storage.usage_percent}%)
              </Badge>
              <span>
                Retention: News {String(storage.retention_policy_days.general_news ?? 90)}d · SEC{" "}
                {String(storage.retention_policy_days.sec_edgar ?? 730)}d · Macro &amp; companies
                preserved
              </span>
            </div>
          ) : null}
          {feedback ? (
            <p
              role="status"
              className={`flex items-center gap-1.5 pt-1 text-xs ${
                feedback.tone === "error"
                  ? "text-rose-600 dark:text-rose-400"
                  : "text-accent-strong"
              }`}
            >
              {feedback.tone === "error" ? (
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              )}
              <span>{feedback.text}</span>
            </p>
          ) : null}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {status?.is_running ? (
            <span className="inline-flex items-center gap-1 text-[11px] text-ink-muted">
              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              Checking status…
            </span>
          ) : null}
          <button
            id="btn-manual-refresh"
            type="button"
            disabled={isDisabled}
            aria-label="Update Latest Financial Data"
            onClick={() => {
              setFeedback(null);
              mutation.mutate();
            }}
            className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-accent px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-accent-strong disabled:cursor-not-allowed disabled:opacity-50"
          >
            {mutation.isPending || status?.is_running ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            Update Latest Financial Data
          </button>
        </div>
      </div>
    </Card>
  );
}
