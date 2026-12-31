import { NavLink } from "react-router-dom";
import { Info, PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { NAV_GROUPS } from "../../config/navigation";

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

function FinNewsLogoMark() {
  return (
    <svg
      width="28"
      height="28"
      viewBox="0 0 32 32"
      fill="none"
      className="shrink-0"
      aria-hidden="true"
    >
      <rect width="32" height="32" rx="8" fill="#0B0B0C" />
      <rect x="0.75" y="0.75" width="30.5" height="30.5" rx="7.25" stroke="#277F78" strokeOpacity="0.75" strokeWidth="1.25" />
      <rect x="8.5" y="18" width="3.2" height="6" rx="1" fill="#4C7370" />
      <rect x="14.4" y="13.5" width="3.2" height="10.5" rx="1" fill="#277F78" />
      <rect x="20.3" y="8" width="3.2" height="16" rx="1" fill="#3FF3F5" />
    </svg>
  );
}

export function Sidebar({
  mobileOpen,
  onCloseMobile,
  collapsed,
  onToggleCollapse,
}: SidebarProps) {
  const navContent = (
    <div className="flex h-full flex-col bg-chrome text-chrome-ink">
      <div
        className={`flex h-14 shrink-0 items-center border-b border-chrome-border px-4 ${
          collapsed ? "justify-center px-2" : "justify-between"
        }`}
      >
        <div className="flex items-center gap-2.5 overflow-hidden">
          <FinNewsLogoMark />
          {!collapsed ? (
            <div className="min-w-0 leading-tight">
              <span className="block truncate text-[15px] font-semibold tracking-tight text-chrome-ink">
                FinNews
              </span>
              <span className="block truncate text-[10px] font-medium uppercase tracking-[0.14em] text-chrome-muted">
                Intelligence
              </span>
            </div>
          ) : null}
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation menu"
          className="rounded-md p-1.5 text-chrome-muted hover:bg-chrome-surface hover:text-chrome-ink lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 overflow-y-auto px-2.5 py-5">
        <div className="space-y-6">
          {NAV_GROUPS.map((group, groupIndex) => (
            <div
              key={group.title}
              className={
                groupIndex > 0 && collapsed ? "border-t border-chrome-border pt-4" : undefined
              }
            >
              {!collapsed ? (
                <p className="mb-2 px-2.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-chrome-muted">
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
                        end={item.path === "/overview"}
                        onClick={onCloseMobile}
                        title={collapsed ? item.label : undefined}
                        className={({ isActive }) =>
                          `group relative flex items-center gap-2.5 rounded-lg py-2 text-[13px] font-medium transition-colors duration-150 ${
                            isActive
                              ? "bg-chrome-surface text-chrome-ink"
                              : "text-chrome-muted hover:bg-chrome-hover hover:text-chrome-ink"
                          } ${collapsed ? "justify-center px-2" : "px-2.5"}`
                        }
                      >
                        {({ isActive }) => (
                          <>
                            {isActive ? (
                              <span
                                className="absolute left-0 top-1.5 bottom-1.5 w-[2.5px] rounded-r-full bg-accent-soft"
                                aria-hidden="true"
                              />
                            ) : null}
                            <Icon
                              className={`h-4 w-4 shrink-0 transition-colors ${
                                isActive
                                  ? "text-accent-soft"
                                  : "text-chrome-muted group-hover:text-chrome-ink"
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

      <div className="shrink-0 space-y-1 border-t border-chrome-border p-2.5">
        <NavLink
          to="/"
          onClick={onCloseMobile}
          title={collapsed ? "About FinNews" : undefined}
          className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium text-chrome-muted hover:bg-chrome-surface hover:text-chrome-ink ${
            collapsed ? "justify-center px-2" : ""
          }`}
        >
          <Info className="h-4 w-4 shrink-0" aria-hidden="true" />
          {!collapsed ? <span className="truncate">About FinNews</span> : null}
        </NavLink>
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className={`hidden w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-chrome-muted hover:bg-chrome-surface hover:text-chrome-ink lg:flex ${
            collapsed ? "justify-center" : "justify-between"
          }`}
        >
          {!collapsed ? <span>Collapse sidebar</span> : null}
          {collapsed ? (
            <PanelLeftOpen className="h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="h-4 w-4 shrink-0" aria-hidden="true" />
          )}
        </button>
      </div>
    </div>
  );

  return (
    <>
      <aside
        className={`hidden shrink-0 border-r border-chrome-border bg-chrome transition-[width] duration-200 ease-out lg:block ${
          collapsed ? "w-[68px]" : "w-[244px]"
        }`}
      >
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#0B0B0C]/55 backdrop-blur-[2px] dark:bg-[#0B0B0C]/75"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-[260px] border-r border-chrome-border bg-chrome shadow-modal">
            {navContent}
          </aside>
        </div>
      ) : null}
    </>
  );
}
