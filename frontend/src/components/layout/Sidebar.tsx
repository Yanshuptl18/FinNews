import { NavLink } from "react-router-dom";
import { X } from "lucide-react";
import { NAV_GROUPS } from "../../config/navigation";

interface SidebarProps {
  open: boolean;
  onClose: () => void;
}

export function Sidebar({ open, onClose }: SidebarProps) {
  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-black/60 backdrop-blur-sm lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-border-subtle bg-surface transition-transform duration-200 lg:static lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-border-subtle px-5">
          <NavLink to="/" onClick={onClose} className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-border-strong bg-surface-elevated">
              <span className="font-mono text-sm font-bold text-slate-100">F</span>
              <span className="-ml-0.5 mt-2 h-1.5 w-1.5 rounded-full bg-accent" />
            </div>
            <div>
              <div className="text-sm font-semibold tracking-tight text-slate-100">FinNews</div>
              <div className="text-[10px] font-medium uppercase tracking-widest text-slate-400">
                Intelligence
              </div>
            </div>
          </NavLink>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-surface-hover hover:text-slate-100 lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav
          aria-label="Primary navigation"
          className="flex-1 space-y-6 overflow-y-auto px-3 py-5"
        >
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              <div className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
                {group.title}
              </div>
              <ul className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.path}>
                      <NavLink
                        to={item.path}
                        end={item.path === "/"}
                        onClick={onClose}
                        className={({ isActive }) =>
                          `flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-[13px] transition-colors ${
                            isActive
                              ? "bg-accent-muted font-medium text-emerald-300"
                              : "text-slate-400 hover:bg-surface-hover hover:text-slate-100"
                          }`
                        }
                      >
                        <span className="flex min-w-0 items-center gap-2.5">
                          <Icon className="h-4 w-4 shrink-0" />
                          <span className="truncate">{item.label}</span>
                        </span>
                        {item.status === "planned" && (
                          <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-slate-600" />
                        )}
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        <div className="shrink-0 border-t border-border-subtle px-5 py-3.5 text-[11px] text-slate-400">
          <div className="flex items-center justify-between">
            <span>Public Research Platform</span>
            <span className="font-mono text-slate-500">v0.1.0</span>
          </div>
          <div className="mt-0.5 text-[10px] text-slate-500">
            No login required · Zero-budget architecture
          </div>
        </div>
      </aside>
    </>
  );
}
