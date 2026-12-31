import { useRef, useState, type MouseEvent } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  Bot,
  Building2,
  CalendarClock,
  FileText,
  GitCompareArrows,
  Globe2,
  Newspaper,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { ExplodedArchitecture3D } from "../components/about/ExplodedArchitecture3D";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { VelocityTilt } from "../components/motion/VelocityTilt";
import { useCanHover, useReducedMotion } from "../hooks/useMotion";
import { useSectionScrollProgress, useWindowScrollY } from "../hooks/useScrollProgress";

const CAPABILITIES = [
  {
    title: "Financial News Explorer",
    description: "Search ingested market coverage and regulatory filings with provenance links.",
    path: "/news",
    icon: Newspaper,
  },
  {
    title: "Company Intelligence",
    description: "Inspect extracted metrics, sentiment trends, risks, and linked disclosures.",
    path: "/companies",
    icon: Building2,
  },
  {
    title: "Competitor Analysis",
    description: "Compare companies side by side with strict period, currency, and unit checks.",
    path: "/competitors",
    icon: GitCompareArrows,
  },
  {
    title: "Event Timelines",
    description: "Track clustered corporate, legal, and macroeconomic events across time.",
    path: "/events",
    icon: CalendarClock,
  },
  {
    title: "Risk & Opportunity Screeners",
    description: "Review evidence-backed risk and opportunity signals per company.",
    path: "/risks",
    icon: AlertTriangle,
  },
  {
    title: "Macroeconomic Intelligence",
    description: "Explore official World Bank and FRED series without filling missing data.",
    path: "/macro",
    icon: Globe2,
  },
  {
    title: "Research Assistant",
    description: "Ask questions and get structured answers tied to verified source passages.",
    path: "/assistant",
    icon: Bot,
  },
  {
    title: "Unified Research & Reports",
    description: "Coordinate multi-step research and save printable, citation-backed reports.",
    path: "/reports",
    icon: FileText,
  },
];

const STACK = [
  { layer: "Frontend", tools: "React, Vite, TypeScript, Tailwind CSS, Recharts, TanStack Query" },
  { layer: "Backend", tools: "Python, FastAPI, SQLAlchemy 2, Alembic" },
  { layer: "Database & Search", tools: "Neon PostgreSQL, pgvector (HNSW), BM25 sparse index" },
  { layer: "AI & Retrieval", tools: "Adaptive hybrid RRF, Gemini cloud APIs (free tier)" },
  { layer: "Hosting & Automation", tools: "Vercel, Render, GitHub Actions" },
];

const PROBLEMS = [
  {
    before: "Scattered filings and headlines",
    after: "One searchable timeline linked by company and event.",
  },
  {
    before: "Unsupported summaries",
    after: "Every claim tied back to retrieved evidence and original publishers.",
  },
  {
    before: "Confident guesses on thin data",
    after: "Explicit abstention, contradiction notices, and honest missing-value gaps.",
  },
];

function FinNewsEmblem() {
  return (
    <svg width="26" height="26" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#18221E" />
      <rect
        x="0.75"
        y="0.75"
        width="30.5"
        height="30.5"
        rx="7.25"
        stroke="#303B35"
        strokeWidth="1.25"
      />
      <rect x="8.5" y="18" width="3.2" height="6" rx="1" fill="#68756D" />
      <rect x="14.4" y="13.5" width="3.2" height="10.5" rx="1" fill="#F5F7F5" />
      <rect x="20.3" y="8" width="3.2" height="16" rx="1" fill="#176B50" />
    </svg>
  );
}

