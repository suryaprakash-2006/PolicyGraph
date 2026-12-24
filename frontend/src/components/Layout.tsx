import { useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  ClipboardCheck,
  FileSearch,
  FileText,
  GitBranch,
  History,
  LayoutDashboard,
  Scale,
  ShieldCheck,
  Menu,
  X,
} from "lucide-react";
import { api } from "../api/client";
import type { HealthResponse } from "../types/api";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/policies", label: "Policy Explorer", icon: FileText },
  { to: "/compare", label: "Payer Comparison", icon: Scale },
  { to: "/evidence", label: "Evidence Viewer", icon: FileSearch },
  { to: "/graph", label: "Reasoning Graph", icon: GitBranch },
  { to: "/payment-integrity", label: "Payment Integrity", icon: ShieldCheck },
  { to: "/versions", label: "Version Timeline", icon: History },
  { to: "/validation", label: "Validation Panel", icon: ClipboardCheck },
];

export function Layout() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .getHealth()
      .then((res) => {
        if (active) setHealth(res);
      })
      .catch(() => {
        if (active) setHealth(null);
      });
    return () => {
      active = false;
    };
  }, []);

  const mockActive = health?.mock_data_active ?? false;

  const sidebarContent = (
    <div className="flex h-full flex-col bg-navy-800 text-slate-100">
      <div className="flex items-center justify-between border-b border-white/10 px-5 py-4">
        <Link to="/" className="flex items-center gap-2.5 group" title="Return to landing page">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-600 text-white transition-colors group-hover:bg-teal-500">
            <Activity className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-semibold leading-tight text-white">PolicyGraph</p>
            <p className="text-[11px] font-medium tracking-wide text-teal-300">SENTINEL</p>
          </div>
        </Link>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded p-1 text-slate-300 hover:bg-white/10 lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Primary Navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-teal-600/20 text-white ring-1 ring-inset ring-teal-400/40"
                  : "text-slate-300 hover:bg-white/10 hover:text-white"
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-white/10 px-4 py-3 text-[11px] text-slate-300">
        <p className="font-semibold text-slate-100">EXL × IIT Madras Shaastra 2027</p>
        <p className="mt-0.5 text-slate-400">
          API Status:{" "}
          <span
            className={
              health?.status === "ok" ? "text-emerald-300 font-medium" : "text-amber-300 font-medium"
            }
          >
            {health ? health.status.toUpperCase() : "CONNECTING"}
          </span>
        </p>
        <p className="mt-0.5 text-slate-400">
          DB: {health?.database.status === "ok" ? "Connected" : "Checking"}
        </p>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-canvas">
      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-64 shadow-xl">{sidebarContent}</div>
          <button
            type="button"
            className="flex-1 bg-slate-900/50"
            aria-label="Dismiss menu overlay"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 py-3 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-700 hover:bg-slate-50 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <h1 className="text-sm font-semibold text-slate-900 sm:text-base">
                Healthcare Payer Policy Benchmarking &amp; Payment Integrity
              </h1>
              <p className="text-[11px] leading-snug text-slate-500 sm:text-xs">
                Evidence-backed decision support for human review — not fraud or clinical determinations
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {mockActive ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900">
                <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
                MOCK ADAPTER DATA
              </span>
            ) : null}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
