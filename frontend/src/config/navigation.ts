import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Bookmark,
  Bot,
  Building2,
  Cpu,
  Database,
  FileText,
  Gauge,
  GitCompare,
  Globe,
  Layers,
  LayoutDashboard,
  LineChart,
  Newspaper,
  Radar,
  ShieldCheck,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  path: string;
  icon: LucideIcon;
  phase: string;
  status: "active" | "planned";
  description: string;
  plannedCapabilities: string[];
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  {
    title: "Overview",
    items: [
      {
        label: "Global Dashboard",
        path: "/",
        icon: LayoutDashboard,
        phase: "Phase 1",
        status: "active",
        description:
          "Primary landing workspace displaying live backend health and the rollout status of FinNews modules.",
        plannedCapabilities: [
          "Live global market & macro digest from verified ingested sources",
          "Top clustered financial events with provenance links",
          "Daily sentiment overview once Phase 3 processing is live",
        ],
      },
      {
        label: "Market Overview",
        path: "/market-overview",
        icon: LineChart,
        phase: "Phase 8",
        status: "planned",
        description:
          "Consolidated snapshot of macro indicators and major sector developments backed by public sources.",
        plannedCapabilities: [
          "Cross-region economic indicators from World Bank & FRED",
          "Sector news volume and headline polarity",
          "Source coverage and freshness transparency",
        ],
      },
      {
        label: "Trending Developments",
        path: "/trending",
        icon: TrendingUp,
        phase: "Phase 3",
        status: "planned",
        description:
          "Fastest-moving financial event clusters detected across multiple independent publishers.",
        plannedCapabilities: [
          "Cross-publisher event clustering and deduplication",
          "Source count and timeline progression per development",
          "Direct links to original publisher articles and filings",
        ],
      },
    ],
  },
  {
    title: "Discover",
    items: [
      {
        label: "Live Financial News",
        path: "/news",
        icon: Newspaper,
        phase: "Phase 2",
        status: "planned",
        description:
          "Real-time searchable feed of normalized financial articles, announcements, and regulatory releases.",
        plannedCapabilities: [
          "GDELT, official RSS, SEC EDGAR, and regulator ingestion",
          "Clear provenance badges (metadata-only, snippet-only, permitted full text)",
          "Separate publisher timestamp and ingestion timestamp display",
        ],
      },
      {
        label: "Trending Companies",
        path: "/companies/trending",
        icon: Building2,
        phase: "Phase 3",
        status: "planned",
        description:
          "Companies attracting unusual reporting volume or significant event activity.",
        plannedCapabilities: [
          "Entity resolution linked to official tickers and CIK identifiers",
          "Mention velocity and sentiment shifts over rolling windows",
          "Links directly into Company Intelligence Profiles",
        ],
      },
      {
        label: "Industry Explorer",
        path: "/industries",
        icon: Layers,
        phase: "Phase 3",
        status: "planned",
        description:
          "Sector-by-sector view of news coverage, emerging risks, and regulatory developments.",
        plannedCapabilities: [
          "Industry taxonomy mapped to resolved company entities",
          "Top events and regulatory filings per sector",
          "Multi-source coverage distribution",
        ],
      },
      {
        label: "Global Economic News",
        path: "/economics/news",
        icon: Globe,
        phase: "Phase 2",
        status: "planned",
        description:
          "Macroeconomic policy updates from central banks, regulators, and international news sources.",
        plannedCapabilities: [
          "Central bank and regulator feed connectors",
          "Country and region filtering",
          "Cross-links to World Bank & FRED indicator series",
        ],
      },
    ],
  },
  {
    title: "Research",
    items: [
      {
        label: "AI Research Assistant",
        path: "/research/assistant",
        icon: Bot,
        phase: "Phase 5–6",
        status: "planned",
        description:
          "Citation-grounded research assistant powered by hybrid RAG and free-tier cloud LLM APIs (no Ollama).",
        plannedCapabilities: [
          "Hybrid dense (pgvector) + sparse (true BM25) retrieval with RRF fusion",
          "Traceable citations showing title, publisher, date, and original URL",
          "Fact vs. reported claim vs. interpretation vs. hypothetical labeling",
          "Explicit quota-exhaustion and insufficient-evidence messages",
        ],
      },
      {
        label: "Company Intelligence",
        path: "/research/companies",
        icon: Building2,
        phase: "Phase 7",
        status: "planned",
        description:
          "Structured research dossiers combining news coverage, SEC filings, sentiment, and event timelines.",
        plannedCapabilities: [
          "Recent developments and official filings timeline",
          "Key risks, opportunities, and contradiction flags",
          "All metrics strictly derived from stored source records",
        ],
      },
      {
        label: "Company Comparison",
        path: "/research/compare",
        icon: GitCompare,
        phase: "Phase 7",
        status: "planned",
        description:
          "Side-by-side analysis comparing how two companies are evolving across news, events, and filings.",
        plannedCapabilities: [
          "Comparative event timelines and sentiment distributions",
          "Evidence-grounded differentiation summary",
          "Coverage bias and data-gap warnings",
        ],
      },
      {
        label: "Event Intelligence",
        path: "/research/events",
        icon: Radar,
        phase: "Phase 3",
        status: "planned",
        description:
          "Deep dive into clustered corporate, regulatory, earnings, and macroeconomic events.",
        plannedCapabilities: [
          "Multi-source event grouping and timeline tracking",
          "Affected companies and industries",
          "Contradictory reporting indicators",
        ],
      },
      {
        label: "Risk & Opportunity",
        path: "/research/risks",
        icon: AlertTriangle,
        phase: "Phase 7",
        status: "planned",
        description:
          "Evidence-backed synthesis of emerging financial risks and opportunities across sectors and issuers.",
        plannedCapabilities: [
          "Distinction between verified facts and analyst/publisher claims",
          "Time-aware weighting emphasizing recent developments",
          "Direct citations to supporting records",
        ],
      },
    ],
  },
  {
    title: "Analytics",
    items: [
      {
        label: "Sentiment Analytics",
        path: "/analytics/sentiment",
        icon: BarChart3,
        phase: "Phase 3",
        status: "planned",
        description:
          "Aggregate news polarity distributions across companies, sectors, and publishers.",
        plannedCapabilities: [
          "Historical sentiment series built from ingested documents",
          "Publisher divergence views",
          "Transparent scoring methodology",
        ],
      },
      {
        label: "Economic Intelligence",
        path: "/analytics/economics",
        icon: Activity,
        phase: "Phase 2",
        status: "planned",
        description:
          "Macroeconomic indicator dashboards powered by World Bank Open Data and FRED.",
        plannedCapabilities: [
          "Inflation, GDP, rates, and employment series",
          "Last-updated timestamps and source attributions",
          "Recharts visualizations from real API observations",
        ],
      },
      {
        label: "Industry Trends",
        path: "/analytics/industries",
        icon: LineChart,
        phase: "Phase 8",
        status: "planned",
        description:
          "Longitudinal trends tracking reporting intensity and recurring themes by industry.",
        plannedCapabilities: [
          "Rolling mention counts and theme shifts",
          "Sector-level event density",
          "Exportable research snapshots",
        ],
      },
    ],
  },
  {
    title: "Workspace",
    items: [
      {
        label: "Watchlists",
        path: "/workspace/watchlists",
        icon: Bookmark,
        phase: "Phase 8",
        status: "planned",
        description:
          "Public, browser-local watchlists saved in localStorage — no login or account required.",
        plannedCapabilities: [
          "Track companies, tickers, and topics in browser localStorage",
          "Import/export JSON watchlist backups",
          "Zero server-side personal data storage",
        ],
      },
      {
        label: "Saved Research",
        path: "/workspace/saved",
        icon: FileText,
        phase: "Phase 8",
        status: "planned",
        description:
          "Locally pinned research answers, comparisons, and bookmarked articles stored in your browser.",
        plannedCapabilities: [
          "Save citation-backed research briefs locally",
          "Retain original source URLs and timestamps",
        ],
      },
      {
        label: "Research Reports",
        path: "/workspace/reports",
        icon: FileText,
        phase: "Phase 7",
        status: "planned",
        description:
          "Structured automated financial research briefs generated strictly from verified corpus evidence.",
        plannedCapabilities: [
          "Company and industry briefing templates",
          "Full citation appendices and confidence notices",
        ],
      },
      {
        label: "Alerts",
        path: "/workspace/alerts",
        icon: Bell,
        phase: "Phase 8",
        status: "planned",
        description:
          "In-browser alerts highlighting new developments matching your localStorage watchlist.",
        plannedCapabilities: [
          "Client-side matching against ingested events",
          "No email or account signup required",
        ],
      },
    ],
  },
  {
    title: "System",
    items: [
      {
        label: "Data Source Status",
        path: "/system/sources",
        icon: Database,
        phase: "Phase 2",
        status: "planned",
        description:
          "Health, license posture, and actual coverage metrics for every public data connector.",
        plannedCapabilities: [
          "Connector uptime and last-success timestamps",
          "Honest reporting of metadata vs. snippet vs. full-text availability",
        ],
      },
      {
        label: "Ingestion Monitoring",
        path: "/system/ingestion",
        icon: Activity,
        phase: "Phase 2",
        status: "planned",
        description:
          "Audit log of scheduled GitHub Actions ingestion runs, deduplication counts, and retries.",
        plannedCapabilities: [
          "Per-run fetched, inserted, and deduplicated counters",
          "Failure summaries and recovery status",
        ],
      },
      {
        label: "AI Transparency",
        path: "/system/ai-transparency",
        icon: Cpu,
        phase: "Phase 6",
        status: "planned",
        description:
          "Visibility into cloud LLM providers, free-tier token usage, cache hit rates, and quota status.",
        plannedCapabilities: [
          "Live provider status (Google Gemini free tier / optional Groq)",
          "Zero-cost enforcement and quota-exhaustion notices",
        ],
      },
      {
        label: "RAG Evaluation",
        path: "/system/rag-evaluation",
        icon: Gauge,
        phase: "Phase 9",
        status: "planned",
        description:
          "Automated retrieval and citation-faithfulness benchmarks tracking research quality over time.",
        plannedCapabilities: [
          "Recall@k, RRF ranking metrics, and citation validity rates",
          "Insufficient-evidence detection precision",
        ],
      },
    ],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((group) => group.items);

export const CORE_COMMITMENTS = [
  {
    label: "Public Access",
    value: "No Login",
    detail: "No accounts, JWT, or signup. Preferences stay in localStorage.",
    icon: ShieldCheck,
  },
  {
    label: "Target Budget",
    value: "₹0",
    detail: "Open-source stack and verified free cloud tiers with no credit card.",
    icon: Database,
  },
  {
    label: "LLM Strategy",
    value: "Cloud API Only",
    detail: "Gemini API free tier (planned Phase 6). No Ollama or local LLMs.",
    icon: Cpu,
  },
  {
    label: "Evidence Policy",
    value: "Provenance First",
    detail: "Zero fabricated financial data, URLs, or mock AI responses.",
    icon: FileText,
  },
];
