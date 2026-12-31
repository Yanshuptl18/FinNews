import { useRef, useState } from "react";
import { ArrowDown, Database, FileText, Globe2, Layers, Search, Sparkles } from "lucide-react";
import { useSectionScrollProgress } from "../../hooks/useScrollProgress";
import { useCanHover, useReducedMotion } from "../../hooks/useMotion";

interface ArchitectureLayer {
  id: string;
  index: string;
  title: string;
  shortTitle: string;
  icon: typeof Globe2;
  summary: string;
  highlights: string[];
}

const LAYERS: ArchitectureLayer[] = [
  {
    id: "sources",
    index: "01",
    title: "Financial Sources",
    shortTitle: "Financial Sources",
    icon: Globe2,
    summary:
      "Public regulatory filings, central bank announcements, global financial news, and official economic releases.",
    highlights: ["Regulatory Filings", "Central Banks", "Financial News", "Economic Data"],
  },
  {
    id: "processing",
    index: "02",
    title: "Document Processing",
    shortTitle: "Document Processing",
    icon: FileText,
    summary:
      "Cleans incoming records, respects publisher licensing, removes duplicates, links companies, and groups related events.",
    highlights: ["Deduplication", "Company Linking", "Event Clustering", "Sentiment"],
  },
  {
    id: "knowledge",
    index: "03",
    title: "Structured Knowledge Store",
    shortTitle: "Knowledge Store",
    icon: Database,
    summary:
      "Organizes processed passages, meaning-based search vectors, keyword terms, companies, and event timelines in one place.",
    highlights: ["Passage Vectors", "Keyword Index", "Company Records", "Event Links"],
  },
  {
    id: "retrieval",
    index: "04",
    title: "Hybrid Retrieval & Reranking",
    shortTitle: "Hybrid Retrieval",
    icon: Search,
    summary:
      "Combines meaning similarity with exact keyword matching, adjusts weighting by question type, and ranks the strongest evidence.",
    highlights: ["Semantic Search", "Exact Keywords", "Adaptive Weighting", "Reranking"],
  },
  {
    id: "research",
    index: "05",
    title: "AI Research Engine",
    shortTitle: "AI Research",
    icon: Sparkles,
    summary:
      "Breaks down complex questions, checks whether stored sources cover the topic thoroughly, and coordinates concise synthesis.",
    highlights: ["Question Planning", "Coverage Check", "Research Synthesis"],
  },
  {
    id: "answers",
    index: "06",
    title: "Grounded Answers with Citations",
    shortTitle: "Cited Answers",
    icon: Layers,
    summary:
      "Links every supported claim back to its source document, flags conflicting reports, and declines to guess on weak evidence.",
    highlights: ["Source Citations", "Contradictions", "Safe Abstention"],
  },
];

type ViewMode = "auto" | "exploded" | "assembled";

const MODE_OPTIONS: { id: ViewMode; label: string }[] = [
  { id: "auto", label: "Scroll View" },
  { id: "exploded", label: "Exploded" },
  { id: "assembled", label: "Assembled" },
];

