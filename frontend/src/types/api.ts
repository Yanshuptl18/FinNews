export interface DependencyCheck {
  status: "ok" | "unavailable";
  latency_ms: number | null;
  detail: string;
}

export interface HealthSummaryResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  phase: string;
  timestamp: string;
  checks: {
    database?: DependencyCheck;
    [key: string]: DependencyCheck | undefined;
  };
}
