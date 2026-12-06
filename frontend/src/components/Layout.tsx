import { useState } from "react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Database,
  GitCompare,
  Menu,
  ShieldCheck,
  X,
} from "lucide-react";
import type { OverviewStats } from "../types/api";

export type SectionId =
  | "overview"
  | "explorer"
  | "twins"
  | "evaluation"
  | "validation"
  | "methodology";

interface NavItem {
  id: SectionId;
  label: string;
  shortDesc: string;
  icon: typeof Activity;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Research Overview", shortDesc: "Pipeline & live metrics", icon: Activity },
  { id: "explorer", label: "Dataset Explorer", shortDesc: "300 tasks & solver proofs", icon: Database },
  { id: "twins", label: "Counterfactual Twin Lab", shortDesc: "Paired diffs & playground", icon: GitCompare },
  { id: "evaluation", label: "Model Evaluation", shortDesc: "Live status, mocks & charts", icon: BarChart3 },
  { id: "validation", label: "Validation Laboratory", shortDesc: "Mutation testing & gates", icon: ShieldCheck },
  { id: "methodology", label: "Methodology & Docs", shortDesc: "Semantics, CLI & exports", icon: BookOpen },
];

interface Props {
  active: SectionId;
  onSelect: (id: SectionId) => void;
  overview: OverviewStats | null;
  backendError: string | null;
  children: React.ReactNode;
}

export function Layout({ active, onSelect, overview, backendError, children }: Props) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const navContent = (
    <div className="flex h-full flex-col justify-between bg-[#0E0E10] border-r border-[#27272A] p-4">
      <div>
        <div className="flex items-center gap-3 px-2 py-2 border-b border-[#27272A] pb-4 mb-4">
          <div className="h-9 w-9 rounded-lg bg-[#818CF8]/10 border border-[#818CF8]/30 flex items-center justify-center text-[#818CF8] font-mono font-bold text-sm">
            FT
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-[#E4E4E7]">FlowTrace AI</div>
            <div className="text-[11px] text-zinc-400 font-medium">
              Visual Intelligence Laboratory
            </div>
          </div>
        </div>

        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = active === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelect(item.id);
                  setMobileOpen(false);
                }}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-left transition-colors border ${
                  isActive
                    ? "bg-[#18181B] border-[#818CF8]/40 text-[#E4E4E7]"
                    : "border-transparent text-zinc-400 hover:bg-[#121214] hover:text-[#E4E4E7]"
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    isActive ? "text-[#818CF8]" : "text-zinc-500"
                  }`}
                />
                <div className="min-w-0">
                  <div className="text-xs font-semibold truncate">{item.label}</div>
                  <div className="text-[11px] text-zinc-500 truncate">{item.shortDesc}</div>
                </div>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="mt-6 rounded-lg border border-[#27272A] bg-[#121214] p-3 text-[11px] space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-zinc-400 font-medium">Backend API</span>
          {backendError ? (
            <span className="inline-flex items-center gap-1.5 text-rose-300/90 font-mono">
              <span className="h-1.5 w-1.5 rounded-full bg-rose-400/80" /> Offline
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-emerald-300/90 font-mono">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400/80" /> Connected
            </span>
          )}
        </div>
        {overview && (
          <>
            <div className="flex items-center justify-between text-zinc-400">
              <span>Live Models</span>
              <span
                className={`font-mono ${
                  overview.successful_live_experiments_count > 0
                    ? "text-emerald-300/90"
                    : "text-zinc-300"
                }`}
              >
                {overview.successful_live_experiments_count > 0
                  ? `${overview.successful_live_experiments_count} active`
                  : overview.live_evaluation_status === "blocked"
                    ? "Auth Blocked"
                    : "Pending"}
              </span>
            </div>
            <div className="flex items-center justify-between text-zinc-400">
              <span>Mock Runs</span>
              <span className="font-mono text-zinc-300">{overview.mock_experiments_count}</span>
            </div>
          </>
        )}
        <div className="pt-1 border-t border-[#27272A] text-[10px] text-zinc-500">
          Seeing is not understanding. • Track 2
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#0A0A0B] text-[#E4E4E7] schematic-grid">
      <aside className="hidden lg:block w-[17rem] shrink-0 sticky top-0 h-screen">
        {navContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-72 h-full">{navContent}</div>
          <div
            className="flex-1 bg-black/70"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 bg-[#0E0E10]/95 backdrop-blur border-b border-[#27272A]">
          <div className="flex items-center gap-2.5">
            <div className="h-7 w-7 rounded bg-[#818CF8]/15 border border-[#818CF8]/35 flex items-center justify-center text-[#818CF8] font-mono font-bold text-xs">
              FT
            </div>
            <span className="text-sm font-semibold text-[#E4E4E7]">FlowTrace AI</span>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            className="p-1.5 rounded-md border border-[#27272A] text-zinc-300 hover:bg-[#18181B]"
            aria-label="Toggle navigation"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1440px] w-full mx-auto">
          {backendError && (
            <div className="mb-6 rounded-lg border border-rose-900/50 bg-rose-950/20 p-4 text-sm text-rose-200/90">
              <div className="font-semibold text-rose-300">
                Backend Connection Unavailable
              </div>
              <p className="mt-1 text-xs text-zinc-300">
                Could not reach FastAPI service ({backendError}). Start the backend with{" "}
                <code className="px-1.5 py-0.5 rounded bg-black/40 font-mono">
                  python -m uvicorn flowtrace.api.app:app --host 127.0.0.1 --port 8000
                </code>{" "}
                — FlowTrace never substitutes fabricated fallback metrics.
              </p>
            </div>
          )}
          {children}
        </main>
      </div>
    </div>
  );
}
