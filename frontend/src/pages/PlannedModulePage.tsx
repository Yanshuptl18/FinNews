import { ArrowLeft, CalendarClock, Check } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import type { NavItem } from "../config/navigation";

interface PlannedModulePageProps {
  item: NavItem;
}

export function PlannedModulePage({ item }: PlannedModulePageProps) {
  const Icon = item.icon;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Link
        to="/"
        className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 transition-colors hover:text-slate-100"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to Global Dashboard
      </Link>

      <Card className="space-y-5 p-6 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-border-strong bg-surface-elevated">
              <Icon className="h-5 w-5 text-emerald-400" />
            </div>
            <div>
              <h2 className="text-lg font-semibold text-slate-50">{item.label}</h2>
              <p className="text-xs text-slate-500">FinNews Module · Not Yet Implemented</p>
            </div>
          </div>
          <Badge variant="amber">
            <CalendarClock className="h-3 w-3" />
            Scheduled for {item.phase}
          </Badge>
        </div>

        <p className="text-sm leading-relaxed text-slate-300">{item.description}</p>

        <div className="rounded-xl border border-border-subtle bg-surface-elevated p-4">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Planned Capabilities
          </div>
          <ul className="mt-3 space-y-2.5">
            {item.plannedCapabilities.map((capability) => (
              <li key={capability} className="flex items-start gap-2.5 text-sm text-slate-300">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" />
                <span>{capability}</span>
              </li>
            ))}
          </ul>
        </div>

        <p className="text-xs leading-relaxed text-slate-500">
          To keep FinNews strictly grounded in verified sources, no mock financial articles,
          synthetic charts, or simulated AI responses are rendered before this module&apos;s
          backend pipeline is implemented.
        </p>
      </Card>
    </div>
  );
}
