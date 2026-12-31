import { useRef, useState } from "react";
import { Database, FileText, Globe2, Layers, Search, Sparkles } from "lucide-react";
import { SlidingTabs } from "../motion/SlidingTabs";
import { useSectionScrollProgress } from "../../hooks/useScrollProgress";
import { useReducedMotion } from "../../hooks/useMotion";

interface ArchitectureLayer {
  id: string;
  index: string;
  title: string;
  shortTitle: string;
  icon: typeof Globe2;
  summary: string;
  components: string[];
}

const LAYERS: ArchitectureLayer[] = [
  {
    id: "sources",
    index: "01",
    title: "Financial News & Official Data Sources",
    shortTitle: "Data Sources",
    icon: Globe2,
    summary:
      "Public regulatory filings, financial feeds, global news metadata, and macroeconomic series.",
    components: ["RSS & Atom Feeds", "SEC EDGAR Filings", "GDELT", "World Bank", "FRED"],
  },
  {
    id: "ingestion",
    index: "02",
    title: "Document Ingestion & Processing",
    shortTitle: "Ingestion & Processing",
    icon: FileText,
    summary:
      "Normalizes incoming records, enforces publisher licensing rules, removes duplicates, links companies, and clusters events.",
    components: ["Deduplication", "Entity Resolution", "Event Clustering", "Sentiment Analysis"],
  },
  {
    id: "storage",
    index: "03",
    title: "Neon PostgreSQL & pgvector Storage",
    shortTitle: "PostgreSQL & pgvector",
    icon: Database,
    summary:
      "Stores relational financial records, document chunks, 768-dimensional embeddings, and sparse search terms in one database.",
    components: ["PostgreSQL", "pgvector HNSW", "BM25 Index", "Alembic Migrations"],
  },
  {
    id: "retrieval",
    index: "04",
    title: "Hybrid Retrieval & Reranking",
    shortTitle: "Hybrid Retrieval",
    icon: Search,
    summary:
      "Blends dense vector similarity with sparse keyword matching, adapts weights by query intent, and ranks supporting evidence.",
    components: ["Dense Vector Search", "BM25 Sparse Search", "Adaptive RRF", "Reranking"],
  },
  {
    id: "research",
    index: "05",
    title: "Gemini Cloud Research",
    shortTitle: "Gemini Research",
    icon: Sparkles,
    summary:
      "Coordinates multi-module research workflows and generates structured summaries using free-tier cloud models when available.",
    components: ["Query Planning", "Sufficiency Gating", "Gemini Cloud API", "Quota Guards"],
  },
  {
    id: "answers",
    index: "06",
    title: "Grounded Answers with Citations",
    shortTitle: "Cited Answers",
    icon: Layers,
    summary:
      "Verifies attached source citations, surfaces contradictions, and switches to safe abstention when evidence is insufficient.",
    components: ["Citation Validation", "Contradiction Checks", "Safe Abstention", "Source Links"],
  },
];

type ViewMode = "auto" | "exploded" | "assembled";

