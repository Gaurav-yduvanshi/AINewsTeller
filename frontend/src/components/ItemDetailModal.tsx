import { useEffect, useState } from "react";
import { Bookmark, ExternalLink, X } from "lucide-react";
import { fetchItemById, patchItemFlags } from "../api/client";
import type { InterviewQuestionOut, ItemOut } from "../types/digest";

interface ItemDetailModalProps {
  item: ItemOut;
  onClose: () => void;
  onUpdated: (updated: ItemOut) => void;
  onPracticeQuestion: (question: InterviewQuestionOut, rating: number) => Promise<void>;
}

export function ItemDetailModal({
  item,
  onClose,
  onUpdated,
  onPracticeQuestion,
}: ItemDetailModalProps) {
  const [fullItem, setFullItem] = useState<ItemOut>(item);

  useEffect(() => {
    let active = true;
    fetchItemById(item.id, item.digest_date)
      .then((loaded) => {
        if (!active) return;
        setFullItem(loaded);
        if (!loaded.is_read) {
          patchItemFlags(loaded.id, { is_read: true }, loaded)
            .then((marked) => {
              if (active) {
                setFullItem(marked);
                onUpdated(marked);
              }
            })
            .catch(() => {});
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [item.id, item.digest_date]);

  const toggleBookmark = async () => {
    const updated = await patchItemFlags(
      fullItem.id,
      { is_bookmarked: !fullItem.is_bookmarked },
      fullItem
    );
    setFullItem(updated);
    onUpdated(updated);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-end justify-center bg-slate-950/60 p-0 backdrop-blur-xs sm:items-center sm:p-4"
    >
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-t-2xl bg-white p-6 shadow-xl sm:rounded-2xl dark:bg-slate-900">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <span className="font-semibold text-slate-800 dark:text-slate-200">
                {fullItem.source_name}
              </span>
              <span>· {fullItem.digest_date}</span>
              <span className="rounded bg-emerald-500/10 px-2 py-0.5 font-medium text-emerald-700 dark:text-emerald-300">
                {fullItem.enrichment_mode}
              </span>
              <span>Quality {(fullItem.content_quality_score * 100).toFixed(0)}%</span>
            </div>
            <h2 className="mt-1.5 text-xl font-bold text-slate-900 dark:text-slate-100">
              {fullItem.title}
            </h2>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={toggleBookmark}
              aria-label="Toggle bookmark"
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Bookmark
                className={`h-5 w-5 ${fullItem.is_bookmarked ? "text-amber-500" : ""}`}
                fill={fullItem.is_bookmarked ? "currentColor" : "none"}
              />
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close detail dialog"
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="mt-4 space-y-4 text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {Object.entries(fullItem.summary_detailed || {}).map(([k, v]) => {
            if (!v || (Array.isArray(v) && v.length === 0)) return null;
            return (
              <div key={k}>
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  {k.replaceAll("_", " ")}
                </h3>
                {Array.isArray(v) ? (
                  <ul className="mt-1 list-disc space-y-1 pl-5">
                    {v.map((line, i) => (
                      <li key={i}>{String(line)}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1">{String(v)}</p>
                )}
              </div>
            );
          })}

          {fullItem.related_sources.length > 0 && (
            <div className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-800">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Sources &amp; Related Coverage ({fullItem.related_sources.length})
              </h3>
              <ul className="mt-2 space-y-1.5 text-xs">
                {fullItem.related_sources.map((src, idx) => (
                  <li key={idx} className="flex items-center justify-between gap-2">
                    <a
                      href={src.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-sky-700 hover:underline dark:text-sky-400"
                    >
                      <span>{src.source_name}</span>
                      <ExternalLink className="h-3 w-3" />
                    </a>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                      {src.relationship}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {fullItem.questions && fullItem.questions.length > 0 && (
            <div className="space-y-3 border-t border-slate-200 pt-4 dark:border-slate-800">
              <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
                Interview Questions ({fullItem.questions.length})
              </h3>
              {fullItem.questions.map((q) => (
                <div
                  key={q.id}
                  className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs dark:border-slate-800 dark:bg-slate-800/50"
                >
                  <div className="mb-1 flex items-center gap-2">
                    <span className="rounded bg-sky-500/15 px-2 py-0.5 font-semibold uppercase text-sky-700 dark:text-sky-300">
                      {q.level}
                    </span>
                    <span className="font-medium text-slate-500">{q.difficulty}</span>
                  </div>
                  <p className="font-semibold text-slate-900 dark:text-slate-100">{q.question}</p>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-600 dark:text-slate-300">
                    {q.answer_framework.map((pt, i) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {[1, 2, 3, 4, 5].map((r) => (
                      <button
                        key={r}
                        type="button"
                        onClick={() => onPracticeQuestion(q, r)}
                        className="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] hover:border-emerald-500 dark:border-slate-700 dark:bg-slate-900"
                      >
                        Rate {r}/5
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
