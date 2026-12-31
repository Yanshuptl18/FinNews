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

  // Map scroll progress cleanly into a smooth 0..1 explode factor
  const scrollExplode = Math.max(0, Math.min(1, (progress - 0.14) / 0.45));
  const explodeFactor =
    viewMode === "exploded" ? 1 : viewMode === "assembled" ? 0.12 : reduced ? 1 : scrollExplode;

  const activeLayer = LAYERS.find((layer) => layer.id === selectedId) ?? LAYERS[0];
  const ActiveIcon = activeLayer.icon;

  return (
    <div ref={sectionRef} className="space-y-8">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[#4aa988]">
            System Architecture
          </p>
          <h2 className="mt-1.5 text-2xl font-semibold tracking-tight text-chrome-ink sm:text-4xl">
            Six layers. One grounded answer.
          </h2>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-chrome-muted">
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

      <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12">
        {/* Desktop 3D Isometric Exploded Stack */}
        <div className="hidden lg:col-span-7 lg:flex lg:min-h-[540px] lg:items-center lg:justify-center">
          <div
            className="relative h-[440px] w-full max-w-[520px]"
            style={{ perspective: "1500px" }}
          >
            {/* Subtle ambient floor light beneath the 3D stack */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-x-10 bottom-6 h-24 rounded-full bg-[#176b50]/20 blur-3xl"
            />

            <div
              className="relative h-full w-full"
              style={{
                transformStyle: "preserve-3d",
                transform: `rotateX(${(54 - explodeFactor * 4).toFixed(1)}deg) rotateZ(${(-34 + explodeFactor * 2).toFixed(1)}deg) translateZ(${(-20 * explodeFactor).toFixed(1)}px)`,
                transition: reduced ? "none" : "transform 360ms cubic-bezier(0.22, 1, 0.36, 1)",
              }}
            >
              {/* Connecting vertical emerald axis */}
              <div
                aria-hidden="true"
                className="pointer-events-none absolute left-1/2 top-1/2 h-px w-px"
                style={{
                  transformStyle: "preserve-3d",
                }}
              >
                <div
                  style={{
                    position: "absolute",
                    width: "2px",
                    height: `${Math.round(80 + explodeFactor * 290)}px`,
                    background:
                      "linear-gradient(180deg, rgba(74, 169, 136, 0.75) 0%, rgba(74, 169, 136, 0.08) 100%)",
                    transform: `translate(-50%, -50%) rotateX(90deg) translateY(${Math.round(explodeFactor * 145)}px)`,
                    transformOrigin: "center",
                    transition: reduced ? "none" : "height 300ms ease-out",
                  }}
                />
              </div>

              {LAYERS.map((layer, idx) => {
                const LayerIcon = layer.icon;
                const isSelected = layer.id === selectedId;
                const spacing = 14 + explodeFactor * 54;
                const zOffset = (idx - 2.5) * spacing + (isSelected ? 10 : 0);

                return (
                  <button
                    key={layer.id}
                    type="button"
                    onClick={() => setSelectedId(layer.id)}
                    onMouseEnter={() => setSelectedId(layer.id)}
                    aria-pressed={isSelected}
                    className="group absolute left-1/2 top-1/2 flex h-[210px] w-[300px] flex-col justify-between rounded-xl border p-5 text-left outline-none focus-visible:ring-2 focus-visible:ring-[#4aa988]"
                    style={{
                      transform: `translate(-50%, -50%) translateZ(${zOffset.toFixed(1)}px)`,
                      background: isSelected
                        ? "linear-gradient(135deg, rgba(23, 107, 80, 0.34) 0%, rgba(17, 24, 23, 0.96) 72%)"
                        : "linear-gradient(135deg, rgba(32, 41, 37, 0.92) 0%, rgba(17, 24, 23, 0.92) 100%)",
                      borderColor: isSelected
                        ? "rgba(74, 169, 136, 0.78)"
                        : "rgba(48, 59, 53, 0.9)",
                      boxShadow: isSelected
                        ? "0 20px 50px rgba(0, 0, 0, 0.55), 0 0 0 1px rgba(74, 169, 136, 0.25)"
                        : "0 12px 30px rgba(0, 0, 0, 0.42)",
                      transition: reduced
                        ? "none"
                        : "transform 280ms cubic-bezier(0.22, 1, 0.36, 1), border-color 180ms ease, background 180ms ease, box-shadow 220ms ease",
                    }}
                  >
                    <div className="flex items-center justify-between">
                      <span
                        className={`font-mono text-xs font-semibold ${
                          isSelected ? "text-[#6cd0ad]" : "text-chrome-muted"
                        }`}
                      >
                        {layer.index}
                      </span>
                      <LayerIcon
                        className={`h-4 w-4 ${
                          isSelected ? "text-[#6cd0ad]" : "text-chrome-muted"
                        }`}
                        aria-hidden="true"
                      />
                    </div>
                    <div>
                      <p className="text-sm font-semibold tracking-tight text-chrome-ink">
                        {layer.shortTitle}
                      </p>
                      <div className="mt-2 h-px w-full bg-gradient-to-r from-[#2e8b6c]/60 via-[#303b35] to-transparent" />
                      <p className="mt-2 font-mono text-[10px] text-chrome-muted">
                        {layer.components.slice(0, 2).join(" / ")}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Mobile/Tablet Layered Selector */}
        <div className="space-y-2 lg:hidden">
          {LAYERS.map((layer) => {
            const LayerIcon = layer.icon;
            const isSelected = layer.id === selectedId;
            return (
              <button
                key={layer.id}
                type="button"
                onClick={() => setSelectedId(layer.id)}
                className={`flex w-full items-center justify-between rounded-xl border px-4 py-3 text-left transition-colors ${
                  isSelected
                    ? "border-[#2e8b6c]/70 bg-[#176b50]/20 text-chrome-ink"
                    : "border-chrome-border bg-chrome-surface/70 text-chrome-muted"
                }`}
              >
                <span className="flex items-center gap-3">
                  <span className="font-mono text-xs text-[#4aa988]">{layer.index}</span>
                  <span className="text-sm font-medium">{layer.shortTitle}</span>
                </span>
                <LayerIcon className="h-4 w-4 shrink-0" aria-hidden="true" />
              </button>
            );
          })}
        </div>

        {/* Sharp Foreground Layer Details Panel */}
        <div className="space-y-5 lg:col-span-5">
          <div className="rounded-xl border border-chrome-border bg-chrome-surface/85 p-6 shadow-modal backdrop-blur-md">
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
            <p className="mt-2 text-sm leading-relaxed text-chrome-muted">{activeLayer.summary}</p>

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

          <div className="hidden grid-cols-3 gap-2 lg:grid">
            {LAYERS.map((layer) => {
              const isSelected = layer.id === selectedId;
              return (
                <button
                  key={layer.id}
                  type="button"
                  onClick={() => setSelectedId(layer.id)}
                  className={`rounded-lg border px-2.5 py-2 text-left text-[11px] transition-colors ${
                    isSelected
                      ? "border-[#2e8b6c]/70 bg-[#176b50]/20 font-semibold text-chrome-ink"
                      : "border-chrome-border bg-chrome-surface/50 text-chrome-muted hover:text-chrome-ink"
                  }`}
                >
                  <span className="mr-1.5 font-mono text-[10px] text-[#4aa988]">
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
