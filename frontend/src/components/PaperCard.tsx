import { ArrowUpRight, Bookmark, Code2, FileText, Star } from "lucide-react";
import type { ItemOut } from "../types/digest";

interface PaperCardProps {
  item: ItemOut;
  onOpen: (item: ItemOut) => void;
  onToggleBookmark: (item: ItemOut) => void;
}

export function PaperCard({ item, onOpen, onToggleBookmark }: PaperCardProps) {
  const details = item.summary_detailed as {
    problem_statement?: string;
    core_method?: string;
    key_results?: string[];
    limitations_and_takeaway?: string;
    what_it_does?: string;
    technical_highlights?: string[];
    practical_use_cases?: string;
  };
  const meta = item.metadata as {
    arxiv_id?: string;
    pdf_url?: string;
    code_url?: string;
    hf_upvotes?: number;
    github_stars?: number;
    language?: string;
  };

  const isRepo = item.item_type === "repo";

  return (
    <article className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-xs transition hover:border-violet-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-violet-700/60">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                isRepo
                  ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                  : "bg-violet-500/15 text-violet-700 dark:text-violet-300"
              }`}
            >
              {isRepo ? "GitHub AI Repo" : meta.arxiv_id ? `arXiv:${meta.arxiv_id}` : "Research Paper"}
            </span>
            {typeof meta.hf_upvotes === "number" && meta.hf_upvotes > 0 && (
              <span className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-300">
                HF {meta.hf_upvotes} upvotes
              </span>
            )}
            {typeof meta.github_stars === "number" && meta.github_stars > 0 && (
              <span
                title="Reflects community interest, not research quality"
                className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300"
              >
                <Star className="h-3 w-3 text-amber-500" />
                {meta.github_stars.toLocaleString()} {meta.language ? `· ${meta.language}` : ""}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => onToggleBookmark(item)}
            aria-label={item.is_bookmarked ? "Remove bookmark" : "Bookmark paper"}
            className={`rounded-lg p-1.5 transition ${
              item.is_bookmarked
                ? "bg-amber-500/15 text-amber-600 dark:text-amber-400"
                : "text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
            }`}
          >
            <Bookmark className="h-4 w-4" fill={item.is_bookmarked ? "currentColor" : "none"} />
          </button>
        </div>

        <button type="button" onClick={() => onOpen(item)} className="mt-2 block text-left">
          <h2 className="text-lg font-bold leading-snug text-slate-900 hover:text-violet-700 dark:text-slate-100 dark:hover:text-violet-400">
            {item.title}
          </h2>
        </button>
        {item.authors && (
          <p className="mt-1 line-clamp-1 text-xs text-slate-500 dark:text-slate-400">
            {item.authors}
          </p>
        )}

        {isRepo ? (
          <div className="mt-3 space-y-2 text-xs text-slate-600 dark:text-slate-300">
            <p>{details.what_it_does || item.summary_short}</p>
            {details.technical_highlights && details.technical_highlights.length > 0 && (
              <ul className="list-disc space-y-1 pl-4">
                {details.technical_highlights.slice(0, 3).map((h, i) => (
                  <li key={i}>{h}</li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          <div className="mt-3 grid gap-2 text-xs">
            {details.problem_statement && (
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800/60">
                <span className="font-semibold text-slate-900 dark:text-slate-100">Problem: </span>
                <span className="text-slate-600 dark:text-slate-300">{details.problem_statement}</span>
              </div>
            )}
            {details.core_method && (
              <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800/60">
                <span className="font-semibold text-slate-900 dark:text-slate-100">Method: </span>
                <span className="text-slate-600 dark:text-slate-300">{details.core_method}</span>
              </div>
            )}
            {details.key_results && details.key_results.length > 0 && (
              <div className="rounded-lg bg-emerald-500/5 p-2.5">
                <span className="font-semibold text-emerald-800 dark:text-emerald-300">Results: </span>
                <span className="text-slate-700 dark:text-slate-300">
                  {details.key_results.slice(0, 2).join(" • ")}
                </span>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs dark:border-slate-800">
        <div className="flex flex-wrap items-center gap-2">
          {meta.pdf_url && (
            <a
              href={meta.pdf_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-1 font-medium text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200"
            >
              <FileText className="h-3.5 w-3.5" />
              <span>PDF</span>
            </a>
          )}
          {meta.code_url && (
            <a
              href={meta.code_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-1 font-medium text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200"
            >
              <Code2 className="h-3.5 w-3.5" />
              <span>Code</span>
            </a>
          )}
          <a
            href={item.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
          >
            <span>Open</span>
            <ArrowUpRight className="h-3.5 w-3.5" />
          </a>
        </div>

        <button
          type="button"
          onClick={() => onOpen(item)}
          className="font-semibold text-violet-700 hover:underline dark:text-violet-400"
        >
          Interview {item.interview_score.toFixed(1)}/10 →
        </button>
      </div>
    </article>
  );
}
