import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";

vi.mock("./api/health", () => ({
  fetchHealthSummary: vi.fn().mockRejectedValue(new Error("offline in unit test")),
}));

function renderApp(initialRoute = "/") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialRoute]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("FinNews Phase 1 Shell", () => {
  it("opens directly to the Global Dashboard without a login screen", async () => {
    renderApp("/");
    expect(screen.getByText("FinNews")).toBeInTheDocument();
    expect(
      screen.getByText("Real-Time Global Financial Intelligence & AI Research Platform")
    ).toBeInTheDocument();
    expect(screen.getByText("No Login")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /sign in|log in/i })).not.toBeInTheDocument();
    expect(await screen.findByText(/API Offline/i)).toBeInTheDocument();
  });

  it("clearly labels unimplemented modules as planned", () => {
    renderApp("/research/assistant");
    expect(screen.getByText(/Scheduled for Phase 5–6/i)).toBeInTheDocument();
    expect(screen.getByText(/Not Yet Implemented/i)).toBeInTheDocument();
  });
});
