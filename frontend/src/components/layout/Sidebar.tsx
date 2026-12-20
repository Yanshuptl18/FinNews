import { NavLink } from "react-router-dom";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { NAV_GROUPS } from "../../config/navigation";

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

export function Sidebar({
  mobileOpen,
  onCloseMobile,
  collapsed,
  onToggleCollapse,
}: SidebarProps) {
  const navContent = (
    <div className="flex h-full flex-col">
      <div className="flex h-14 items-center justify-between border-b border-border-subtle px-4">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent-muted text-sm font-bold text-accent-strong">
            F
          </div>
          {!collapsed ? (
            <div className="min-w-0">
              <span className="block truncate text-sm font-semibold tracking-tight text-ink-primary">
                FinNews
              </span>
              <span className="block truncate text-[10px] uppercase tracking-wider text-ink-muted">
                Research Platform
              </span>
            </div>
          ) : null}
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-md p-1 text-ink-muted hover:bg-surface-hover hover:text-ink-primary lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 overflow-y-auto px-2.5 py-4">
        <div className="space-y-5">
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              {!collapsed ? (
                <p className="mb-1.5 px-2.5 text-[10px] font-semibold uppercase tracking-widest text-ink-muted">
                  {group.title}
                </p>
              ) : null}
              <ul className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <li key={item.path}>
                      <NavLink
                        to={item.path}
                        end={item.path === "/"}
                        onClick={onCloseMobile}
                        title={collapsed ? item.label : undefined}
                        className={({ isActive }) =>
                          `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                            isActive
                              ? "bg-accent-muted text-accent-strong"
                              : "text-ink-secondary hover:bg-surface-hover hover:text-ink-primary"
                          } ${collapsed ? "justify-center" : ""}`
                        }
                      >
                        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                        {!collapsed ? <span className="truncate">{item.label}</span> : null}
                      </NavLink>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
      </nav>

      <div className="border-t border-border-subtle p-3">
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden w-full items-center justify-center gap-2 rounded-lg border border-border-subtle bg-surface-elevated px-2.5 py-1.5 text-[11px] font-medium text-ink-secondary hover:bg-surface-hover lg:flex"
        >
          {collapsed ? (
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          ) : (
            <>
              <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Collapse</span>
            </>
          )}
        </button>
        {!collapsed ? (
          <p className="mt-2.5 text-center text-[10px] text-ink-muted">
            Public Access · No Login · ₹0 Free Stack
          </p>
        ) : null}
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-border-subtle bg-surface transition-[width] duration-200 lg:block ${
          collapsed ? "w-16" : "w-60"
        }`}
      >
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-64 border-r border-border-subtle bg-surface shadow-2xl">
            {navContent}
          </aside>
        </div>
      ) : null}
    </>
  );
}