export function ExplodedArchitecture3D() {
  const sectionRef = useRef<HTMLDivElement>(null);
  const progress = useSectionScrollProgress(sectionRef);
  const reduced = useReducedMotion();
  const canHover = useCanHover();
  const [selectedId, setSelectedId] = useState<string>("retrieval");
  const [viewMode, setViewMode] = useState<ViewMode>("auto");
  const [stageTilt, setStageTilt] = useState({ rx: 0, ry: 0 });

  const rawScroll = Math.max(0, Math.min(1, (progress - 0.14) / 0.44));
  const scrollExplode = 0.36 + rawScroll * 0.64;
  const explodeFactor =
    viewMode === "exploded" ? 1 : viewMode === "assembled" ? 0.24 : reduced ? 1 : scrollExplode;

  const activeLayer = LAYERS.find((layer) => layer.id === selectedId) ?? LAYERS[0];
  const ActiveIcon = activeLayer.icon;
  const plateGapPx = 22 + explodeFactor * 36;

  return (
    <div ref={sectionRef} className="space-y-12">
      <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
        <div className="max-w-xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#3FF3F5]">
            How It Connects
          </p>
          <h2 className="mt-2 text-3xl font-semibold tracking-[-0.025em] text-[#F2F6F6] sm:text-4xl">
            Six layers. One grounded answer.
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-[#B0C7C3]">
            Scroll to separate the research pipeline or select any layer to trace how public
            financial sources become verified, cited answers.
          </p>
        </div>

        <div
          role="tablist"
          aria-label="Architecture view mode"
          className="inline-flex w-fit items-center gap-1 rounded-lg border border-[#277F78]/45 bg-[#0D1E1D] p-1"
        >
          {MODE_OPTIONS.map((opt) => {
            const active = viewMode === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setViewMode(opt.id)}
                className={`rounded-md px-3.5 py-1.5 text-xs font-medium transition-colors duration-150 ${
                  active
                    ? "border border-[#3FF3F5]/45 bg-[#277F78]/40 text-[#F2F6F6]"
                    : "border border-transparent text-[#96B1AE] hover:text-[#F2F6F6]"
                }`}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="grid grid-cols-1 items-center gap-10 lg:grid-cols-12 lg:gap-12">
        {/* Desktop Interactive 3D Isometric Stack */}
        <div className="hidden lg:col-span-7 lg:flex lg:items-center lg:justify-center">
          <div
            onMouseMove={(e) => {
              if (reduced || !canHover) return;
              const rect = e.currentTarget.getBoundingClientRect();
              const nx = ((e.clientX - rect.left) / Math.max(rect.width, 1) - 0.5) * 2;
              const ny = ((e.clientY - rect.top) / Math.max(rect.height, 1) - 0.5) * 2;
              setStageTilt({ rx: -ny * 4, ry: nx * 5 });
            }}
            onMouseLeave={() => setStageTilt({ rx: 0, ry: 0 })}
            className="relative flex h-[560px] w-full max-w-[580px] items-center justify-center rounded-2xl border border-[#277F78]/35 bg-[#0B1615] px-6 py-8"
          >
            {/* Moving ambient Ocean Green pool */}
            <div
              aria-hidden="true"
              className="fn-ambient-orb pointer-events-none absolute inset-x-14 bottom-10 h-32 rounded-full bg-[#277F78]/25 blur-3xl"
            />

            {/* Directional animated data-flow rail */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-y-14 left-6 flex flex-col items-center justify-between font-mono text-[10px] uppercase tracking-[0.14em] text-[#8CA3A1]"
            >
              <span className="text-[#3FF3F5]">Answer</span>
              <span className="relative my-2 flex flex-1 flex-col items-center justify-center">
                <span className="h-full w-px bg-gradient-to-t from-[#277F78] via-[#3FF3F5]/45 to-[#3FF3F5]" />
                <span className="fn-flow-pulse absolute left-1/2 h-2 w-2 -translate-x-1/2 rounded-full bg-[#3FF3F5] shadow-[0_0_10px_#3FF3F5]" />
                <span
                  className="fn-flow-pulse absolute left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-[#277F78]"
                  style={{ animationDelay: "1.4s" }}
                />
              </span>
              <span>Sources</span>
            </div>

            <div
              className="relative h-[460px] w-full max-w-[440px] origin-center scale-[0.9] xl:scale-100"
              style={{ perspective: "1400px" }}
            >
              <div
                className="relative h-full w-full"
                style={{
                  transformStyle: "preserve-3d",
                  transform: `rotateX(${stageTilt.rx.toFixed(2)}deg) rotateY(${stageTilt.ry.toFixed(2)}deg)`,
                  transition: reduced ? "none" : "transform 260ms cubic-bezier(0.22, 1, 0.36, 1)",
                }}
              >
                {LAYERS.map((layer, idx) => {
                  const LayerIcon = layer.icon;
                  const isSelected = layer.id === selectedId;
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
                      className="absolute left-1/2 top-1/2 flex h-[156px] w-[280px] flex-col justify-between rounded-xl border px-5 py-4 text-left outline-none focus-visible:ring-2 focus-visible:ring-[#3FF3F5]"
                      style={{
                        zIndex: isSelected ? 20 : idx + 1,
                        transform: `translate(-50%, calc(-50% + ${yOffset.toFixed(1)}px)) rotateX(56deg) rotateZ(-28deg)`,
                        background: isSelected
                          ? "linear-gradient(135deg, rgba(39, 127, 120, 0.56) 0%, rgba(11, 11, 12, 0.96) 78%)"
                          : "linear-gradient(135deg, rgba(22, 46, 44, 0.92) 0%, rgba(11, 11, 12, 0.95) 100%)",
                        borderColor: isSelected
                          ? "rgba(63, 243, 245, 0.8)"
                          : "rgba(39, 127, 120, 0.44)",
                        boxShadow: isSelected
                          ? "0 20px 42px rgba(0, 0, 0, 0.65), 0 0 0 1px rgba(63, 243, 245, 0.28)"
                          : "0 10px 24px rgba(0, 0, 0, 0.5)",
                        transition: reduced
                          ? "none"
                          : "transform 340ms cubic-bezier(0.22, 1, 0.36, 1), border-color 200ms ease, background 200ms ease, box-shadow 220ms ease",
                      }}
                    >
                      <div className="space-y-1.5">
                        <p className="truncate font-mono text-[10px] text-[#8CA3A1]">
                          {layer.highlights.slice(0, 3).join(" · ")}
                        </p>
                        <div className="h-px w-full bg-gradient-to-r from-[#277F78]/85 via-[#277F78]/25 to-transparent" />
                      </div>
                      <div className="flex items-center justify-between gap-2 pt-2">
                        <span className="flex min-w-0 items-center gap-2">
                          <span
                            className={`shrink-0 font-mono text-xs font-semibold ${
                              isSelected ? "text-[#3FF3F5]" : "text-[#63B5AE]"
                            }`}
                          >
                            {layer.index}
                          </span>
                          <span className="truncate text-[13px] font-semibold text-[#F2F6F6]">
                            {layer.shortTitle}
                          </span>
                        </span>
                        <LayerIcon
                          className={`h-4 w-4 shrink-0 ${
                            isSelected ? "text-[#3FF3F5]" : "text-[#63B5AE]"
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

        {/* Mobile/Tablet Flow List with directional connectors */}
        <div className="flex flex-col gap-1 lg:hidden">
          {[...LAYERS].reverse().map((layer, idx) => {
            const LayerIcon = layer.icon;
            const isSelected = layer.id === selectedId;
            return (
              <div key={layer.id}>
                <button
                  type="button"
                  onClick={() => setSelectedId(layer.id)}
                  aria-pressed={isSelected}
                  className={`flex w-full items-center justify-between gap-3 rounded-xl border px-4 py-3.5 text-left transition-colors ${
                    isSelected
                      ? "border-[#3FF3F5]/65 bg-[#277F78]/25 text-[#F2F6F6]"
                      : "border-[#277F78]/30 bg-[#0F1B1A] text-[#9BB0AF] hover:text-[#F2F6F6]"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-3">
                    <span
                      className={`shrink-0 font-mono text-xs font-semibold ${
                        isSelected ? "text-[#3FF3F5]" : "text-[#58AAA3]"
                      }`}
                    >
                      {layer.index}
                    </span>
                    <span className="truncate text-sm font-medium">{layer.shortTitle}</span>
                  </span>
                  <LayerIcon
                    className={`h-4 w-4 shrink-0 ${
                      isSelected ? "text-[#3FF3F5]" : "text-[#58AAA3]"
                    }`}
                    aria-hidden="true"
                  />
                </button>
                {idx < LAYERS.length - 1 ? (
                  <div className="flex justify-center py-0.5 text-[#3FF3F5]/70" aria-hidden="true">
                    <ArrowDown className="h-3 w-3 rotate-180" />
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>

        {/* Layer Specification Panel */}
        <div className="space-y-5 lg:col-span-5">
          <div
            key={activeLayer.id}
            className="fn-content-handoff rounded-2xl border border-[#277F78]/45 bg-[#10201F] p-6 sm:p-7"
          >
            <div className="flex items-center justify-between border-b border-[#277F78]/30 pb-4">
              <span className="font-mono text-xs font-semibold text-[#3FF3F5]">
                Layer {activeLayer.index} / 06
              </span>
              <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-[#3FF3F5]/35 bg-[#277F78]/25 text-[#3FF3F5]">
                <ActiveIcon className="h-4 w-4" aria-hidden="true" />
              </span>
            </div>

            <h3 className="mt-5 text-xl font-semibold tracking-tight text-[#F2F6F6]">
              {activeLayer.title}
            </h3>
            <p className="mt-2.5 text-sm leading-relaxed text-[#B0C7C3]">
              {activeLayer.summary}
            </p>

            <div className="mt-6 border-t border-[#277F78]/30 pt-5">
              <p className="mb-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#8CA3A1]">
                Key Responsibilities
              </p>
              <div className="flex flex-wrap gap-2">
                {activeLayer.highlights.map((item) => (
                  <span
                    key={item}
                    className="rounded-md border border-[#277F78]/45 bg-[#0B1413] px-2.5 py-1 text-[11px] font-medium text-[#D5E3E2]"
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
                  className={`flex items-center gap-2 rounded-lg border px-2.5 py-2 text-left text-[11px] transition-colors ${
                    isSelected
                      ? "border-[#3FF3F5]/60 bg-[#277F78]/35 font-semibold text-[#F2F6F6]"
                      : "border-[#277F78]/30 bg-[#0D1918] text-[#96B1AE] hover:border-[#277F78]/60 hover:text-[#F2F6F6]"
                  }`}
                >
                  <span
                    className={`shrink-0 font-mono text-[10px] ${
                      isSelected ? "text-[#3FF3F5]" : "text-[#58AAA3]"
                    }`}
                  >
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
