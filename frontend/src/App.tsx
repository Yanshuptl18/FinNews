import { Suspense, lazy } from "react";
import { Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { LoadingSkeleton } from "./components/common/StateViews";

const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const NewsPage = lazy(() =>
  import("./pages/NewsPage").then((m) => ({ default: m.NewsPage }))
);
const NewsDetailPage = lazy(() =>
  import("./pages/NewsDetailPage").then((m) => ({ default: m.NewsDetailPage }))
);
const CompaniesPage = lazy(() =>
  import("./pages/CompaniesPage").then((m) => ({ default: m.CompaniesPage }))
);
const CompanyProfilePage = lazy(() =>
  import("./pages/CompanyProfilePage").then((m) => ({ default: m.CompanyProfilePage }))
);
const CompetitorsPage = lazy(() =>
  import("./pages/CompetitorsPage").then((m) => ({ default: m.CompetitorsPage }))
);
const EventsPage = lazy(() =>
  import("./pages/EventsPage").then((m) => ({ default: m.EventsPage }))
);
const EventDetailPage = lazy(() =>
  import("./pages/EventDetailPage").then((m) => ({ default: m.EventDetailPage }))
);
const FindingsPage = lazy(() =>
  import("./pages/FindingsPage").then((m) => ({ default: m.FindingsPage }))
);
const MacroPage = lazy(() =>
  import("./pages/MacroPage").then((m) => ({ default: m.MacroPage }))
);
const AssistantPage = lazy(() =>
  import("./pages/AssistantPage").then((m) => ({ default: m.AssistantPage }))
);
const ResearchPage = lazy(() =>
  import("./pages/ResearchPage").then((m) => ({ default: m.ResearchPage }))
);
const ReportsPage = lazy(() =>
  import("./pages/ReportsPage").then((m) => ({ default: m.ReportsPage }))
);
const ReportDetailPage = lazy(() =>
  import("./pages/ReportDetailPage").then((m) => ({ default: m.ReportDetailPage }))
);
const WatchlistPage = lazy(() =>
  import("./pages/WatchlistPage").then((m) => ({ default: m.WatchlistPage }))
);
const NotFoundPage = lazy(() =>
  import("./pages/NotFoundPage").then((m) => ({ default: m.NotFoundPage }))
);
const AboutPage = lazy(() =>
  import("./pages/AboutPage").then((m) => ({ default: m.AboutPage }))
);

function RouteShell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <AppShell pageTitle={title}>
      <Suspense fallback={<LoadingSkeleton rows={5} />}>{children}</Suspense>
    </AppShell>
  );
}

export function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <Suspense fallback={<div className="min-h-screen bg-chrome" />}>
            <AboutPage />
          </Suspense>
        }
      />
      <Route path="/overview" element={<RouteShell title="Overview"><DashboardPage /></RouteShell>} />
      <Route path="/news" element={<RouteShell title="Financial News"><NewsPage /></RouteShell>} />
      <Route path="/news/:id" element={<RouteShell title="Article Provenance"><NewsDetailPage /></RouteShell>} />
      <Route path="/companies" element={<RouteShell title="Companies"><CompaniesPage /></RouteShell>} />
      <Route path="/companies/:companyId" element={<RouteShell title="Company Intelligence"><CompanyProfilePage /></RouteShell>} />
      <Route path="/competitors" element={<RouteShell title="Competitor Analysis"><CompetitorsPage /></RouteShell>} />
      <Route path="/events" element={<RouteShell title="Events"><EventsPage /></RouteShell>} />
      <Route path="/events/:eventId" element={<RouteShell title="Event Detail"><EventDetailPage /></RouteShell>} />
      <Route path="/risks" element={<RouteShell title="Risk Intelligence"><FindingsPage mode="risk" /></RouteShell>} />
      <Route path="/opportunities" element={<RouteShell title="Opportunities"><FindingsPage mode="opportunity" /></RouteShell>} />
      <Route path="/macro" element={<RouteShell title="Macroeconomic Intelligence"><MacroPage /></RouteShell>} />
      <Route path="/assistant" element={<RouteShell title="AI Research Assistant"><AssistantPage /></RouteShell>} />
      <Route path="/research" element={<RouteShell title="Unified Research"><ResearchPage /></RouteShell>} />
      <Route path="/reports" element={<RouteShell title="Research Reports"><ReportsPage /></RouteShell>} />
      <Route path="/reports/:reportId" element={<RouteShell title="Report Viewer"><ReportDetailPage /></RouteShell>} />
      <Route path="/watchlist" element={<RouteShell title="Watchlist"><WatchlistPage /></RouteShell>} />
      <Route
        path="/about"
        element={
          <Suspense fallback={<div className="min-h-screen bg-chrome" />}>
            <AboutPage />
          </Suspense>
        }
      />
      <Route path="*" element={<RouteShell title="Not Found"><NotFoundPage /></RouteShell>} />
    </Routes>
  );
}

export default App;
