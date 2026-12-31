import { Link } from "react-router-dom";
import { EmptyState } from "../components/common/StateViews";

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-lg py-10">
      <EmptyState
        title="Page not found"
        description="The page you requested does not exist in FinNews."
        action={
          <Link
            to="/overview"
            className="inline-flex h-9 items-center rounded-lg bg-accent px-4 text-xs font-medium text-white hover:bg-accent-strong"
          >
            Return to Overview
          </Link>
        }
      />
    </div>
  );
}
