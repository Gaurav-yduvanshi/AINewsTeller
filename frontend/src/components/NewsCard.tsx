import { Bookmark, CheckCircle2, ExternalLink, Layers } from "lucide-react";
import type { ItemOut } from "../types/digest";

interface NewsCardProps {
  item: ItemOut;
  onOpen: (item: ItemOut) => void;
  onToggleBookmark: (item: ItemOut) => void;
}

export function NewsCard({ item, onOpen, onToggleBookmark }: NewsCardProps) {
  const details = item.summary_detailed as {
    what_happened?: string;
    technical_details?: string[];
    why_it_matters?: string;
    limitations_or_gap_notice?: string;
  };
  const relatedCount = Math.max(0, item.related_sources.length - 1);

  return (
    <article className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-slate-800 dark:text-slate-200">
              {item.source_name}
            </span>
            {relatedCount > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-sky-500/10 px-2 py-0.5 text-[11px] font-medium text-sky-700 dark:text-sky-300">
                <Layers className="h-3 w-3" />+{relatedCount} source{relatedCount > 1 ? "s" : ""}
              </span>
            )}
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] dark:bg-slate-800">
              {item.enrichment_mode}
            </span>
          </div>

          <div className="flex items-center gap-1.5">
            {item.is_read && (
              <CheckCircle2 className="h-4 w-4 text-emerald-500" aria-label="Read" />
            )}
            <button
              type="button"
              onClick={() => onToggleBookmark(item)}
              aria-label={item.is_bookmarked ? "Remove bookmark" : "Bookmark story"}
              className={`rounded-lg p-1.5 transition ${
                item.is_bookmarked
                  ? "bg-amber-500/15 text-amber-600 dark:text-amber-400"
                  : "text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
            >
              <Bookmark className="h-4 w-4" fill={item.is_bookmarked ? "currentColor" : "none"} />
            </button>
          </div>
        </div>

        <button type="button" onClick={() => onOpen(item)} className="mt-2 block text-left">
          <h2 className="text-lg font-bold leading-snug text-slate-900 hover:text-emerald-700 dark:text-slate-100 dark:hover:text-emerald-400">
            {item.title}
          </h2>
        </button>

        {details.limitations_or_gap_notice && (
          <div className="mt-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-800 dark:text-amber-200">
            {details.limitations_or_gap_notice}
          </div>
        )}

        <p className="mt-2.5 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
          {details.what_happened || item.summary_short}
        </p>

        {details.technical_details && details.technical_details.length > 0 && (
          <ul className="mt-3 space-y-1.5 border-l-2 border-emerald-500/40 pl-3 text-xs text-slate-600 dark:text-slate-300">
            {details.technical_details.slice(0, 3).map((pt, idx) => (
              <li key={idx}>{pt}</li>
            ))}
          </ul>
        )}

        {details.why_it_matters && (
          <p className="mt-3 rounded-xl bg-slate-50 p-3 text-xs leading-relaxed text-slate-700 dark:bg-slate-800/60 dark:text-slate-300">
            <span className="font-semibold text-slate-900 dark:text-slate-100">Why it matters: </span>
            {details.why_it_matters}
          </p>
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
        <div className="flex flex-wrap gap-1.5">
          {item.topics.slice(0, 3).map((topic) => (
            <span
              key={topic}
              className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300"
            >
              {topic}
            </span>
          ))}
        </div>

        <div className="flex items-center gap-3 text-xs font-medium">
          <span className="text-emerald-700 dark:text-emerald-400">
            Interview {item.interview_score.toFixed(1)}/10
          </span>
          <button
            type="button"
            onClick={() => onOpen(item)}
            className="text-slate-700 underline-offset-2 hover:underline dark:text-slate-200"
          >
            Full briefing
          </button>
          <a
            href={item.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
          >
            <span>Source</span>
            <ExternalLink className="h-3 w-3" />
          </a>
        </div>
      </div>
    </article>
  );
}
