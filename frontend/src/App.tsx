import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { ALL_NAV_ITEMS } from "./config/navigation";
import { DashboardPage } from "./pages/DashboardPage";
import { PlannedModulePage } from "./pages/PlannedModulePage";

export function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <AppShell pageTitle="Global Dashboard">
            <DashboardPage />
          </AppShell>
        }
      />

      {ALL_NAV_ITEMS.filter((item) => item.path !== "/").map((item) => (
        <Route
          key={item.path}
          path={item.path}
          element={
            <AppShell pageTitle={item.label}>
              <PlannedModulePage item={item} />
            </AppShell>
          }
        />
      ))}

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