export function AboutPage() {
  const scrollY = useWindowScrollY(900);
  const reduced = useReducedMotion();
  const canHover = useCanHover();
  const narrativeRef = useRef<HTMLElement>(null);
  const narrativeProgress = useSectionScrollProgress(narrativeRef);
  const [heroTilt, setHeroTilt] = useState({ rx: 0, ry: 0 });

  const heroParallax = reduced ? 0 : scrollY;
  const heroOpacity = reduced ? 1 : Math.max(0.2, 1 - heroParallax / 760);

  const handleHeroMove = (e: MouseEvent<HTMLElement>) => {
    if (reduced || !canHover) return;
    const x = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * 2;
    const y = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * 2;
    setHeroTilt({ rx: -y * 7, ry: x * 9 });
  };

  return (
    <div className="min-h-screen overflow-x-clip bg-chrome text-chrome-ink">
      {/* Minimal Floating Top Navigation */}
      <header className="fixed inset-x-0 top-0 z-40 border-b border-chrome-border/70 bg-chrome/85 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-[1320px] items-center justify-between px-5 sm:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <FinNewsEmblem />
            <span className="text-[15px] font-semibold tracking-tight text-chrome-ink">
              FinNews
            </span>
          </Link>

          <nav aria-label="About page navigation" className="hidden items-center gap-6 text-xs md:flex">
            <a href="#why" className="text-chrome-muted hover:text-chrome-ink">
              Why FinNews
            </a>
            <a href="#architecture" className="text-chrome-muted hover:text-chrome-ink">
              Architecture
            </a>
            <a href="#capabilities" className="text-chrome-muted hover:text-chrome-ink">
              Capabilities
            </a>
            <a href="#stack" className="text-chrome-muted hover:text-chrome-ink">
              Technology
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            <Link
              to="/assistant"
              className="hidden h-8 items-center rounded-lg border border-chrome-border bg-chrome-surface px-3 text-xs font-medium text-chrome-ink hover:border-[#415048] sm:inline-flex"
            >
              Assistant
            </Link>
            <Link
              to="/"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-accent px-3.5 text-xs font-medium text-white hover:bg-accent-strong"
            >
              Open App
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </header>

      <main>
        {/* 1. Full-Bleed Low-Key 3D Hero */}
        <section
          onMouseMove={handleHeroMove}
          className="relative flex min-h-[100svh] items-center justify-center overflow-hidden border-b border-chrome-border bg-chrome px-5 pt-20 sm:px-8"
        >
          {/* Distant blurred depth-of-field ambient planes */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0"
            style={{
              transform: `translate3d(0, ${(heroParallax * 0.14).toFixed(1)}px, 0)`,
            }}
          >
            <div className="absolute -left-24 top-1/4 h-[380px] w-[380px] rounded-full bg-[#176b50]/18 blur-[120px]" />
            <div className="absolute -right-28 bottom-12 h-[340px] w-[420px] rounded-full bg-[#176b50]/12 blur-[120px]" />
          </div>

          {/* Perspective architectural hairline floor */}
          <div
            aria-hidden="true"
            className="fn-scene-grid pointer-events-none absolute inset-x-0 bottom-[-140px] h-[520px] opacity-35"
            style={{
              transform: `perspective(900px) rotateX(68deg) translate3d(0, ${(heroParallax * 0.2).toFixed(1)}px, 0)`,
              maskImage: "linear-gradient(to top, rgba(0,0,0,0.9), transparent 85%)",
              WebkitMaskImage: "linear-gradient(to top, rgba(0,0,0,0.9), transparent 85%)",
            }}
          />

          {/* Subtle oversized background typography integrated into the scene */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 top-1/2 -translate-y-1/2 select-none text-center font-semibold tracking-[-0.06em] text-chrome-ink/[0.03]"
            style={{
              fontSize: "clamp(5.5rem, 20vw, 18rem)",
              transform: `translate3d(0, calc(-50% + ${(heroParallax * 0.22).toFixed(1)}px), 0)`,
            }}
          >
            FINNEWS
          </div>

          {/* Foreground sharp content + 3D architectural glass emblem */}
          <div
            className="relative z-10 mx-auto grid w-full max-w-[1240px] grid-cols-1 items-center gap-12 lg:grid-cols-12"
            style={{
              opacity: heroOpacity,
              transform: `translate3d(0, ${(heroParallax * -0.06).toFixed(1)}px, 0)`,
            }}
          >
            <div className="space-y-6 lg:col-span-7">
              <p className="inline-flex items-center gap-2 rounded-full border border-chrome-border bg-chrome-surface/80 px-3.5 py-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#6cd0ad]">
                Global Financial Intelligence
              </p>

              <h1
                className="font-semibold leading-[1.04] tracking-[-0.035em] text-chrome-ink"
                style={{ fontSize: "clamp(2.5rem, 5.8vw, 4.75rem)" }}
              >
                Evidence before
                <br />
                every conclusion.
              </h1>

              <p className="max-w-xl text-base leading-relaxed text-chrome-muted sm:text-[17px]">
                FinNews brings together official regulatory filings, global financial news, and
                economic series into one calm research platform backed by verifiable citations.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <MagneticWrapper>
                  <Link
                    to="/"
                    className="inline-flex h-11 items-center gap-2 rounded-lg bg-accent px-6 text-sm font-medium text-white shadow-card hover:bg-accent-strong"
                  >
                    Open Platform
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </MagneticWrapper>
                <a
                  href="#architecture"
                  className="inline-flex h-11 items-center gap-2 rounded-lg border border-chrome-border bg-chrome-surface px-5 text-sm font-medium text-chrome-ink hover:border-[#415048]"
                >
                  Explore Architecture
                </a>
              </div>
            </div>

            {/* Subtle 3D Layered Glass Monolith */}
            <div className="hidden lg:col-span-5 lg:flex lg:justify-center">
              <div
                className="relative h-[340px] w-[300px]"
                style={{ perspective: "1200px" }}
                aria-hidden="true"
              >
                <div
                  className="relative h-full w-full"
                  style={{
                    transformStyle: "preserve-3d",
                    transform: `rotateX(${(12 + heroTilt.rx).toFixed(2)}deg) rotateY(${(-18 + heroTilt.ry).toFixed(2)}deg)`,
                    transition: reduced ? "none" : "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)",
                  }}
                >
                  {/* Back soft plane */}
                  <div
                    className="absolute inset-0 rounded-2xl border border-chrome-border/50 bg-[#18221e]/55 backdrop-blur-[2px]"
                    style={{ transform: "translateZ(-56px) translate(-22px, 20px)" }}
                  />
                  {/* Mid plane */}
                  <div
                    className="absolute inset-0 rounded-2xl border border-chrome-border bg-chrome-surface/80 p-6"
                    style={{ transform: "translateZ(-18px) translate(-8px, 8px)" }}
                  />
                  {/* Front glass card */}
                  <div
                    className="absolute inset-0 flex flex-col justify-between rounded-2xl border border-[#2e8b6c]/45 bg-chrome/95 p-6 shadow-modal"
                    style={{ transform: "translateZ(26px)" }}
                  >
                    <div className="flex items-center justify-between">
                      <FinNewsEmblem />
                      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#6cd0ad]">
                        Cited Research
                      </span>
                    </div>

                    <div className="space-y-3">
                      <div className="h-2 w-24 rounded-full bg-[#176b50]" />
                      <div className="space-y-1.5">
                        <div className="h-2 w-full rounded bg-chrome-surface" />
                        <div className="h-2 w-5/6 rounded bg-chrome-surface" />
                        <div className="h-2 w-2/3 rounded bg-chrome-surface" />
                      </div>
                      <div className="grid grid-cols-3 gap-2 pt-2">
                        <div className="rounded-lg border border-chrome-border bg-chrome-surface/80 p-2.5">
                          <span className="block h-1.5 w-8 rounded bg-[#4aa988]" />
                          <span className="mt-2 block h-3 w-10 rounded bg-chrome-border" />
                        </div>
                        <div className="rounded-lg border border-chrome-border bg-chrome-surface/80 p-2.5">
                          <span className="block h-1.5 w-8 rounded bg-[#68756d]" />
                          <span className="mt-2 block h-3 w-10 rounded bg-chrome-border" />
                        </div>
                        <div className="rounded-lg border border-chrome-border bg-chrome-surface/80 p-2.5">
                          <span className="block h-1.5 w-8 rounded bg-[#4aa988]" />
                          <span className="mt-2 block h-3 w-10 rounded bg-chrome-border" />
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center justify-between border-t border-chrome-border pt-3 font-mono text-[10px] text-chrome-muted">
                      <span>SEC / RBI / World Bank</span>
                      <span className="text-[#6cd0ad]">Verified</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Tasteful Scroll Indicator */}
          <a
            href="#why"
            aria-label="Scroll to learn more about FinNews"
            className="absolute bottom-7 left-1/2 flex -translate-x-1/2 flex-col items-center gap-2 text-[10px] font-medium uppercase tracking-[0.16em] text-chrome-muted hover:text-chrome-ink"
          >
            <span>Scroll</span>
            <ArrowDown className="fn-scroll-cue h-3.5 w-3.5 text-[#4aa988]" aria-hidden="true" />
          </a>
        </section>

        {/* 2. Soft White Editorial Contrast Band: What / Why / Problems Solved */}
        <section
          id="why"
          ref={narrativeRef}
          className="relative overflow-hidden bg-canvas px-5 py-24 text-ink-primary sm:px-8 lg:py-32"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-10 top-10 select-none font-semibold tracking-[-0.06em] text-ink-primary/[0.035]"
            style={{
              fontSize: "clamp(4rem, 13vw, 11rem)",
              transform: reduced
                ? undefined
                : `translate3d(${((narrativeProgress - 0.5) * -40).toFixed(1)}px, 0, 0)`,
            }}
          >
            EVIDENCE
          </div>

          <div className="relative mx-auto max-w-[1240px] space-y-16">
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-12">
              <div className="lg:col-span-5">
                <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-accent-soft">
                  What Is FinNews
                </p>
                <h2 className="mt-2 text-3xl font-semibold leading-tight tracking-tight text-ink-primary sm:text-4xl">
                  Built for calm, traceable financial research.
                </h2>
              </div>
              <div className="space-y-4 text-[15px] leading-7 text-ink-secondary lg:col-span-7">
                <p>
                  Financial news moves quickly, and most tools either bury you in raw links or
                  generate confident summaries without showing where claims came from.
                </p>
                <p>
                  FinNews was built as an independent research platform to solve that gap. It
                  collects public financial sources, links records to canonical companies and
                  events, keeps missing values honest, and attaches original publisher citations
                  to every generated insight.
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-6 border-t border-border-subtle pt-12 md:grid-cols-3">
              {PROBLEMS.map((item, idx) => (
                <div key={item.before} className="space-y-2.5">
                  <span className="font-mono text-xs font-semibold text-accent-soft">
                    0{idx + 1}
                  </span>
                  <p className="text-xs font-medium text-ink-muted line-through decoration-border-strong">
                    {item.before}
                  </p>
                  <p className="text-base font-medium leading-snug text-ink-primary">
                    {item.after}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 3. Low-Key Dark Exploded 3D Architecture Section */}
        <section
          id="architecture"
          className="fn-lowkey-panel border-y border-chrome-border px-5 py-24 sm:px-8 lg:py-32"
        >
          <div className="mx-auto max-w-[1240px]">
            <ExplodedArchitecture3D />
          </div>
        </section>

        {/* 4. Capabilities Grid (Soft White Workspace) */}
        <section
          id="capabilities"
          className="bg-canvas px-5 py-24 text-ink-primary sm:px-8 lg:py-28"
        >
          <div className="mx-auto max-w-[1240px] space-y-12">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-accent-soft">
                  Platform Capabilities
                </p>
                <h2 className="mt-1.5 text-3xl font-semibold tracking-tight text-ink-primary sm:text-4xl">
                  Every workflow in one place.
                </h2>
              </div>
              <Link
                to="/"
                className="inline-flex items-center gap-1.5 text-xs font-medium text-accent-soft hover:underline"
              >
                Open Overview <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {CAPABILITIES.map((cap) => {
                const Icon = cap.icon;
                return (
                  <VelocityTilt key={cap.title} maxTilt={2.2} className="h-full">
                    <Link
                      to={cap.path}
                      className="group flex h-full flex-col justify-between rounded-xl border border-border-subtle bg-surface p-5 shadow-card transition-colors hover:border-border-strong"
                    >
                      <div>
                        <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-accent-border bg-accent-muted text-accent-soft">
                          <Icon className="h-4 w-4" aria-hidden="true" />
                        </span>
                        <h3 className="mt-4 text-sm font-semibold text-ink-primary group-hover:text-accent-soft">
                          {cap.title}
                        </h3>
                        <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">
                          {cap.description}
                        </p>
                      </div>
                      <span className="mt-5 inline-flex items-center gap-1 text-[11px] font-medium text-ink-secondary group-hover:text-accent-soft">
                        Open <ArrowUpRight className="h-3 w-3" aria-hidden="true" />
                      </span>
                    </Link>
                  </VelocityTilt>
                );
              })}
            </div>
          </div>
        </section>

        {/* 5. How the Research System Works + Tech Stack */}
        <section
          id="stack"
          className="border-t border-chrome-border bg-chrome px-5 py-24 text-chrome-ink sm:px-8 lg:py-28"
        >
          <div className="mx-auto max-w-[1240px] space-y-20">
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-12">
              <div className="space-y-3 lg:col-span-4">
                <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[#4aa988]">
                  How Research Works
                </p>
                <h2 className="text-2xl font-semibold tracking-tight text-chrome-ink sm:text-3xl">
                  Retrieval first. Generation second.
                </h2>
                <p className="text-sm leading-relaxed text-chrome-muted">
                  Answers are never generated from memory alone. If stored sources do not support
                  a claim, FinNews abstains rather than guessing.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 lg:col-span-8">
                {[
                  {
                    step: "01",
                    title: "Retrieve",
                    body: "Hybrid dense vector and BM25 search pull candidate passages from stored filings and news.",
                    icon: TrendingUp,
                  },
                  {
                    step: "02",
                    title: "Verify",
                    body: "Sufficiency checks score coverage and flag missing subjects or conflicting reports.",
                    icon: Sparkles,
                  },
                  {
                    step: "03",
                    title: "Cite",
                    body: "Summaries link every supported statement back to its original document and publisher.",
                    icon: FileText,
                  },
                ].map((item) => {
                  const Icon = item.icon;
                  return (
                    <div
                      key={item.step}
                      className="rounded-xl border border-chrome-border bg-chrome-surface/75 p-5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs text-[#4aa988]">{item.step}</span>
                        <Icon className="h-4 w-4 text-chrome-muted" aria-hidden="true" />
                      </div>
                      <h3 className="mt-4 text-base font-semibold text-chrome-ink">{item.title}</h3>
                      <p className="mt-1.5 text-xs leading-relaxed text-chrome-muted">
                        {item.body}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="overflow-hidden rounded-xl border border-chrome-border">
              <div className="border-b border-chrome-border bg-chrome-surface/80 px-6 py-4">
                <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[#4aa988]">
                  Technology Stack
                </p>
                <h3 className="mt-1 text-lg font-semibold text-chrome-ink">
                  Built on open-source and free-tier cloud infrastructure
                </h3>
              </div>
              <dl className="divide-y divide-chrome-border text-xs sm:text-sm">
                {STACK.map((row) => (
                  <div
                    key={row.layer}
                    className="grid grid-cols-1 gap-1 px-6 py-4 sm:grid-cols-12 sm:gap-4"
                  >
                    <dt className="font-semibold text-chrome-ink sm:col-span-4">{row.layer}</dt>
                    <dd className="text-chrome-muted sm:col-span-8">{row.tools}</dd>
                  </div>
                ))}
              </dl>
            </div>

            {/* Closing Live CTA */}
            <div className="fn-lowkey-panel flex flex-col items-start justify-between gap-6 rounded-2xl border border-chrome-border p-8 sm:flex-row sm:items-center sm:p-10">
              <div className="space-y-2">
                <h2 className="text-2xl font-semibold tracking-tight text-chrome-ink">
                  Start exploring real financial intelligence.
                </h2>
                <p className="max-w-lg text-sm text-chrome-muted">
                  No sign-up or account required. Open the workspace directly or inspect the source
                  repository on GitHub.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <MagneticWrapper>
                  <Link
                    to="/"
                    className="inline-flex h-10 items-center gap-2 rounded-lg bg-accent px-5 text-xs font-medium text-white hover:bg-accent-strong"
                  >
                    Launch FinNews
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </MagneticWrapper>
                <a
                  href="https://github.com/Yanshuptl18/FinNews"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-chrome-border bg-chrome-surface px-4 text-xs font-medium text-chrome-ink hover:border-[#415048]"
                >
                  GitHub Repository
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                </a>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-chrome-border bg-chrome px-5 py-6 text-xs text-chrome-muted sm:px-8">
        <div className="mx-auto flex max-w-[1240px] flex-col items-center justify-between gap-2 sm:flex-row">
          <span>FinNews — Informational financial research platform, not investment advice.</span>
          <a
            href="https://finnews-blond.vercel.app"
            className="text-[#4aa988] hover:underline"
          >
            finnews-blond.vercel.app
          </a>
        </div>
      </footer>
    </div>
  );
}
