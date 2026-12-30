import type { LucideIcon } from "lucide-react";
import {
  AlertTriangle,
  Bookmark,
  Bot,
  Building2,
  CalendarClock,
  FileText,
  FlaskConical,
  GitCompareArrows,
  Globe2,
  LayoutDashboard,
  Newspaper,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";

export interface NavItem {
  label: string;
  path: string;
  icon: LucideIcon;
  description: string;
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
        label: "Overview",
        path: "/",
        icon: LayoutDashboard,
        description: "Global financial intelligence overview",
      },
      {
        label: "Financial News",
        path: "/news",
        icon: Newspaper,
        description: "Search and inspect ingested news & filings",
      },
    ],
  },
  {
    title: "Intelligence",
    items: [
      {
        label: "Companies",
        path: "/companies",
        icon: Building2,
        description: "Canonical company discovery & profiles",
      },
      {
        label: "Competitor Analysis",
        path: "/competitors",
        icon: GitCompareArrows,
        description: "Compatibility-checked company comparisons",
      },
      {
        label: "Events",
        path: "/events",
        icon: CalendarClock,
        description: "Clustered financial events & qualitative analysis",
      },
      {
        label: "Risk Intelligence",
        path: "/risks",
        icon: AlertTriangle,
        description: "Evidence-backed risk findings",
      },
      {
        label: "Opportunities",
        path: "/opportunities",
        icon: TrendingUp,
        description: "Evidence-backed opportunity findings",
      },
      {
        label: "Macroeconomic Intelligence",
        path: "/macro",
        icon: Globe2,
        description: "World Bank & FRED economic indicators",
      },
    ],
  },
  {
    title: "Research",
    items: [
      {
        label: "AI Research Assistant",
        path: "/assistant",
        icon: Bot,
        description: "Grounded citation-verified research assistant",
      },
      {
        label: "Unified Research",
        path: "/research",
        icon: Sparkles,
        description: "Multi-module research orchestrator",
      },
      {
        label: "Research Reports",
        path: "/reports",
        icon: FileText,
        description: "Generate and inspect structured JSON reports",
      },
      {
        label: "Watchlist",
        path: "/watchlist",
        icon: Bookmark,
        description: "Saved companies stored in browser localStorage",
      },
      {
        label: "Model Benchmark",
        path: "/benchmark",
        icon: FlaskConical,
        description: "Cloud sentiment model evaluation & comparison",
      },
      {
        label: "RAG Evaluation",
        path: "/rag-benchmark",
        icon: ShieldCheck,
        description: "Real-world retrieval ablation, abstention & citation audit",
      },
    ],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((group) => group.items);
