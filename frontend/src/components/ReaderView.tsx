import { useEffect, useMemo, useState } from "react";
import { BookOpen, ChevronLeft, ChevronRight, Download, List, X } from "lucide-react";
import { fetchReadingProgress, savePreferences, saveReadingProgress } from "../api/client";
import type { ItemOut, UserPreferencesPayload } from "../types/digest";

interface ReaderViewProps {
  digestDate: string;
  items: ItemOut[];
  preferences: UserPreferencesPayload;
  onUpdatePreferences: (prefs: UserPreferencesPayload) => void;
  epubUrl: string;
}

interface ReaderChapter {
  id: string;
  section: string;
  title: string;
  item?: ItemOut;
}

const THEME_CLASSES: Record<UserPreferencesPayload["reader_theme"], string> = {
  paper: "bg-[#faf8f4] text-slate-900 border-stone-200",
  sepia: "bg-[#f4ecd8] text-[#433422] border-[#dfd0b3]",
  eink: "bg-white text-black border-black/30",
  dark: "bg-slate-950 text-slate-100 border-slate-800",
};

const FONT_SIZE_CLASSES: Record<UserPreferencesPayload["reader_font_size"], string> = {
  sm: "text-sm leading-relaxed",
  md: "text-base leading-relaxed",
  lg: "text-lg leading-loose",
  xl: "text-xl leading-loose",
};

