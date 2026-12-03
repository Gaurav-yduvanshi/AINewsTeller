import {
  BookOpen,
  Calendar,
  Download,
  Moon,
  RefreshCw,
  Search,
  Settings,
  Sparkles,
  Sun,
} from "lucide-react";
import { IS_STATIC_MODE } from "../api/client";
import type { ActiveTab, ArchiveDateOut, HealthResponse } from "../types/digest";

interface HeaderBarProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
  digestDate: string;
  archiveDates: ArchiveDateOut[];
  onChangeDate: (date: string) => void;
  searchQuery: string;
  onChangeSearch: (q: string) => void;
  onRefresh: () => void;
  isRefreshing: boolean;
  health: HealthResponse | null;
  darkMode: boolean;
  onToggleDark: () => void;
  canInstallPwa: boolean;
  onInstallPwa: () => void;
  onOpenSources: () => void;
  epubUrl: string;
}

export function HeaderBar({
  activeTab,
  onSelectTab,
  digestDate,
  archiveDates,
  onChangeDate,
  searchQuery,
  onChangeSearch,
  onRefresh,
  isRefreshing,
  health,
  darkMode,
  onToggleDark,
  canInstallPwa,
  onInstallPwa,
  onOpenSources,
  epubUrl,
}: HeaderBarProps) {
  const providerLabel =
    health?.active_provider === "nvidia"
      ? "NVIDIA Nemotron"
      : health?.active_provider === "deterministic"
        ? "Deterministic"
        : health?.active_provider ?? "Loading";

  const navTabs: { id: ActiveTab; label: string }[] = [
    { id: "news", label: "AI World News" },
    { id: "papers", label: "Research & Code" },
    { id: "interview", label: "Interview Radar" },
    { id: "reader", label: "Digest Reader" },
    { id: "saved", label: "Saved" },
  ];

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur-md dark:border-slate-800 dark:bg-slate-950/90">
      <div className="mx-auto max-w-7xl px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-emerald-400 shadow-sm dark:bg-emerald-500/15">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-lg font-bold tracking-tight">ainews</span>
                <span
                  data-testid="provider-badge"
                  className="inline-flex items-center rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-500/20 dark:text-emerald-300"
                >
                  {providerLabel}
                </span>
              </div>
              <p className="hidden text-xs text-slate-500 sm:block dark:text-slate-400">
                Understand the AI world. Explore research. Prepare for interviews.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex items-center">
              <Calendar className="pointer-events-none absolute left-2.5 h-4 w-4 text-slate-400" />
              <select
                aria-label="Select edition date"
                value={digestDate}
                onChange={(e) => onChangeDate(e.target.value)}
                className="h-9 rounded-lg border border-slate-200 bg-white pl-8 pr-3 text-xs font-medium text-slate-700 focus:border-emerald-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              >
                {archiveDates.length === 0 ? (
                  <option value={digestDate}>{digestDate}</option>
                ) : (
                  archiveDates.map((d) => (
                    <option key={d.digest_date} value={d.digest_date}>
                      {d.digest_date} ({d.total})
                    </option>
                  ))
                )}
              </select>
            </div>

            {!IS_STATIC_MODE && (
              <button
                type="button"
                onClick={onRefresh}
                disabled={isRefreshing}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60 dark:bg-emerald-600 dark:hover:bg-emerald-500"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? "animate-spin" : ""}`} />
                <span className="hidden sm:inline">
                  {isRefreshing ? "Refreshing..." : "Refresh"}
                </span>
              </button>
            )}

            <a
              href={epubUrl}
              download
              title="Download today's EPUB edition"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              <BookOpen className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
              <span className="hidden sm:inline">.epub</span>
            </a>

            {canInstallPwa && (
              <button
                type="button"
                onClick={onInstallPwa}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-sky-600 px-2.5 text-xs font-semibold text-white hover:bg-sky-500"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Install App</span>
              </button>
            )}

            <button
              type="button"
              onClick={onToggleDark}
              aria-label="Toggle color theme"
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              type="button"
              onClick={onOpenSources}
              aria-label="Sources, health, and backup settings"
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Settings className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <nav className="hidden items-center gap-1 md:flex" aria-label="Primary sections">
            {navTabs.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onSelectTab(tab.id)}
                  className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                    active
                      ? "bg-slate-900 text-white dark:bg-emerald-500/20 dark:text-emerald-300"
                      : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800/70"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </nav>

          <div className="relative w-full sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => onChangeSearch(e.target.value)}
              placeholder="Search news, papers, concepts..."
              className="h-9 w-full rounded-lg border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            />
          </div>
        </div>
      </div>
    </header>
  );
}