export function ExplodedArchitecture3D() {
  const sectionRef = useRef<HTMLDivElement>(null);
  const progress = useSectionScrollProgress(sectionRef);
  const reduced = useReducedMotion();
  const [selectedId, setSelectedId] = useState<string>("retrieval");
  const [viewMode, setViewMode] = useState<ViewMode>("auto");

  // Clamp auto mode to a clean minimum separation (0.34..1.0) so layers never mash into a blob
  const rawScroll = Math.max(0, Math.min(1, (progress - 0.16) / 0.42));
  const scrollExplode = 0.34 + rawScroll * 0.66;
  const explodeFactor =
    viewMode === "exploded" ? 1 : viewMode === "assembled" ? 0.24 : reduced ? 1 : scrollExplode;

  const activeLayer = LAYERS.find((layer) => layer.id === selectedId) ?? LAYERS[0];
  const ActiveIcon = activeLayer.icon;

  // Vertical spacing in px between stacked isometric plates (calibrated so all 6 fit inside the 560px stage)
  const plateGapPx = 20 + explodeFactor * 36;

  return (
    <div ref={sectionRef} className="space-y-12">
      <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="max-w-xl">
          <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[#4aa988]">
            System Architecture
          </p>
          <h2 className="mt-1.5 text-2xl font-semibold tracking-tight text-chrome-ink sm:text-4xl">
            Six layers. One grounded answer.
          </h2>
          <p className="mt-2.5 text-sm leading-relaxed text-chrome-muted">
            Scroll to separate the stack or select any layer to inspect how FinNews turns raw
            financial disclosures into cited research.
          </p>
        </div>

        <SlidingTabs
          variant="chrome"
          ariaLabel="Architecture view mode"
          activeId={viewMode}
          onChange={(id) => setViewMode(id as ViewMode)}
          items={[
            { id: "auto", label: "Scroll View" },
            { id: "exploded", label: "Exploded" },
            { id: "assembled", label: "Assembled" },
          ]}
        />
      </div>

      <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12 lg:gap-12">
        {/* Desktop 3D Isometric Stack — cleanly bounded inside its own stage with zero overlap */}
        <div className="hidden lg:col-span-7 lg:flex lg:items-center lg:justify-center">
          <div className="relative flex h-[560px] w-full max-w-[560px] items-center justify-center rounded-2xl border border-chrome-border/60 bg-[#0d1312]/60 px-6 py-8">
            {/* Soft ambient light beneath the stack */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-x-16 bottom-8 h-28 rounded-full bg-[#176b50]/20 blur-3xl"
            />

            {/* Subtle vertical guide rail behind stack */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-y-12 left-1/2 w-px -translate-x-1/2 bg-gradient-to-b from-transparent via-[#2e8b6c]/35 to-transparent"
            />

            <div
              className="relative h-[460px] w-full max-w-[440px] origin-center scale-[0.9] xl:scale-100"
              style={{ perspective: "1400px" }}
            >
              <div
                className="relative h-full w-full"
                style={{
                  transformStyle: "preserve-3d",
                }}
              >
                {LAYERS.map((layer, idx) => {
                  const LayerIcon = layer.icon;
                  const isSelected = layer.id === selectedId;
                  // Stack top-down visually: layer 06 (Answers) on top, layer 01 (Sources) at bottom
                  const reversedIdx = LAYERS.length - 1 - idx;
                  const yOffset = (reversedIdx - 2.5) * plateGapPx;

                  return (
                    <button
                      key={layer.id}
                      type="button"
                      onClick={() => setSelectedId(layer.id)}
                      onFocus={() => setSelectedId(layer.id)}
                      aria-pressed={isSelected}
                      aria-label={`Inspect layer ${layer.index}: ${layer.title}`}
                      className="absolute left-1/2 top-1/2 flex h-[156px] w-[280px] flex-col justify-between rounded-xl border px-5 py-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-[#4aa988]"
                      style={{
                        zIndex: isSelected ? 20 : idx + 1,
                        transform: `translate(-50%, calc(-50% + ${yOffset.toFixed(1)}px)) rotateX(56deg) rotateZ(-28deg)`,
                        background: isSelected
                          ? "linear-gradient(135deg, rgba(23, 107, 80, 0.44) 0%, rgba(17, 24, 23, 0.98) 72%)"
                          : "linear-gradient(135deg, rgba(32, 41, 37, 0.96) 0%, rgba(17, 24, 23, 0.96) 100%)",
                        borderColor: isSelected
                          ? "rgba(74, 169, 136, 0.92)"
                          : "rgba(48, 59, 53, 0.95)",
                        boxShadow: isSelected
                          ? "0 18px 36px rgba(0, 0, 0, 0.6), 0 0 0 1px rgba(74, 169, 136, 0.3)"
                          : "0 10px 24px rgba(0, 0, 0, 0.45)",
                        transition: reduced
                          ? "none"
                          : "transform 340ms cubic-bezier(0.22, 1, 0.36, 1), border-color 180ms ease, background 180ms ease, box-shadow 220ms ease",
                      }}
                    >
                      <div className="space-y-1.5">
                        <p className="truncate font-mono text-[10px] text-chrome-muted">
                          {layer.components.slice(0, 3).join(" · ")}
                        </p>
                        <div className="h-px w-full bg-gradient-to-r from-[#2e8b6c]/60 via-[#303b35] to-transparent" />
                      </div>
                      <div className="flex items-center justify-between gap-2 pt-2">
                        <span className="flex min-w-0 items-center gap-2">
                          <span
                            className={`shrink-0 font-mono text-xs font-semibold ${
                              isSelected ? "text-[#6cd0ad]" : "text-chrome-muted"
                            }`}
                          >
                            {layer.index}
                          </span>
                          <span className="truncate text-[13px] font-semibold text-chrome-ink">
                            {layer.shortTitle}
                          </span>
                        </span>
                        <LayerIcon
                          className={`h-4 w-4 shrink-0 ${
                            isSelected ? "text-[#6cd0ad]" : "text-chrome-muted"
                          }`}
                          aria-hidden="true"
                        />
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </div>

        {/* Mobile/Tablet Clean Stacked Layer Cards */}
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:hidden">
          {[...LAYERS].reverse().map((layer) => {
            const LayerIcon = layer.icon;
            const isSelected = layer.id === selectedId;
            return (
              <button
                key={layer.id}
                type="button"
                onClick={() => setSelectedId(layer.id)}
                aria-pressed={isSelected}
                className={`flex items-center justify-between gap-3 rounded-xl border px-4 py-3.5 text-left transition-colors ${
                  isSelected
                    ? "border-[#2e8b6c]/80 bg-[#176b50]/20 text-chrome-ink"
                    : "border-chrome-border bg-chrome-surface/70 text-chrome-muted hover:text-chrome-ink"
                }`}
              >
                <span className="flex min-w-0 items-center gap-3">
                  <span className="shrink-0 font-mono text-xs font-semibold text-[#4aa988]">
                    {layer.index}
                  </span>
                  <span className="truncate text-sm font-medium">{layer.shortTitle}</span>
                </span>
                <LayerIcon className="h-4 w-4 shrink-0" aria-hidden="true" />
              </button>
            );
          })}
        </div>

        {/* Sharp Foreground Layer Details Panel */}
        <div className="space-y-5 lg:col-span-5">
          <div className="rounded-xl border border-chrome-border bg-chrome-surface/90 p-6 shadow-modal backdrop-blur-md">
            <div className="flex items-center justify-between border-b border-chrome-border pb-4">
              <span className="font-mono text-xs font-semibold text-[#4aa988]">
                Layer {activeLayer.index} of 06
              </span>
              <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#2e8b6c]/40 bg-[#176b50]/20 text-[#6cd0ad]">
                <ActiveIcon className="h-4 w-4" aria-hidden="true" />
              </span>
            </div>

            <h3 className="mt-4 text-xl font-semibold tracking-tight text-chrome-ink">
              {activeLayer.title}
            </h3>
            <p className="mt-2.5 text-sm leading-relaxed text-chrome-muted">
              {activeLayer.summary}
            </p>

            <div className="mt-5 border-t border-chrome-border pt-4">
              <p className="mb-2.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-chrome-muted">
                Core Components
              </p>
              <div className="flex flex-wrap gap-2">
                {activeLayer.components.map((item) => (
                  <span
                    key={item}
                    className="rounded-md border border-chrome-border bg-chrome px-2.5 py-1 font-mono text-[11px] text-chrome-ink"
                  >
                    {item}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <div className="hidden grid-cols-2 gap-2 lg:grid xl:grid-cols-3">
            {LAYERS.map((layer) => {
              const isSelected = layer.id === selectedId;
              return (
                <button
                  key={layer.id}
                  type="button"
                  onClick={() => setSelectedId(layer.id)}
                  className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-2 text-left text-[11px] transition-colors ${
                    isSelected
                      ? "border-[#2e8b6c]/75 bg-[#176b50]/25 font-semibold text-chrome-ink"
                      : "border-chrome-border bg-chrome-surface/50 text-chrome-muted hover:text-chrome-ink"
                  }`}
                >
                  <span className="shrink-0 font-mono text-[10px] text-[#4aa988]">
                    {layer.index}
                  </span>
                  <span className="truncate">{layer.shortTitle}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
