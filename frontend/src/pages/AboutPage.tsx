import { useEffect, useState, type MouseEvent } from "react";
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
  Moon,
  Newspaper,
  ShieldCheck,
  Sparkles,
  Sun,
  TrendingUp,
} from "lucide-react";
import { ExplodedArchitecture3D } from "../components/about/ExplodedArchitecture3D";
import { MagneticWrapper } from "../components/motion/MagneticWrapper";
import { ScrollReveal } from "../components/motion/ScrollReveal";
import { VelocityTilt } from "../components/motion/VelocityTilt";
import { useThemeContext } from "../app/appContexts";
import { useCanHover, useReducedMotion } from "../hooks/useMotion";
import { useWindowScrollY } from "../hooks/useScrollProgress";

const CAPABILITIES = [
  {
    index: "01",
    title: "Financial News Explorer",
    description:
      "Search global market news, announcements, and regulatory filings with original source links.",
    path: "/news",
    icon: Newspaper,
  },
  {
    index: "02",
    title: "Company Intelligence",
    description:
      "Explore structured metrics, sentiment timelines, risk signals, and filings per company.",
    path: "/companies",
    icon: Building2,
  },
  {
    index: "03",
    title: "Competitor Analysis",
    description:
      "Compare companies side by side with checks for matching periods, currencies, and units.",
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
    description:
      "Inspect evidence-backed risk and opportunity findings linked to supporting documents.",
    path: "/risks",
    icon: AlertTriangle,
  },
  {
    index: "06",
    title: "Macroeconomic Intelligence",
    description:
      "Analyze official economic indicator series with missing values kept clearly visible.",
    path: "/macro",
    icon: Globe2,
  },
  {
    index: "07",
    title: "Research Assistant",
    description:
      "Ask financial questions and receive structured answers grounded in retrieved evidence.",
    path: "/assistant",
    icon: Bot,
  },
  {
    index: "08",
    title: "Unified Research & Reports",
    description:
      "Coordinate multi-step analysis and save printable, citation-backed research briefings.",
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
      <rect width="32" height="32" rx="8" fill="#0B0B0C" />
      <rect
        x="0.75"
        y="0.75"
        width="30.5"
        height="30.5"
        rx="7.25"
        stroke="#277F78"
        strokeOpacity="0.75"
        strokeWidth="1.25"
      />
      <rect x="8.5" y="18" width="3.2" height="6" rx="1" fill="#4C7370" />
      <rect x="14.4" y="13.5" width="3.2" height="10.5" rx="1" fill="#277F78" />
      <rect x="20.3" y="8" width="3.2" height="16" rx="1" fill="#3FF3F5" />
    </svg>
  );
}