export function ReaderView({
  digestDate,
  items,
  preferences,
  onUpdatePreferences,
  epubUrl,
}: ReaderViewProps) {
  const [chapterIdx, setChapterIdx] = useState(0);
  const [tocOpen, setTocOpen] = useState(false);

  const chapters = useMemo<ReaderChapter[]>(() => {
    const list: ReaderChapter[] = [
      { id: "cover", section: "Cover", title: `Daily AI Intelligence — ${digestDate}` },
    ];
    items
      .filter((i) => i.item_type === "news")
      .forEach((item) => list.push({ id: `news-${item.id}`, section: "Part I · AI World News", title: item.title, item }));
    items
      .filter((i) => i.item_type === "paper" || i.item_type === "repo")
      .forEach((item) => list.push({ id: `paper-${item.id}`, section: "Part II · Research & Code", title: item.title, item }));
    items
      .filter((i) => i.interview_score >= 6.0)
      .forEach((item) => list.push({ id: `iq-${item.id}`, section: "Part III · Interview Prep", title: item.title, item }));
    return list;
  }, [digestDate, items]);

  const editionKey = `reader-${digestDate}`;

  useEffect(() => {
    let active = true;
    fetchReadingProgress(editionKey)
      .then((prog) => {
        if (active && prog.chapter_index >= 0 && prog.chapter_index < chapters.length) {
          setChapterIdx(prog.chapter_index);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [editionKey, chapters.length]);

  const selectChapter = (idx: number) => {
    const bounded = Math.max(0, Math.min(chapters.length - 1, idx));
    setChapterIdx(bounded);
    setTocOpen(false);
    const ch = chapters[bounded];
    saveReadingProgress({
      edition_key: editionKey,
      item_id: ch?.item?.id ?? null,
      chapter_index: bounded,
      scroll_pct: chapters.length > 1 ? Math.round((bounded / (chapters.length - 1)) * 100) : 100,
    }).catch(() => {});
  };

  const updatePref = (patch: Partial<UserPreferencesPayload>) => {
    const next = { ...preferences, ...patch };
    onUpdatePreferences(next);
    savePreferences(next).catch(() => {});
  };

  const activeChapter = chapters[chapterIdx] ?? chapters[0];
  const themeCls = THEME_CLASSES[preferences.reader_theme];
  const sizeCls = FONT_SIZE_CLASSES[preferences.reader_font_size];
  const fontCls = preferences.reader_font === "serif" ? "reader-serif" : "font-sans";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <div>
          <div className="flex items-center gap-2 text-xs font-semibold text-emerald-700 dark:text-emerald-400">
            <BookOpen className="h-4 w-4" />
            <span>In-App Digest Reader (offline-capable)</span>
          </div>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            Reads cached ainews chapters directly; download .epub for Moon+ Reader, ReadEra, or KOReader.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setTocOpen((o) => !o)}
            className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 px-2.5 text-xs font-medium dark:border-slate-700"
          >
            <List className="h-3.5 w-3.5" />
            <span>Chapters ({chapterIdx + 1}/{chapters.length})</span>
          </button>

          <select
            aria-label="Reader theme"
            value={preferences.reader_theme}
            onChange={(e) =>
              updatePref({ reader_theme: e.target.value as UserPreferencesPayload["reader_theme"] })
            }
            className="h-8 rounded-lg border border-slate-200 bg-white px-2 text-xs dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="paper">Paper</option>
            <option value="sepia">Sepia</option>
            <option value="eink">E-Ink</option>
            <option value="dark">Dark</option>
          </select>

          <button
            type="button"
            onClick={() =>
              updatePref({ reader_font: preferences.reader_font === "serif" ? "sans" : "serif" })
            }
            className="h-8 rounded-lg border border-slate-200 px-2.5 text-xs font-medium dark:border-slate-700"
          >
            {preferences.reader_font === "serif" ? "Serif" : "Sans"}
          </button>

          <select
            aria-label="Reader font size"
            value={preferences.reader_font_size}
            onChange={(e) =>
              updatePref({
                reader_font_size: e.target.value as UserPreferencesPayload["reader_font_size"],
              })
            }
            className="h-8 rounded-lg border border-slate-200 bg-white px-2 text-xs dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="sm">Text S</option>
            <option value="md">Text M</option>
            <option value="lg">Text L</option>
            <option value="xl">Text XL</option>
          </select>

          <a
            href={epubUrl}
            download
            className="inline-flex h-8 items-center gap-1 rounded-lg bg-emerald-600 px-3 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Download className="h-3.5 w-3.5" />
            <span>.epub</span>
          </a>
        </div>
      </div>

      {tocOpen && (
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-bold">Table of Contents</h3>
            <button type="button" onClick={() => setTocOpen(false)} aria-label="Close chapters">
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="max-h-64 space-y-1 overflow-y-auto">
            {chapters.map((ch, idx) => (
              <button
                key={ch.id}
                type="button"
                onClick={() => selectChapter(idx)}
                className={`flex w-full items-center justify-between rounded-lg px-3 py-1.5 text-left text-xs ${
                  idx === chapterIdx
                    ? "bg-emerald-600 text-white"
                    : "hover:bg-slate-100 dark:hover:bg-slate-800"
                }`}
              >
                <span className="truncate font-medium">{ch.title}</span>
                <span className="ml-2 shrink-0 opacity-75">{ch.section}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <article
        data-testid="reader-surface"
        className={`mx-auto max-w-3xl rounded-2xl border p-6 shadow-sm sm:p-10 ${themeCls} ${fontCls}`}
      >
        <div className="mb-4 text-xs font-semibold uppercase tracking-wider opacity-65">
          {activeChapter.section}
        </div>

        {!activeChapter.item ? (
          <div className="space-y-4">
            <h1 className="text-2xl font-bold sm:text-3xl">{activeChapter.title}</h1>
            <p className={sizeCls}>
              Your consolidated daily edition containing {items.filter((i) => i.item_type === "news").length}{" "}
              AI world news briefings, {items.filter((i) => i.item_type === "paper").length} research papers,
              and {items.filter((i) => i.interview_score >= 6.0).length} high-signal interview topics.
            </p>
            <h2 className="pt-2 text-lg font-bold">Edition Contents</h2>
            <ul className={`list-disc space-y-1 pl-5 ${sizeCls}`}>
              {items.slice(0, 8).map((it) => (
                <li key={it.id}>{it.title}</li>
              ))}
            </ul>
          </div>
        ) : activeChapter.id.startsWith("iq-") ? (
          <div className="space-y-4">
            <h1 className="text-2xl font-bold">{activeChapter.item.title}</h1>
            <div className="text-xs opacity-75">
              Interview Score: {activeChapter.item.interview_score.toFixed(1)}/10 · Tracks:{" "}
              {activeChapter.item.interview_tracks.join(", ")}
            </div>
            {activeChapter.item.why_interviewers_care && (
              <p className={sizeCls}>
                <strong>Why Interviewers Care: </strong>
                {activeChapter.item.why_interviewers_care}
              </p>
            )}
            {activeChapter.item.system_design_angle && (
              <p className={sizeCls}>
                <strong>System Design Angle: </strong>
                {activeChapter.item.system_design_angle}
              </p>
            )}
            {activeChapter.item.key_concepts.length > 0 && (
              <p className={sizeCls}>
                <strong>Key Concepts: </strong>
                {activeChapter.item.key_concepts.join(" · ")}
              </p>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            <h1 className="text-2xl font-bold">{activeChapter.item.title}</h1>
            <div className="text-xs opacity-75">
              {activeChapter.item.source_name}
              {activeChapter.item.authors ? ` · ${activeChapter.item.authors}` : ""}
            </div>
            <p className={sizeCls}>{activeChapter.item.summary_short}</p>
            {Object.entries(activeChapter.item.summary_detailed || {}).map(([k, v]) => {
              if (!v || (Array.isArray(v) && v.length === 0)) return null;
              return (
                <div key={k} className="space-y-1">
                  <h2 className="text-sm font-bold uppercase tracking-wide opacity-80">
                    {k.replaceAll("_", " ")}
                  </h2>
                  {Array.isArray(v) ? (
                    <ul className={`list-disc space-y-1 pl-5 ${sizeCls}`}>
                      {v.map((entry, idx) => (
                        <li key={idx}>{String(entry)}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className={sizeCls}>{String(v)}</p>
                  )}
                </div>
              );
            })}
            <div className="pt-2 text-xs">
              <a
                href={activeChapter.item.url}
                target="_blank"
                rel="noreferrer"
                className="underline"
              >
                Original source: {activeChapter.item.url}
              </a>
            </div>
          </div>
        )}

        <div className="mt-8 flex items-center justify-between border-t border-current/15 pt-4">
          <button
            type="button"
            disabled={chapterIdx === 0}
            onClick={() => selectChapter(chapterIdx - 1)}
            className="inline-flex items-center gap-1 rounded-lg border border-current/25 px-3 py-1.5 text-xs font-medium disabled:opacity-40"
          >
            <ChevronLeft className="h-4 w-4" />
            <span>Previous</span>
          </button>
          <span className="text-xs opacity-70">
            Chapter {chapterIdx + 1} of {chapters.length}
          </span>
          <button
            type="button"
            disabled={chapterIdx >= chapters.length - 1}
            onClick={() => selectChapter(chapterIdx + 1)}
            className="inline-flex items-center gap-1 rounded-lg border border-current/25 px-3 py-1.5 text-xs font-medium disabled:opacity-40"
          >
            <span>Next</span>
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </article>
    </div>
  );
}
