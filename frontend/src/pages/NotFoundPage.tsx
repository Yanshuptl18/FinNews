import { Link } from "react-router-dom";
import { EmptyState } from "../components/common/StateViews";

export function NotFoundPage() {
  return (
    <EmptyState
      title="Page not found"
      description="The route you requested does not exist in FinNews."
      action={
        <Link
          to="/"
          className="rounded-lg bg-accent px-4 py-2 text-xs font-semibold text-white hover:bg-accent-strong"
        >
          Return to Overview
        </Link>
      }
    />
  );
}