export function AboutPage() {
  const { theme, toggleTheme } = useThemeContext();
  const scrollY = useWindowScrollY(800);
  const reduced = useReducedMotion();
  const canHover = useCanHover();
  const [heroTilt, setHeroTilt] = useState({ rx: 0, ry: 0, tx: 0, ty: 0 });
  const [squashKey, setSquashKey] = useState(0);

  const isDark = theme === "dark";
  const parallax = reduced ? 0 : scrollY;

  useEffect(() => {
    if (reduced) return;
    setSquashKey((k) => k + 1);
  }, [theme, reduced]);

  const handleHeroMove = (e: MouseEvent<HTMLElement>) => {
    if (reduced || !canHover) return;
    const x = (e.clientX / Math.max(window.innerWidth, 1) - 0.5) * 2;
    const y = (e.clientY / Math.max(window.innerHeight, 1) - 0.5) * 2;
    setHeroTilt({ rx: -y * 6.5, ry: x * 8.5, tx: x * 10, ty: y * 8 });
  };

  return (
    <div className="min-h-screen overflow-x-clip bg-canvas text-ink-primary">
      {/* Adaptive Fixed Header (Crisp Light / Matte Black Dark) */}
      <header className="fixed inset-x-0 top-0 z-40 border-b border-border-subtle bg-chrome/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-[1280px] items-center justify-between gap-4 px-5 sm:px-8">
          <a href="#top" className="flex shrink-0 items-center gap-2.5">
            <FinNewsLogoMark />
            <span className="text-[15px] font-semibold tracking-tight text-ink-primary">
              FinNews
            </span>
          </a>

          <nav
            aria-label="About page navigation"
            className="hidden items-center gap-7 text-xs font-medium md:flex"
          >
            <a href="#about" className="text-ink-muted transition-colors hover:text-ink-primary">
              About
            </a>
            <a
              href="#architecture"
              className="text-ink-muted transition-colors hover:text-ink-primary"
            >
              Architecture
            </a>
            <a
              href="#capabilities"
              className="text-ink-muted transition-colors hover:text-ink-primary"
            >
              Capabilities
            </a>
            <a
              href="#workflow"
              className="text-ink-muted transition-colors hover:text-ink-primary"
            >
              How It Works
            </a>
          </nav>

          <div className="flex shrink-0 items-center gap-2.5">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={`Switch to ${isDark ? "light" : "dark"} mode`}
              title={`Switch to ${isDark ? "light" : "dark"} appearance`}
              className="relative inline-flex h-8 w-14 shrink-0 items-center rounded-full border border-border-subtle bg-surface-tint p-1 transition-colors hover:border-accent"
            >
              <span
                key={squashKey}
                className={`inline-flex h-6 w-6 items-center justify-center rounded-full shadow-sm transition-transform duration-200 ease-out ${
                  isDark
                    ? "translate-x-6 bg-[#277F78] text-[#F2F6F6]"
                    : "translate-x-0 bg-[#155B52] text-[#FFFFFF]"
                } ${!reduced && squashKey > 1 ? "fn-toggle-squash" : ""}`}
              >
                {isDark ? (
                  <Moon className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <Sun className="h-3.5 w-3.5" aria-hidden="true" />
                )}
              </span>
            </button>

            <Link
              to="/assistant"
              className="hidden h-9 items-center rounded-lg border border-border-strong bg-surface px-3.5 text-xs font-medium text-ink-primary transition-colors hover:bg-surface-tint sm:inline-flex"
            >
              Assistant
            </Link>
            <Link
              to="/overview"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-accent px-4 text-xs font-semibold text-white transition-colors hover:bg-accent-strong"
            >
              Explore FinNews
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </header>

      <main id="top">
        {/* 1. Full-Bleed Cinematic Hero — crisp in both Dark & Light modes */}
        <section
          onMouseMove={handleHeroMove}
          onMouseLeave={() => setHeroTilt({ rx: 0, ry: 0, tx: 0, ty: 0 })}
          className="fn-lowkey-panel relative flex min-h-[100svh] flex-col justify-between overflow-hidden border-b border-hero-border px-5 pb-8 pt-24 text-hero-ink sm:px-8 sm:pt-28"
        >
          {/* Floating ambient Ocean Green illumination */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0"
            style={{
              transform: `translate3d(${(heroTilt.tx * -0.6).toFixed(1)}px, ${(parallax * 0.14).toFixed(1)}px, 0)`,
              transition: reduced ? "none" : "transform 420ms ease-out",
            }}
          >
            <div className="fn-ambient-orb absolute right-[8%] top-[20%] h-[360px] w-[360px] rounded-full bg-[#277F78]/28 blur-[120px]" />
            <div className="absolute -left-24 top-1/4 h-[320px] w-[320px] rounded-full bg-[#277F78]/18 blur-[120px]" />
          </div>

          {/* Perspective architectural hairline floor */}
          <div
            aria-hidden="true"
            className="fn-scene-grid pointer-events-none absolute inset-x-0 bottom-[-160px] h-[420px] opacity-30"
            style={{
              transform: `perspective(900px) rotateX(68deg) translate3d(0, ${(parallax * 0.16).toFixed(1)}px, 0)`,
              maskImage: "linear-gradient(to top, rgba(0,0,0,0.85), transparent 82%)",
              WebkitMaskImage: "linear-gradient(to top, rgba(0,0,0,0.85), transparent 82%)",
            }}
          />

          {/* Main Balanced 2-Column Composition */}
          <div className="relative z-10 mx-auto my-auto grid w-full max-w-[1280px] grid-cols-1 items-center gap-12 py-8 lg:grid-cols-12 lg:gap-14 xl:gap-20">
            <div className="space-y-6 lg:col-span-7">
              <div
                className="fn-hero-rise inline-flex items-center gap-2.5 rounded-full border border-[#3FF3F5]/30 bg-[#0D2120]/85 px-3.5 py-1.5"
                style={{ animationDelay: "40ms" }}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-[#3FF3F5]" aria-hidden="true" />
                <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.18em] text-[#D5E3E2]">
                  FinNews · Financial Intelligence
                </span>
              </div>

              <h1
                className="fn-hero-rise font-semibold leading-[1.06] tracking-[-0.035em] text-[#F2F6F6]"
                style={{
                  fontSize: "clamp(2.4rem, 5vw, 4.35rem)",
                  animationDelay: "120ms",
                }}
              >
                Evidence before
                <br />
                every conclusion.
              </h1>

              <p
                className="fn-hero-rise max-w-xl text-[15px] leading-relaxed text-[#B0C7C3] sm:text-[17px]"
                style={{ animationDelay: "200ms" }}
              >
                FinNews brings regulatory filings, global financial news, and official economic
                data into one clear research workspace where every insight points back to its
                source.
              </p>

              <div
                className="fn-hero-rise flex flex-wrap items-center gap-3 pt-2"
                style={{ animationDelay: "280ms" }}
              >
                <MagneticWrapper>
                  <Link
                    to="/overview"
                    className="inline-flex h-11 items-center gap-2 rounded-lg bg-[#277F78] px-6 text-sm font-semibold text-[#F2F6F6] shadow-card transition-colors hover:bg-[#2F938B]"
                  >
                    Explore FinNews
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </MagneticWrapper>
                <a
                  href="#architecture"
                  className="inline-flex h-11 items-center gap-2 rounded-lg border border-[#3FF3F5]/30 bg-[#0F2422]/80 px-5 text-sm font-medium text-[#D5E3E2] transition-colors hover:border-[#3FF3F5]/65 hover:text-[#F2F6F6]"
                >
                  See How It Works
                </a>
              </div>
            </div>

            {/* Interactive 3D Research Artifact + Subtle Floating Satellite Badges */}
            <div className="flex items-center justify-center lg:col-span-5 lg:justify-end">
              <div
                className="relative flex h-[340px] w-full max-w-[360px] items-center justify-center p-4 sm:h-[380px]"
                style={{ perspective: "1200px" }}
                aria-hidden="true"
              >
                {/* Floating satellite 1 */}
                <div
                  className="fn-float-slow absolute -top-1 left-2 z-20 hidden rounded-lg border border-[#3FF3F5]/35 bg-[#0D1A19]/90 px-3 py-1.5 font-mono text-[10px] text-[#3FF3F5] shadow-lg backdrop-blur-sm sm:block"
                  style={{
                    transform: `translate3d(${(heroTilt.tx * 1.15).toFixed(1)}px, ${(heroTilt.ty * 0.9).toFixed(1)}px, 0)`,
                  }}
                >
                  01 · Filings Linked
                </div>

                {/* Floating satellite 2 */}
                <div
                  className="fn-float-delayed absolute bottom-2 right-0 z-20 hidden rounded-lg border border-[#277F78]/55 bg-[#0D1A19]/90 px-3 py-1.5 font-mono text-[10px] text-[#D5E3E2] shadow-lg backdrop-blur-sm sm:block"
                  style={{
                    transform: `translate3d(${(heroTilt.tx * -0.9).toFixed(1)}px, ${(heroTilt.ty * -0.7).toFixed(1)}px, 0)`,
                  }}
                >
                  Cited · Verified
                </div>

                <div
                  className="relative h-[268px] w-[250px] sm:h-[296px] sm:w-[272px]"
                  style={{
                    transformStyle: "preserve-3d",
                    transform: `scale(${Math.max(0.92, 1 - parallax / 3600).toFixed(3)}) rotateX(${(9 + heroTilt.rx).toFixed(2)}deg) rotateY(${(-14 + heroTilt.ry).toFixed(2)}deg)`,
                    transition: reduced ? "none" : "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)",
                  }}
                >
                  <div
                    className="absolute inset-0 rounded-2xl border border-[#277F78]/35 bg-[#10201F]/70"
                    style={{ transform: "translateZ(-42px) translate(-16px, 16px)" }}
                  />
                  <div
                    className="absolute inset-0 rounded-2xl border border-[#277F78]/55 bg-[#142927]/85"
                    style={{ transform: "translateZ(-16px) translate(-6px, 6px)" }}
                  />
                  <div
                    className="absolute inset-0 flex flex-col justify-between rounded-2xl border border-[#3FF3F5]/45 bg-[#0B1212]/95 p-5 shadow-2xl"
                    style={{ transform: "translateZ(20px)" }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <FinNewsLogoMark />
                      <span className="rounded-full border border-[#3FF3F5]/40 bg-[#277F78]/25 px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.14em] text-[#3FF3F5]">
                        Verified
                      </span>
                    </div>

                    <div className="space-y-3">
                      <div className="h-1.5 w-20 rounded-full bg-[#3FF3F5]/85" />
                      <p className="text-[13px] font-semibold leading-snug text-[#F2F6F6]">
                        Source-grounded briefing
                      </p>
                      <div className="space-y-1.5">
                        <div className="h-2 w-full rounded bg-[#1B2C2B]" />
                        <div className="h-2 w-5/6 rounded bg-[#1B2C2B]" />
                        <div className="h-2 w-2/3 rounded bg-[#1B2C2B]" />
                      </div>
                      <div className="grid grid-cols-3 gap-2 pt-1">
                        <div className="rounded-lg border border-[#277F78]/40 bg-[#122220] p-2">
                          <span className="block h-1.5 w-7 rounded bg-[#277F78]" />
                          <span className="mt-2 block h-2.5 w-9 rounded bg-[#234744]" />
                        </div>
                        <div className="rounded-lg border border-[#277F78]/40 bg-[#122220] p-2">
                          <span className="block h-1.5 w-7 rounded bg-[#3FF3F5]/80" />
                          <span className="mt-2 block h-2.5 w-9 rounded bg-[#234744]" />
                        </div>
                        <div className="rounded-lg border border-[#277F78]/40 bg-[#122220] p-2">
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

          <div className="relative z-10 mt-6 flex justify-center">
            <a
              href="#about"
              aria-label="Scroll to read about FinNews"
              className="inline-flex flex-col items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.18em] text-[#B0C7C3] transition-colors hover:text-[#F2F6F6]"
            >
              <span>Scroll</span>
              <ArrowDown className="fn-scroll-cue h-3.5 w-3.5 text-[#3FF3F5]" aria-hidden="true" />
            </a>
          </div>
        </section>

        {/* 2. What Is FinNews — Adapts cleanly to Light Mode (#F4F7F6) & Dark Mode (#0B0B0C) */}
        <section
          id="about"
          className="scroll-mt-16 border-b border-border-subtle bg-canvas px-5 py-24 text-ink-primary sm:px-8 lg:py-32"
        >
          <div className="mx-auto max-w-[1280px] space-y-20">
            <ScrollReveal>
              <div className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:gap-16">
                <div className="space-y-3 lg:col-span-5">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-accent-soft">
                    What Is FinNews
                  </p>
                  <h2
                    className="font-semibold leading-[1.12] tracking-[-0.025em] text-ink-primary"
                    style={{ fontSize: "clamp(1.85rem, 3.4vw, 2.75rem)" }}
                  >
                    Built for calm, traceable financial research.
                  </h2>
                </div>

                <div className="space-y-5 text-[15px] leading-8 text-ink-secondary sm:text-base lg:col-span-7">
                  <p>
                    Financial news moves quickly, and most tools either overwhelm you with
                    scattered links or generate confident summaries without showing where claims
                    came from.
                  </p>
                  <p>
                    FinNews was built as an independent research platform to fix that. It gathers
                    public financial sources, organizes records by company and event, preserves
                    missing values honestly, and links every supported statement back to its
                    original publisher.
                  </p>
                </div>
              </div>
            </ScrollReveal>

            <div className="grid grid-cols-1 gap-8 border-t border-border-subtle pt-14 md:grid-cols-3 md:gap-10">
              {PROBLEMS.map((item, idx) => (
                <ScrollReveal key={item.index} delayMs={idx * 70}>
                  <div className="space-y-3 border-l-2 border-accent pl-5 transition-colors hover:border-accent-soft">
                    <span className="font-mono text-xs font-semibold text-accent-soft">
                      {item.index}
                    </span>
                    <p className="text-xs font-medium text-ink-muted line-through decoration-border-strong">
                      {item.before}
                    </p>
                    <p className="text-[15px] font-medium leading-relaxed text-ink-primary">
                      {item.after}
                    </p>
                  </div>
                </ScrollReveal>
              ))}
            </div>
          </div>
        </section>

        {/* 3. Exploded 3D Architecture Section — Always Dramatic Dark Ocean Stage */}
        <section
          id="architecture"
          className="fn-lowkey-panel scroll-mt-16 border-b border-hero-border px-5 py-24 sm:px-8 lg:py-32"
        >
          <div className="mx-auto max-w-[1280px]">
            <ExplodedArchitecture3D />
          </div>
        </section>

        {/* 4. Capabilities — Clean Editorial Directory */}
        <section
          id="capabilities"
          className="scroll-mt-16 border-b border-border-subtle bg-surface px-5 py-24 text-ink-primary sm:px-8 lg:py-28"
        >
          <div className="mx-auto max-w-[1280px] space-y-12">
            <ScrollReveal>
              <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-accent-soft">
                    Platform Capabilities
                  </p>
                  <h2 className="mt-2 text-3xl font-semibold tracking-[-0.025em] text-ink-primary sm:text-4xl">
                    Every research workflow in one place.
                  </h2>
                </div>
                <Link
                  to="/overview"
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent-soft hover:underline"
                >
                  Open Overview <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </ScrollReveal>

            <ScrollReveal delayMs={60}>
              <div className="grid grid-cols-1 divide-y divide-border-subtle border-y border-border-subtle md:grid-cols-2 md:gap-x-12 md:divide-y-0">
                {CAPABILITIES.map((cap) => {
                  const Icon = cap.icon;
                  return (
                    <Link
                      key={cap.index}
                      to={cap.path}
                      className="group flex items-start justify-between gap-4 border-border-subtle py-6 transition-colors md:border-b md:last:border-b-0 md:[&:nth-last-child(2)]:border-b-0"
                    >
                      <div className="flex items-start gap-4">
                        <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-accent-border bg-accent-muted text-accent-soft transition-colors group-hover:bg-accent group-hover:text-white">
                          <Icon className="h-4 w-4" aria-hidden="true" />
                        </span>
                        <div className="space-y-1">
                          <div className="flex items-center gap-2.5">
                            <span className="font-mono text-[10px] text-accent-soft">
                              {cap.index}
                            </span>
                            <h3 className="text-[15px] font-semibold text-ink-primary transition-colors group-hover:text-accent-soft">
                              {cap.title}
                            </h3>
                          </div>
                          <p className="text-xs leading-relaxed text-ink-muted">
                            {cap.description}
                          </p>
                        </div>
                      </div>
                      <ArrowUpRight
                        className="mt-1 h-4 w-4 shrink-0 text-ink-muted transition-transform duration-150 group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-accent-soft"
                        aria-hidden="true"
                      />
                    </Link>
                  );
                })}
              </div>
            </ScrollReveal>
          </div>
        </section>

        {/* 5. How Research Works + Closing CTA */}
        <section
          id="workflow"
          className="scroll-mt-16 bg-canvas px-5 py-24 text-ink-primary sm:px-8 lg:py-32"
        >
          <div className="mx-auto max-w-[1280px] space-y-20">
            <div className="space-y-12">
              <ScrollReveal>
                <div className="max-w-2xl space-y-3">
                  <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-accent-soft">
                    How Research Works
                  </p>
                  <h2 className="text-3xl font-semibold tracking-[-0.025em] text-ink-primary sm:text-4xl">
                    Retrieval first. Generation second.
                  </h2>
                  <p className="text-sm leading-relaxed text-ink-secondary sm:text-[15px]">
                    Answers are never written from guesswork. When stored sources do not support
                    a question, FinNews explains what is missing rather than fabricating details.
                  </p>
                </div>
              </ScrollReveal>

              <div className="relative grid grid-cols-1 gap-6 md:grid-cols-3">
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute left-10 right-10 top-10 hidden h-px bg-gradient-to-r from-border-subtle via-accent to-border-subtle md:block"
                />

                {WORKFLOW_STEPS.map((item, idx) => {
                  const Icon = item.icon;
                  return (
                    <ScrollReveal key={item.step} delayMs={idx * 80}>
                      <VelocityTilt maxTilt={2.6} className="h-full">
                        <div className="relative h-full rounded-2xl border border-border-subtle bg-surface p-6 shadow-card transition-colors hover:border-border-strong">
                          <div className="flex items-center justify-between">
                            <span className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-accent-border bg-accent-muted font-mono text-xs font-semibold text-accent-soft">
                              {item.step}
                            </span>
                            <Icon className="h-4 w-4 text-accent-soft" aria-hidden="true" />
                          </div>
                          <h3 className="mt-5 text-lg font-semibold text-ink-primary">
                            {item.title}
                          </h3>
                          <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                            {item.body}
                          </p>
                        </div>
                      </VelocityTilt>
                    </ScrollReveal>
                  );
                })}
              </div>
            </div>

            <ScrollReveal>
              <div className="fn-lowkey-panel overflow-hidden rounded-2xl border border-hero-border px-7 py-10 text-hero-ink shadow-card sm:flex sm:items-center sm:justify-between sm:gap-8 sm:px-12 sm:py-12">
                <div className="max-w-xl space-y-2.5">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[#3FF3F5]">
                    Open Access
                  </p>
                  <h2 className="text-2xl font-semibold tracking-tight text-[#F2F6F6] sm:text-3xl">
                    Ready to explore FinNews?
                  </h2>
                  <p className="text-sm leading-relaxed text-[#B0C7C3]">
                    Enter the financial research workspace directly — no sign-up or account
                    required.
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
            </ScrollReveal>
          </div>
        </section>
      </main>

      <footer className="border-t border-border-subtle bg-surface px-5 py-7 text-xs text-ink-muted sm:px-8">
        <div className="mx-auto flex max-w-[1280px] flex-col items-center justify-between gap-2 sm:flex-row">
          <span>FinNews — Informational financial research platform, not investment advice.</span>
          <Link to="/overview" className="font-medium text-accent-soft hover:underline">
            Enter Platform
          </Link>
        </div>
      </footer>
    </div>
  );
}
