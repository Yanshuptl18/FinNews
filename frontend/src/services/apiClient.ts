import axios from "axios";
import type { ApiErrorInfo } from "../types/common";

const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();

// In local dev without VITE_API_BASE_URL, Vite proxies /api to http://127.0.0.1:8000.
export const apiClient = axios.create({
  baseURL: configuredBaseUrl && configuredBaseUrl.length > 0 ? configuredBaseUrl : "",
  timeout: 30_000,
  headers: {
    Accept: "application/json",
  },
});

export function parseApiError(error: unknown): ApiErrorInfo {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status ?? null;
    const data: unknown = error.response?.data;
    let code = "request_failed";
    let message = error.message || "Unable to reach the FinNews backend.";

    if (data && typeof data === "object") {
      const record = data as Record<string, unknown>;
      if (record.error && typeof record.error === "object") {
        const inner = record.error as Record<string, unknown>;
        if (typeof inner.code === "string") code = inner.code;
        if (typeof inner.message === "string") message = inner.message;
      } else if (typeof record.detail === "string") {
        message = record.detail;
      }
    }

    if (status === 429) {
      return {
        statusCode: 429,
        code: "rate_limit_exceeded",
        message: message || "Rate limit reached. Please wait a moment and retry.",
        isRateLimited: true,
        isNetworkError: false,
      };
    }

    if (!error.response) {
      return {
        statusCode: null,
        code: error.code === "ECONNABORTED" ? "timeout" : "network_error",
        message:
          error.code === "ECONNABORTED"
            ? "The request timed out. The backend may be starting up or unreachable."
            : "Cannot connect to the FinNews API server.",
        isRateLimited: false,
        isNetworkError: true,
      };
    }

    return {
      statusCode: status,
      code,
      message,
      isRateLimited: false,
      isNetworkError: false,
    };
  }

  return {
    statusCode: null,
    code: "unexpected_error",
    message: error instanceof Error ? error.message : "An unexpected error occurred.",
    isRateLimited: false,
    isNetworkError: false,
  };
}
