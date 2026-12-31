import { useState, type MouseEvent } from "react";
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
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { ExplodedArchitecture3D } from "../components/about/ExplodedArchitecture3D";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { useCanHover, useReducedMotion } from "../hooks/useMotion";
import { useWindowScrollY } from "../hooks/useScrollProgress";

const CAPABILITIES = [
  {
    index: "01",
    title: "Financial News Explorer",
    description: "Search global market news, announcements, and regulatory filings with original source links.",
    path: "/news",
    icon: Newspaper,
  },
  {
    index: "02",
    title: "Company Intelligence",
    description: "Explore structured metrics, sentiment timelines, risk signals, and filings per company.",
    path: "/companies",
    icon: Building2,
  },
  {
    index: "03",
    title: "Competitor Analysis",
    description: "Compare companies side by side with checks for matching periods, currencies, and units.",
    path: "/competitors",
    icon: GitCompareArrows,
  },
  {
    index: "04",
    title: "Event Timelines",
    description: "Follow clustered corporate, legal, and macroeconomic events chronologically.",
    path: "/events",
    icon: CalendarClock,
  },
  {
    index: "05",
    title: "Risk & Opportunity Screeners",
    description: "Inspect evidence-backed risk and opportunity findings linked to supporting documents.",
    path: "/risks",
    icon: AlertTriangle,
  },
  {
    index: "06",
    title: "Macroeconomic Intelligence",
    description: "Analyze official economic indicator series with missing values kept clearly visible.",
    path: "/macro",
    icon: Globe2,
  },
  {
    index: "07",
    title: "Research Assistant",
    description: "Ask financial questions and receive structured answers grounded in retrieved evidence.",
    path: "/assistant",
    icon: Bot,
  },
  {
    index: "08",
    title: "Unified Research & Reports",
    description: "Coordinate multi-step analysis and save printable, citation-backed research briefings.",
    path: "/reports",
    icon: FileText,
  },
];

const PROBLEMS = [
  {
    index: "01",
    before: "Scattered filings and headlines",
    after: "One searchable workspace organized by company and event.",
  },
  {
    index: "02",
    before: "Unsupported summaries",
    after: "Every claim tied back to retrieved evidence and original publishers.",
  },
  {
    index: "03",
    before: "Confident guesses on thin data",
    after: "Clear abstention, contradiction notices, and honest data gaps.",
  },
];

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Retrieve",
    body: "Meaning-based and exact keyword search gather relevant passages from filings, news, and economic records.",
    icon: TrendingUp,
  },
  {
    step: "02",
    title: "Verify",
    body: "Coverage checks assess whether evidence supports the question and flag missing context or conflicts.",
    icon: ShieldCheck,
  },
  {
    step: "03",
    title: "Cite",
    body: "Every supported statement connects directly back to its source document and publisher link.",
    icon: Sparkles,
  },
];

function FinNewsLogoMark() {
  return (
    <svg width="26" height="26" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="#121818" />
      <rect
        x="0.75"
        y="0.75"
        width="30.5"
        height="30.5"
        rx="7.25"
        stroke="#277F78"
        strokeOpacity="0.65"
        strokeWidth="1.25"
      />
      <rect x="8.5" y="18" width="3.2" height="6" rx="1" fill="#4C7370" />
      <rect x="14.4" y="13.5" width="3.2" height="10.5" rx="1" fill="#277F78" />
      <rect x="20.3" y="8" width="3.2" height="16" rx="1" fill="#3FF3F5" />
    </svg>
  );
}

