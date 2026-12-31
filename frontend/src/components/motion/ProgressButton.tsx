import { useEffect, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { AlertCircle, Check, Loader2 } from "lucide-react";

interface ProgressButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  isLoading?: boolean;
  isSuccess?: boolean;
  isError?: boolean;
  loadingLabel?: string;
  successLabel?: string;
  errorLabel?: string;
  children: ReactNode;
}

/**
 * Primary action button that smoothly transitions through honest
 * idle -> loading (indeterminate sweep) -> success/error confirmation states.
 */
export function ProgressButton({
  isLoading = false,
  isSuccess = false,
  isError = false,
  loadingLabel = "Working...",
  successLabel = "Done",
  errorLabel = "Failed",
  disabled,
  className = "",
  type = "button",
  children,
  ...props
}: ProgressButtonProps) {
  const [feedback, setFeedback] = useState<"none" | "success" | "error">("none");

  useEffect(() => {
    if (isLoading) {
      setFeedback("none");
      return;
    }
    if (isSuccess) {
      setFeedback("success");
      const timer = window.setTimeout(() => setFeedback("none"), 1800);
      return () => window.clearTimeout(timer);
    }
    if (isError) {
      setFeedback("error");
      const timer = window.setTimeout(() => setFeedback("none"), 2200);
      return () => window.clearTimeout(timer);
    }
  }, [isError, isLoading, isSuccess]);

  const visualState = isLoading ? "loading" : feedback;
  const stateClasses =
    visualState === "error"
      ? "bg-negative text-white hover:bg-negative"
      : visualState === "success"
        ? "bg-accent-strong text-white"
        : "bg-accent text-white hover:bg-accent-strong";

  return (
    <button
      type={type}
      disabled={disabled || isLoading}
      aria-busy={isLoading}
      className={`relative inline-flex h-9 items-center justify-center gap-1.5 overflow-hidden rounded-lg border border-transparent px-4 text-xs font-medium shadow-card transition-all duration-200 disabled:cursor-not-allowed disabled:opacity-55 ${stateClasses} ${className}`}
      {...props}
    >
      {isLoading ? (
        <span
          aria-hidden="true"
          className="fn-progress-sweep pointer-events-none absolute inset-y-0 left-0 w-1/3 bg-white/20"
        />
      ) : null}
      <span className="relative z-10 inline-flex items-center gap-1.5">
        {visualState === "loading" ? (
          <>
            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            <span>{loadingLabel}</span>
          </>
        ) : visualState === "success" ? (
          <>
            <Check className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{successLabel}</span>
          </>
        ) : visualState === "error" ? (
          <>
            <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{errorLabel}</span>
          </>
        ) : (
          children
        )}
      </span>
    </button>
  );
}
