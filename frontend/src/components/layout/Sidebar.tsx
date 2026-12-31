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
    <div className="flex h-full flex-col bg-surface">
      <div className="flex h-16 items-center justify-between border-b border-border-subtle px-4">
        <div className="flex items-center gap-3 overflow-hidden">
          <div className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border-strong bg-canvas text-sm font-bold text-ink-primary">
            F
            <span
              className="absolute bottom-1.5 right-1.5 h-1.5 w-1.5 rounded-full bg-accent"
              aria-hidden="true"
            />
          </div>
          {!collapsed ? (
            <div className="min-w-0">
              <span className="block truncate text-[15px] font-semibold tracking-tight text-ink-primary">
                FinNews
              </span>
              <span className="block truncate text-[10px] font-medium uppercase tracking-[0.14em] text-ink-muted">
                Financial Research
              </span>
            </div>
          ) : null}
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-lg p-1.5 text-ink-muted hover:bg-surface-hover hover:text-ink-primary lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 overflow-y-auto px-3 py-5">
        <div className="space-y-6">
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              {!collapsed ? (
                <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-ink-muted">
                  {group.title}
                </p>
              ) : null}
              <ul className="space-y-1">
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
                          `relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-all duration-150 ${
                            isActive
                              ? "border-l-2 border-accent bg-surface-hover text-ink-primary"
                              : "border-l-2 border-transparent text-ink-muted hover:bg-surface-tint hover:text-ink-primary"
                          } ${collapsed ? "justify-center px-2" : ""}`
                        }
                      >
                        {({ isActive }) => (
                          <>
                            <Icon
                              className={`h-4 w-4 shrink-0 ${
                                isActive ? "text-accent-soft" : "text-ink-muted"
                              }`}
                              aria-hidden="true"
                            />
                            {!collapsed ? <span className="truncate">{item.label}</span> : null}
                          </>
                        )}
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
          className="hidden w-full items-center justify-center gap-2 rounded-lg border border-border-subtle bg-surface-tint px-3 py-2 text-[11px] font-medium text-ink-secondary hover:border-border-strong hover:text-ink-primary lg:flex"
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
          <p className="mt-2.5 text-center text-[10px] font-medium text-ink-muted">
            Global Intelligence Suite
          </p>
        ) : null}
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-border-subtle bg-surface transition-[width] duration-200 lg:block ${
          collapsed ? "w-[72px]" : "w-64"
        }`}
      >
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-[2px]"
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
