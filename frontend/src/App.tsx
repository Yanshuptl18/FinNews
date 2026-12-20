import { Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { DashboardPage } from "./pages/DashboardPage";
import { NewsPage } from "./pages/NewsPage";
import { NewsDetailPage } from "./pages/NewsDetailPage";
import { CompaniesPage } from "./pages/CompaniesPage";
import { CompanyProfilePage } from "./pages/CompanyProfilePage";
import { CompetitorsPage } from "./pages/CompetitorsPage";
import { EventsPage } from "./pages/EventsPage";
import { EventDetailPage } from "./pages/EventDetailPage";
import { FindingsPage } from "./pages/FindingsPage";
import { MacroPage } from "./pages/MacroPage";
import { AssistantPage } from "./pages/AssistantPage";
import { ResearchPage } from "./pages/ResearchPage";
import { ReportsPage } from "./pages/ReportsPage";
import { ReportDetailPage } from "./pages/ReportDetailPage";
import { WatchlistPage } from "./pages/WatchlistPage";
import { NotFoundPage } from "./pages/NotFoundPage";

export function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <AppShell pageTitle="Overview">
            <DashboardPage />
          </AppShell>
        }
      />
      <Route
        path="/news"
        element={
          <AppShell pageTitle="Financial News">
            <NewsPage />
          </AppShell>
        }
      />
      <Route
        path="/news/:id"
        element={
          <AppShell pageTitle="Article Provenance">
            <NewsDetailPage />
          </AppShell>
        }
      />
      <Route
        path="/companies"
        element={
          <AppShell pageTitle="Companies">
            <CompaniesPage />
          </AppShell>
        }
      />
      <Route
        path="/companies/:companyId"
        element={
          <AppShell pageTitle="Company Intelligence">
            <CompanyProfilePage />
          </AppShell>
        }
      />
      <Route
        path="/competitors"
        element={
          <AppShell pageTitle="Competitor Analysis">
            <CompetitorsPage />
          </AppShell>
        }
      />
      <Route
        path="/events"
        element={
          <AppShell pageTitle="Events">
            <EventsPage />
          </AppShell>
        }
      />
      <Route
        path="/events/:eventId"
        element={
          <AppShell pageTitle="Event Detail">
            <EventDetailPage />
          </AppShell>
        }
      />
      <Route
        path="/risks"
        element={
          <AppShell pageTitle="Risk Intelligence">
            <FindingsPage mode="risk" />
          </AppShell>
        }
      />
      <Route
        path="/opportunities"
        element={
          <AppShell pageTitle="Opportunities">
            <FindingsPage mode="opportunity" />
          </AppShell>
        }
      />
      <Route
        path="/macro"
        element={
          <AppShell pageTitle="Macroeconomic Intelligence">
            <MacroPage />
          </AppShell>
        }
      />
      <Route
        path="/assistant"
        element={
          <AppShell pageTitle="AI Research Assistant">
            <AssistantPage />
          </AppShell>
        }
      />
      <Route
        path="/research"
        element={
          <AppShell pageTitle="Unified Research">
            <ResearchPage />
          </AppShell>
        }
      />
      <Route
        path="/reports"
        element={
          <AppShell pageTitle="Research Reports">
            <ReportsPage />
          </AppShell>
        }
      />
      <Route
        path="/reports/:reportId"
        element={
          <AppShell pageTitle="Report Viewer">
            <ReportDetailPage />
          </AppShell>
        }
      />
      <Route
        path="/watchlist"
        element={
          <AppShell pageTitle="Watchlist">
            <WatchlistPage />
          </AppShell>
        }
      />
      <Route
        path="*"
        element={
          <AppShell pageTitle="Not Found">
            <NotFoundPage />
          </AppShell>
        }
      />
    </Routes>
  );
}

export default App;
