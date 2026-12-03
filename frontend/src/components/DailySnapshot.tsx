import { BrainCircuit, Code2, FlaskConical, Newspaper, Sparkles } from "lucide-react";
import type { DigestCounts, ItemOut } from "../types/digest";

interface DailySnapshotProps {
  digestDate: string;
  counts: DigestCounts;
  highlights: ItemOut[];
  dueQuestions: number;
  onOpenItem: (item: ItemOut) => void;
}

export function DailySnapshot({
  digestDate,
  counts,
  highlights,
  dueQuestions,
  onOpenItem,
}: DailySnapshotProps) {
  const stats = [
    { label: "AI World", value: counts.news, icon: Newspaper, color: "text-sky-600 dark:text-sky-400" },
    { label: "Research", value: counts.papers, icon: FlaskConical, color: "text-violet-600 dark:text-violet-400" },
    { label: "GitHub AI", value: counts.repos, icon: Code2, color: "text-amber-600 dark:text-amber-400" },
    { label: "Interview Radar", value: counts.interview, icon: BrainCircuit, color: "text-emerald-600 dark:text-emerald-400" },
  ];

  return (
    <section className="mb-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold tracking-tight sm:text-2xl">
            Today&apos;s AI Intelligence — {digestDate}
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            {dueQuestions} interview question{dueQuestions === 1 ? "" : "s"} due for spaced repetition review
          </p>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {stats.map((st) => {
          const Icon = st.icon;
          return (
            <div
              key={st.label}
              className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 shadow-xs dark:border-slate-800 dark:bg-slate-900"
            >
              <div className={`rounded-lg bg-slate-100 p-2 dark:bg-slate-800 ${st.color}`}>
                <Icon className="h-4 w-4" />
              </div>
              <div>
                <div className="text-lg font-bold leading-none">{st.value}</div>
                <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{st.label}</div>
              </div>
            </div>
          );
        })}
      </div>

      {highlights.length > 0 && (
        <div className="rounded-2xl border border-emerald-500/20 bg-gradient-to-br from-emerald-500/5 via-white to-sky-500/5 p-4 dark:from-emerald-500/10 dark:via-slate-900 dark:to-sky-500/10">
          <div className="mb-2.5 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-300">
            <Sparkles className="h-3.5 w-3.5" />
            <span>Top Must-Know Developments</span>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            {highlights.slice(0, 3).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => onOpenItem(item)}
                className="flex flex-col justify-between rounded-xl border border-slate-200/80 bg-white/90 p-3 text-left transition hover:border-emerald-400 dark:border-slate-800 dark:bg-slate-950/70 dark:hover:border-emerald-500/50"
              >
                <div>
                  <div className="flex items-center justify-between gap-2 text-[11px] font-medium text-slate-500 dark:text-slate-400">
                    <span>{item.source_name}</span>
                    <span className="rounded bg-emerald-500/10 px-1.5 py-0.5 text-emerald-700 dark:text-emerald-300">
                      Interview {item.interview_score.toFixed(1)}
                    </span>
                  </div>
                  <h3 className="mt-1 line-clamp-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                    {item.title}
                  </h3>
                </div>
                <p className="mt-2 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">
                  {item.summary_short}
                </p>
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
