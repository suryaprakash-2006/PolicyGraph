import { useState } from "react";
import { Link } from "react-router-dom";
import { Activity, ArrowUpRight, Menu, X } from "lucide-react";

const LINKS = [
  { label: "Platform", href: "#platform" },
  { label: "Methodology", href: "#methodology" },
  { label: "Insights", href: "#insights" },
];

export function LandingNavbar() {
  const [open, setOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-white/10 bg-midnight-950/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1320px] items-center justify-between px-5 py-3.5 lg:px-8">
        <Link to="/" className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-sm border border-cyanx-400/40 bg-cyanx-500/15 text-cyanx-300">
            <Activity className="h-4 w-4" aria-hidden="true" />
          </span>
          <span className="font-display text-sm font-semibold tracking-tight text-white sm:text-base">
            PolicyGraph <span className="text-cyanx-400">Sentinel</span>
          </span>
        </Link>

        <nav className="hidden items-center gap-8 md:flex" aria-label="Landing Navigation">
          {LINKS.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="text-sm font-medium text-slate-300 transition-colors hover:text-white"
            >
              {link.label}
            </a>
          ))}
          <Link
            to="/dashboard"
            className="text-sm font-medium text-slate-300 transition-colors hover:text-white"
          >
            Dashboard
          </Link>
        </nav>

        <div className="flex items-center gap-3">
          <Link
            to="/dashboard"
            className="hidden items-center gap-1.5 rounded-sm border border-cyanx-400/50 bg-cyanx-500/15 px-3.5 py-2 text-xs font-semibold tracking-wide text-cyanx-300 transition-colors hover:bg-cyanx-400/25 hover:text-white sm:inline-flex"
          >
            Launch Dashboard
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            className="rounded-sm border border-white/15 p-2 text-slate-200 hover:bg-white/10 md:hidden"
            aria-label={open ? "Close menu" : "Open menu"}
            aria-expanded={open}
          >
            {open ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {open ? (
        <div className="border-t border-white/10 bg-midnight-950 px-5 py-4 md:hidden">
          <div className="flex flex-col gap-3">
            {LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                onClick={() => setOpen(false)}
                className="text-sm font-medium text-slate-200 hover:text-cyanx-300"
              >
                {link.label}
              </a>
            ))}
            <Link
              to="/dashboard"
              onClick={() => setOpen(false)}
              className="text-sm font-medium text-slate-200 hover:text-cyanx-300"
            >
              Dashboard
            </Link>
            <Link
              to="/dashboard"
              onClick={() => setOpen(false)}
              className="mt-1 inline-flex w-fit items-center gap-1.5 rounded-sm border border-cyanx-400/50 bg-cyanx-500/15 px-4 py-2 text-xs font-semibold text-cyanx-300"
            >
              Launch Dashboard
              <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      ) : null}
    </header>
  );
}