export function AboutPage() {
  const scrollY = useWindowScrollY(800);
  const reduced = useReducedMotion();
  const canHover = useCanHover();
  const [heroTilt, setHeroTilt] = useState({ rx: 0, ry: 0 });

  const parallax = reduced ? 0 : scrollY;

  const handleHeroMove = (e: MouseEvent<HTMLElement>) => {
    if (reduced || !canHover) return;
    const x = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * 2;
    const y = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * 2;
    setHeroTilt({ rx: -y * 5.5, ry: x * 7 });
  };

  return (
    <div className="min-h-screen overflow-x-clip bg-[#0B0B0C] text-[#F2F6F6]">
      {/* Clean Fixed Header */}
      <header className="fixed inset-x-0 top-0 z-40 border-b border-[#277F78]/25 bg-[#0B0B0C]/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between gap-4 px-5 sm:px-8">
          <a href="#top" className="flex shrink-0 items-center gap-2.5">
            <FinNewsLogoMark />
            <span className="text-[15px] font-semibold tracking-tight text-[#F2F6F6]">
              FinNews
            </span>
          </a>

          <nav
            aria-label="About page navigation"
            className="hidden items-center gap-7 text-xs font-medium md:flex"
          >
            <a href="#about" className="text-[#9BB0AF] transition-colors hover:text-[#F2F6F6]">
              About
            </a>
            <a
              href="#architecture"
              className="text-[#9BB0AF] transition-colors hover:text-[#F2F6F6]"
            >
              Architecture
            </a>
            <a
              href="#capabilities"
              className="text-[#9BB0AF] transition-colors hover:text-[#F2F6F6]"
            >
              Capabilities
            </a>
            <a href="#workflow" className="text-[#9BB0AF] transition-colors hover:text-[#F2F6F6]">
              How It Works
            </a>
          </nav>

          <div className="flex shrink-0 items-center gap-2.5">
            <Link
              to="/assistant"
              className="hidden h-9 items-center rounded-lg border border-[#277F78]/40 bg-[#111919] px-3.5 text-xs font-medium text-[#D5E3E2] transition-colors hover:border-[#3FF3F5]/50 hover:text-[#F2F6F6] sm:inline-flex"
            >
              Assistant
            </Link>
            <Link
              to="/overview"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#277F78] px-4 text-xs font-semibold text-[#F2F6F6] transition-colors hover:bg-[#2F938B]"
            >
              Explore FinNews
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </header>

      <main id="top">
        {/* 1. Full-Bleed Hero — zero overlapping background typography */}
        <section
          onMouseMove={handleHeroMove}
          className="relative flex min-h-[100svh] flex-col justify-between overflow-hidden border-b border-[#277F78]/25 bg-[#0B0B0C] px-5 pb-8 pt-24 sm:px-8 sm:pt-28"
        >
          {/* Controlled low-key Ocean Green ambient illumination */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0"
            style={{
              transform: `translate3d(0, ${(parallax * 0.1).toFixed(1)}px, 0)`,
              background:
                "radial-gradient(720px 380px at 80% 38%, rgba(39, 127, 120, 0.22), transparent 70%), radial-gradient(520px 300px at 14% 18%, rgba(39, 127, 120, 0.12), transparent 70%)",
            }}
          />

          {/* Distant subtle perspective grid at bottom edge */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 bottom-[-160px] h-[420px] opacity-25"
            style={{
              backgroundImage:
                "linear-gradient(to right, rgba(39,127,120,0.4) 1px, transparent 1px), linear-gradient(to bottom, rgba(39,127,120,0.4) 1px, transparent 1px)",
              backgroundSize: "64px 64px",
              transform: `perspective(900px) rotateX(68deg) translate3d(0, ${(parallax * 0.14).toFixed(1)}px, 0)`,
              maskImage: "linear-gradient(to top, rgba(0,0,0,0.85), transparent 80%)",
              WebkitMaskImage: "linear-gradient(to top, rgba(0,0,0,0.85), transparent 80%)",
            }}
          />

          {/* Main Balanced 2-Column Composition */}
          <div className="relative z-10 mx-auto my-auto grid w-full max-w-[1280px] grid-cols-1 items-center gap-12 py-8 lg:grid-cols-12 lg:gap-14 xl:gap-20">
            <div className="space-y-6 lg:col-span-7">
              <div className="inline-flex items-center gap-2.5 rounded-full border border-[#277F78]/45 bg-[#101919] px-3.5 py-1.5">
                <span className="h-1.5 w-1.5 rounded-full bg-[#3FF3F5]" aria-hidden="true" />
                <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-[#D5E3E2]">
                  FinNews · Financial Intelligence
                </span>
              </div>

              <h1
                className="font-semibold leading-[1.06] tracking-[-0.035em] text-[#F2F6F6]"
                style={{ fontSize: "clamp(2.4rem, 5vw, 4.35rem)" }}
              >
                Evidence before
                <br />
                every conclusion.
              </h1>

              <p className="max-w-xl text-[15px] leading-relaxed text-[#9BB0AF] sm:text-[17px]">
                FinNews brings regulatory filings, global financial news, and official economic
                data into one clear research workspace where every insight points back to its
                source.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <MagneticWrapper>
                  <Link
                    to="/overview"
                    className="inline-flex h-11 items-center gap-2 rounded-lg bg-[#277F78] px-6 text-sm font-semibold text-[#F2F6F6] transition-colors hover:bg-[#2F938B]"
                  >
                    Explore FinNews
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </MagneticWrapper>
                <a
                  href="#architecture"
                  className="inline-flex h-11 items-center gap-2 rounded-lg border border-[#277F78]/45 bg-[#101818] px-5 text-sm font-medium text-[#D5E3E2] transition-colors hover:border-[#3FF3F5]/55 hover:text-[#F2F6F6]"
                >
                  See How It Works
                </a>
              </div>
            </div>

            {/* Clean, Isolated 3D Research Artifact */}
            <div className="flex items-center justify-center lg:col-span-5 lg:justify-end">
              <div
                className="relative flex h-[320px] w-full max-w-[340px] items-center justify-center p-4 sm:h-[360px]"
                style={{ perspective: "1200px" }}
                aria-hidden="true"
              >
                <div
                  className="relative h-[268px] w-[250px] sm:h-[296px] sm:w-[272px]"
                  style={{
                    transformStyle: "preserve-3d",
                    transform: `rotateX(${(9 + heroTilt.rx).toFixed(2)}deg) rotateY(${(-14 + heroTilt.ry).toFixed(2)}deg)`,
                    transition: reduced ? "none" : "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)",
                  }}
                >
                  {/* Back depth plate */}
                  <div
                    className="absolute inset-0 rounded-2xl border border-[#277F78]/35 bg-[#10201F]/70"
                    style={{ transform: "translateZ(-42px) translate(-16px, 16px)" }}
                  />
                  {/* Middle Ocean Green plate */}
                  <div
                    className="absolute inset-0 rounded-2xl border border-[#277F78]/55 bg-[#142927]/85"
                    style={{ transform: "translateZ(-16px) translate(-6px, 6px)" }}
                  />
                  {/* Front Matte Black glass dossier */}
                  <div
                    className="absolute inset-0 flex flex-col justify-between rounded-2xl border border-[#3FF3F5]/40 bg-[#0D1313]/95 p-5 shadow-2xl"
                    style={{ transform: "translateZ(20px)" }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <FinNewsLogoMark />
                      <span className="rounded-full border border-[#3FF3F5]/35 bg-[#277F78]/20 px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.14em] text-[#3FF3F5]">
                        Verified
                      </span>
                    </div>

                    <div className="space-y-3">
                      <div className="h-1.5 w-20 rounded-full bg-[#3FF3F5]/80" />
                      <p className="text-[13px] font-semibold leading-snug text-[#F2F6F6]">
                        Source-grounded briefing
                      </p>
                      <div className="space-y-1.5">
                        <div className="h-2 w-full rounded bg-[#1B2C2B]" />
                        <div className="h-2 w-5/6 rounded bg-[#1B2C2B]" />
                        <div className="h-2 w-2/3 rounded bg-[#1B2C2B]" />
                      </div>
                      <div className="grid grid-cols-3 gap-2 pt-1">
                        <div className="rounded-lg border border-[#277F78]/35 bg-[#121F1E] p-2">
                          <span className="block h-1.5 w-7 rounded bg-[#277F78]" />
                          <span className="mt-2 block h-2.5 w-9 rounded bg-[#234744]" />
                        </div>
                        <div className="rounded-lg border border-[#277F78]/35 bg-[#121F1E] p-2">
                          <span className="block h-1.5 w-7 rounded bg-[#3FF3F5]/75" />
                          <span className="mt-2 block h-2.5 w-9 rounded bg-[#234744]" />
                        </div>
                        <div className="rounded-lg border border-[#277F78]/35 bg-[#121F1E] p-2">
                          <span className="block h-1.5 w-7 rounded bg-[#277F78]" />
                          <span className="mt-2 block h-2.5 w-9 rounded bg-[#234744]" />
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center justify-between border-t border-[#277F78]/30 pt-3 font-mono text-[10px] text-[#8CA3A1]">
                      <span>Filings · News · Macro</span>
                      <span className="text-[#3FF3F5]">Cited</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Scroll Indicator inside normal document flow — zero overlap */}
          <div className="relative z-10 mt-6 flex justify-center">
            <a
              href="#about"
              aria-label="Scroll to read about FinNews"
              className="inline-flex flex-col items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.18em] text-[#8CA3A1] transition-colors hover:text-[#F2F6F6]"
            >
              <span>Scroll</span>
              <ArrowDown className="fn-scroll-cue h-3.5 w-3.5 text-[#3FF3F5]" aria-hidden="true" />
            </a>
          </div>
        </section>

        {/* 2. What Is FinNews — Deep Ocean Green Tinted Section (zero overlapping background text) */}
        <section
          id="about"
          className="scroll-mt-16 border-b border-[#277F78]/30 bg-gradient-to-b from-[#0F2422] to-[#0B1615] px-5 py-24 sm:px-8 lg:py-32"
        >
          <div className="mx-auto max-w-[1280px] space-y-20">
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:gap-16">
              <div className="space-y-3 lg:col-span-5">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#3FF3F5]">
                  What Is FinNews
                </p>
                <h2
                  className="font-semibold leading-[1.12] tracking-[-0.025em] text-[#F2F6F6]"
                  style={{ fontSize: "clamp(1.85rem, 3.4vw, 2.75rem)" }}
                >
                  Built for calm, traceable financial research.
                </h2>
              </div>

              <div className="space-y-5 text-[15px] leading-8 text-[#B5C9C8] sm:text-base lg:col-span-7">
                <p>
                  Financial news moves quickly, and most tools either overwhelm you with scattered
                  links or generate confident summaries without showing where claims came from.
                </p>
                <p>
                  FinNews was built as an independent research platform to fix that. It gathers
                  public financial sources, organizes records by company and event, preserves
                  missing values honestly, and links every supported statement back to its
                  original publisher.
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-8 border-t border-[#277F78]/35 pt-14 md:grid-cols-3 md:gap-10">
              {PROBLEMS.map((item) => (
                <div
                  key={item.index}
                  className="space-y-3 border-l-2 border-[#277F78] pl-5 transition-colors hover:border-[#3FF3F5]"
                >
                  <span className="font-mono text-xs font-semibold text-[#3FF3F5]">
                    {item.index}
                  </span>
                  <p className="text-xs font-medium text-[#7D9896] line-through decoration-[#277F78]/70">
                    {item.before}
                  </p>
                  <p className="text-[15px] font-medium leading-relaxed text-[#F2F6F6]">
                    {item.after}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 3. Exploded 3D Architecture Section */}
        <section
          id="architecture"
          className="scroll-mt-16 border-b border-[#277F78]/25 bg-[#0B0B0C] px-5 py-24 sm:px-8 lg:py-32"
        >
          <div className="mx-auto max-w-[1280px]">
            <ExplodedArchitecture3D />
          </div>
        </section>

        {/* 4. Capabilities — Clean Editorial Directory (distinct from cards!) */}
        <section
          id="capabilities"
          className="scroll-mt-16 border-b border-[#277F78]/25 bg-[#0F1B1A] px-5 py-24 sm:px-8 lg:py-28"
        >
          <div className="mx-auto max-w-[1280px] space-y-12">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#3FF3F5]">
                  Platform Capabilities
                </p>
                <h2 className="mt-2 text-3xl font-semibold tracking-[-0.025em] text-[#F2F6F6] sm:text-4xl">
                  Every research workflow in one place.
                </h2>
              </div>
              <Link
                to="/overview"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#3FF3F5] hover:underline"
              >
                Open Overview <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>

            <div className="grid grid-cols-1 divide-y divide-[#277F78]/30 border-y border-[#277F78]/30 md:grid-cols-2 md:gap-x-12 md:divide-y-0">
              {CAPABILITIES.map((cap) => {
                const Icon = cap.icon;
                return (
                  <Link
                    key={cap.index}
                    to={cap.path}
                    className="group flex items-start justify-between gap-4 border-[#277F78]/25 py-6 transition-colors md:border-b md:last:border-b-0 md:[&:nth-last-child(2)]:border-b-0"
                  >
                    <div className="flex items-start gap-4">
                      <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[#277F78]/45 bg-[#122624] text-[#58C2B9] transition-colors group-hover:border-[#3FF3F5]/60 group-hover:text-[#3FF3F5]">
                        <Icon className="h-4 w-4" aria-hidden="true" />
                      </span>
                      <div className="space-y-1">
                        <div className="flex items-center gap-2.5">
                          <span className="font-mono text-[10px] text-[#58C2B9]">{cap.index}</span>
                          <h3 className="text-[15px] font-semibold text-[#F2F6F6] transition-colors group-hover:text-[#3FF3F5]">
                            {cap.title}
                          </h3>
                        </div>
                        <p className="text-xs leading-relaxed text-[#9BB0AF]">
                          {cap.description}
                        </p>
                      </div>
                    </div>
                    <ArrowUpRight
                      className="mt-1 h-4 w-4 shrink-0 text-[#588380] transition-transform duration-150 group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-[#3FF3F5]"
                      aria-hidden="true"
                    />
                  </Link>
                );
              })}
            </div>
          </div>
        </section>

        {/* 5. How the Research System Works + Closing CTA (NO Technology Stack section) */}
        <section
          id="workflow"
          className="scroll-mt-16 bg-[#0B0B0C] px-5 py-24 sm:px-8 lg:py-32"
        >
          <div className="mx-auto max-w-[1280px] space-y-20">
            <div className="space-y-12">
              <div className="max-w-2xl space-y-3">
                <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#3FF3F5]">
                  How Research Works
                </p>
                <h2 className="text-3xl font-semibold tracking-[-0.025em] text-[#F2F6F6] sm:text-4xl">
                  Retrieval first. Generation second.
                </h2>
                <p className="text-sm leading-relaxed text-[#9BB0AF] sm:text-[15px]">
                  Answers are never written from guesswork. When stored sources do not support a
                  question, FinNews explains what is missing rather than fabricating details.
                </p>
              </div>

              <div className="relative grid grid-cols-1 gap-6 md:grid-cols-3">
                {/* Connecting horizontal flow line on desktop */}
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute left-10 right-10 top-10 hidden h-px bg-gradient-to-r from-[#277F78]/30 via-[#3FF3F5]/45 to-[#277F78]/30 md:block"
                />

                {WORKFLOW_STEPS.map((item) => {
                  const Icon = item.icon;
                  return (
                    <div
                      key={item.step}
                      className="relative rounded-2xl border border-[#277F78]/35 bg-[#101818] p-6"
                    >
                      <div className="flex items-center justify-between">
                        <span className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[#3FF3F5]/45 bg-[#0B0B0C] font-mono text-xs font-semibold text-[#3FF3F5]">
                          {item.step}
                        </span>
                        <Icon className="h-4 w-4 text-[#58C2B9]" aria-hidden="true" />
                      </div>
                      <h3 className="mt-5 text-lg font-semibold text-[#F2F6F6]">{item.title}</h3>
                      <p className="mt-2 text-sm leading-relaxed text-[#9BB0AF]">{item.body}</p>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Clean Closing CTA Banner */}
            <div className="relative overflow-hidden rounded-2xl border border-[#277F78]/50 bg-gradient-to-r from-[#122D2B] via-[#0E1E1D] to-[#0B0B0C] px-7 py-10 sm:flex sm:items-center sm:justify-between sm:gap-8 sm:px-12 sm:py-12">
              <div className="max-w-xl space-y-2.5">
                <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[#3FF3F5]">
                  Open Access
                </p>
                <h2 className="text-2xl font-semibold tracking-tight text-[#F2F6F6] sm:text-3xl">
                  Ready to explore FinNews?
                </h2>
                <p className="text-sm leading-relaxed text-[#9BB0AF]">
                  Enter the financial research workspace directly — no sign-up or account required.
                </p>
              </div>
              <div className="mt-6 flex shrink-0 flex-wrap items-center gap-3 sm:mt-0">
                <MagneticWrapper>
                  <Link
                    to="/overview"
                    className="inline-flex h-11 items-center gap-2 rounded-lg bg-[#277F78] px-6 text-sm font-semibold text-[#F2F6F6] transition-colors hover:bg-[#2F938B]"
                  >
                    Explore FinNews
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </MagneticWrapper>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[#277F78]/25 bg-[#0B0B0C] px-5 py-7 text-xs text-[#7D9896] sm:px-8">
        <div className="mx-auto flex max-w-[1280px] flex-col items-center justify-between gap-2 sm:flex-row">
          <span>FinNews — Informational financial research platform, not investment advice.</span>
          <Link to="/overview" className="font-medium text-[#3FF3F5] hover:underline">
            Enter Platform
          </Link>
        </div>
      </footer>
    </div>
  );
}
