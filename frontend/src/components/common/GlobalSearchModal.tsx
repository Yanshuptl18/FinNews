import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Building2, CalendarClock, FileText, Newspaper, Search, X } from "lucide-react";
import { fetchNews } from "../../services/newsApi";
import { fetchCompanies } from "../../services/companyApi";
import { fetchResearchEvents } from "../../services/eventApi";
import { fetchReports } from "../../services/reportsApi";
import { formatDateOnly } from "../../utils/format";

export function GlobalSearchModal({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const [debounced, setDebounced] = useState("");

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(input.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [input]);

  useEffect(() => {
    if (!open) {
      setInput("");
      setDebounced("");
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, onClose]);

  const enabled = open && debounced.length >= 2;

  const companiesQuery = useQuery({
    queryKey: ["global-search", "companies", debounced],
    queryFn: ({ signal }) => fetchCompanies({ q: debounced, page_size: 4 }, signal),
    enabled,
  });
  const newsQuery = useQuery({
    queryKey: ["global-search", "news", debounced],
    queryFn: ({ signal }) => fetchNews({ q: debounced, page_size: 4 }, signal),
    enabled,
  });
  const eventsQuery = useQuery({
    queryKey: ["global-search", "events", debounced],
    queryFn: ({ signal }) => fetchResearchEvents({ page_size: 20 }, signal),
    enabled,
  });
  const reportsQuery = useQuery({
    queryKey: ["global-search", "reports", debounced],
    queryFn: ({ signal }) => fetchReports({ page_size: 20 }, signal),
    enabled,
  });

  if (!open) return null;

  const lower = debounced.toLowerCase();
  const matchedEvents = (eventsQuery.data?.items ?? [])
    .filter((ev) => ev.title.toLowerCase().includes(lower) || ev.event_type.includes(lower))
    .slice(0, 4);
  const matchedReports = (reportsQuery.data?.items ?? [])
    .filter(
      (rep) =>
        rep.title.toLowerCase().includes(lower) ||
        rep.subject_label.toLowerCase().includes(lower)
    )
    .slice(0, 4);

  const isLoading =
    companiesQuery.isFetching ||
    newsQuery.isFetching ||
    eventsQuery.isFetching ||
    reportsQuery.isFetching;

  const goTo = (path: string) => {
    onClose();
    navigate(path);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-[#0b120f]/50 px-4 pt-16 backdrop-blur-[2px] sm:pt-24"
      role="dialog"
      aria-modal="true"
      aria-label="Global FinNews search"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl overflow-hidden rounded-2xl border border-border-strong bg-surface shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-border-subtle bg-surface-tint/60 px-4 py-3.5">
          <Search className="h-4 w-4 text-accent" aria-hidden="true" />
          <input
            autoFocus
            type="search"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Search companies, news headlines, events, or reports..."
            aria-label="Search query"
            className="w-full bg-transparent text-sm text-ink-primary placeholder:text-ink-muted focus:outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close search"
            className="rounded p-1 text-ink-muted hover:bg-surface-hover hover:text-ink-primary"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[65vh] overflow-y-auto p-4 text-xs">
          {debounced.length < 2 ? (
            <p className="py-6 text-center text-ink-muted">
              Type at least 2 characters to search stored FinNews data.
            </p>
          ) : isLoading ? (
            <p className="py-6 text-center text-ink-muted">Searching...</p>
          ) : (
            <div className="space-y-4">
              <section>
                <h4 className="mb-1.5 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-ink-muted">
                  <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Companies
                </h4>
                {companiesQuery.data?.items.length ? (
                  <ul className="space-y-1">
                    {companiesQuery.data.items.map((c) => (
                      <li key={c.id}>
                        <button
                          type="button"
                          onClick={() => goTo(`/companies/${c.id}`)}
                          className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left hover:bg-surface-hover"
                        >
                          <span className="font-medium text-ink-primary">
                            {c.canonical_name}
                          </span>
                          <span className="font-mono text-[11px] text-ink-muted">
                            {c.primary_ticker ?? "No ticker"}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="px-2.5 text-ink-muted">No matching companies.</p>
                )}
              </section>

              <section>
                <h4 className="mb-1.5 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-ink-muted">
                  <Newspaper className="h-3.5 w-3.5" aria-hidden="true" />
                  Financial News
                </h4>
                {newsQuery.data?.items.length ? (
                  <ul className="space-y-1">
                    {newsQuery.data.items.map((n) => (
                      <li key={n.id}>
                        <button
                          type="button"
                          onClick={() => goTo(`/news/${n.id}`)}
                          className="flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left hover:bg-surface-hover"
                        >
                          <span className="truncate font-medium text-ink-primary">{n.title}</span>
                          <span className="shrink-0 text-ink-muted">{n.publisher}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="px-2.5 text-ink-muted">No matching news documents.</p>
                )}
              </section>

              <section>
                <h4 className="mb-1.5 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-ink-muted">
                  <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
                  Events (filtered from latest 20)
                </h4>
                {matchedEvents.length ? (
                  <ul className="space-y-1">
                    {matchedEvents.map((ev) => (
                      <li key={ev.id}>
                        <button
                          type="button"
                          onClick={() => goTo(`/events/${ev.id}`)}
                          className="flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left hover:bg-surface-hover"
                        >
                          <span className="truncate font-medium text-ink-primary">{ev.title}</span>
                          <span className="shrink-0 text-ink-muted">
                            {formatDateOnly(ev.event_date)}
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="px-2.5 text-ink-muted">No matching recent events.</p>
                )}
              </section>

              <section>
                <h4 className="mb-1.5 flex items-center gap-1.5 font-semibold uppercase tracking-wider text-ink-muted">
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                  Reports (filtered from latest 20)
                </h4>
                {matchedReports.length ? (
                  <ul className="space-y-1">
                    {matchedReports.map((rep) => (
                      <li key={rep.report_uid}>
                        <button
                          type="button"
                          onClick={() => goTo(`/reports/${rep.report_uid}`)}
                          className="flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left hover:bg-surface-hover"
                        >
                          <span className="truncate font-medium text-ink-primary">
                            {rep.title}
                          </span>
                          <span className="shrink-0 text-ink-muted">{rep.report_type}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="px-2.5 text-ink-muted">No matching recent reports.</p>
                )}
              </section>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
