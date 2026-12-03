import { useCallback, useEffect, useMemo, useState } from "react";
import {
  fetchArchiveDates,
  fetchDailyChallenge,
  fetchDigest,
  fetchHealth,
  fetchInterviewAnalytics,
  fetchInterviewRadar,
  fetchPreferences,
  fetchRunStatus,
  fetchSources,
  getEpubDownloadUrl,
  patchItemFlags,
  submitPracticeSession,
  triggerRefresh,
} from "./api/client";
import { DailySnapshot } from "./components/DailySnapshot";
import { HeaderBar } from "./components/HeaderBar";
import { InterviewPrepView } from "./components/InterviewPrepView";
import { ItemDetailModal } from "./components/ItemDetailModal";
import { MobileBottomNav } from "./components/MobileBottomNav";
import { NewsCard } from "./components/NewsCard";
import { PaperCard } from "./components/PaperCard";
import { ReaderView } from "./components/ReaderView";
import { SourcesModal } from "./components/SourcesModal";
import type {
  ActiveTab,
  ArchiveDateOut,
  DailyChallengeResponse,
  DigestResponse,
  HealthResponse,
  InterviewAnalyticsOut,
  InterviewQuestionOut,
  InterviewRadarItemOut,
  ItemOut,
  SourceOut,
  UserPreferencesPayload,
} from "./types/digest";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

const DEFAULT_PREFS: UserPreferencesPayload = {
  theme: "system",
  reader_theme: "paper",
  reader_font: "serif",
  reader_font_size: "md",
  tracked_topics: [],
};

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("news");
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedTopic, setSelectedTopic] = useState("");
  const [selectedTrack, setSelectedTrack] = useState("");
  const [selectedLevel, setSelectedLevel] = useState("");
  const [dueOnly, setDueOnly] = useState(false);

  const [digest, setDigest] = useState<DigestResponse | null>(null);
  const [archiveDates, setArchiveDates] = useState<ArchiveDateOut[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sources, setSources] = useState<SourceOut[]>([]);
  const [radarItems, setRadarItems] = useState<InterviewRadarItemOut[]>([]);
  const [challenge, setChallenge] = useState<DailyChallengeResponse | null>(null);
  const [analytics, setAnalytics] = useState<InterviewAnalyticsOut | null>(null);
  const [preferences, setPreferences] = useState<UserPreferencesPayload>(DEFAULT_PREFS);

  const [darkMode, setDarkMode] = useState<boolean>(() => {
    return localStorage.getItem("ainews_dark") === "true";
  });
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [statusNotice, setStatusNotice] = useState("");
  const [openItem, setOpenItem] = useState<ItemOut | null>(null);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
    localStorage.setItem("ainews_dark", String(darkMode));
  }, [darkMode]);

  useEffect(() => {
    const handler = (e: Event) => {
      e.preventDefault();
      setInstallPrompt(e as BeforeInstallPromptEvent);
    };
    window.addEventListener("beforeinstallprompt", handler);
    return () => window.removeEventListener("beforeinstallprompt", handler);
  }, []);

  const loadAll = useCallback(async (dateOverride?: string) => {
    const targetDate = dateOverride ?? (selectedDate || undefined);
    const [dRes, aRes, hRes, sRes, cRes, anRes, pRes] = await Promise.allSettled([
      fetchDigest({ date: targetDate }),
      fetchArchiveDates(),
      fetchHealth(),
      fetchSources(),
      fetchDailyChallenge(targetDate),
      fetchInterviewAnalytics(),
      fetchPreferences(),
    ]);

    if (dRes.status === "fulfilled") {
      setDigest(dRes.value);
      if (!selectedDate && dRes.value.digest_date) {
        setSelectedDate(dRes.value.digest_date);
      }
    }
    if (aRes.status === "fulfilled") setArchiveDates(aRes.value);
    if (hRes.status === "fulfilled") setHealth(hRes.value);
    if (sRes.status === "fulfilled") setSources(sRes.value);
    if (cRes.status === "fulfilled") setChallenge(cRes.value);
    if (anRes.status === "fulfilled") setAnalytics(anRes.value);
    if (pRes.status === "fulfilled") setPreferences(pRes.value);
  }, [selectedDate]);

  const loadRadar = useCallback(async () => {
    try {
      const res = await fetchInterviewRadar({
        date: selectedDate || undefined,
        track: selectedTrack || undefined,
        topic: selectedTopic || undefined,
        q: searchQuery || undefined,
      });
      setRadarItems(res.items);
    } catch {
      setRadarItems([]);
    }
  }, [selectedDate, selectedTrack, selectedTopic, searchQuery]);

  useEffect(() => {
    loadAll().catch(() => {});
  }, [loadAll]);

  useEffect(() => {
    loadRadar().catch(() => {});
  }, [loadRadar]);

  const handleRefresh = async () => {
    setIsRefreshing(true);
    setStatusNotice("Fetching AI news, research papers, and running enrichment...");
    try {
      const trigger = await triggerRefresh(false);
      if (trigger.run_id) {
        for (let i = 0; i < 60; i++) {
          await new Promise((r) => setTimeout(r, 1500));
          const run = await fetchRunStatus(trigger.run_id);
          if (run.status !== "running") {
            setStatusNotice(`Refresh ${run.status}: ${run.items_clustered} items processed.`);
            break;
          }
        }
      } else {
        setStatusNotice(trigger.message);
      }
      await loadAll();
      await loadRadar();
    } catch (err) {
      setStatusNotice(`Refresh error: ${String(err)}`);
    } finally {
      setIsRefreshing(false);
    }
  };

  const handleToggleBookmark = async (item: ItemOut) => {
    const updated = await patchItemFlags(
      item.id,
      { is_bookmarked: !item.is_bookmarked },
      item
    );
    setDigest((prev) =>
      prev
        ? {
            ...prev,
            items: prev.items.map((it) => (it.id === updated.id ? updated : it)),
          }
        : prev
    );
  };

  const handleItemUpdated = (updated: ItemOut) => {
    setDigest((prev) =>
      prev
        ? {
            ...prev,
            items: prev.items.map((it) => (it.id === updated.id ? updated : it)),
          }
        : prev
    );
  };

  const handlePracticeQuestion = async (question: InterviewQuestionOut, rating: number) => {
    const sess = await submitPracticeSession(question, rating);
    const updatedQ = sess.question;
    setRadarItems((prev) =>
      prev.map((entry) => ({
        ...entry,
        questions: entry.questions.map((q) => (q.id === updatedQ.id ? updatedQ : q)),
      }))
    );
    setChallenge((prev) =>
      prev
        ? {
            ...prev,
            questions: prev.questions.map((q) => (q.id === updatedQ.id ? updatedQ : q)),
          }
        : prev
    );
    const an = await fetchInterviewAnalytics();
    setAnalytics(an);
  };

  const handleInstallPwa = async () => {
    if (!installPrompt) return;
    await installPrompt.prompt();
    await installPrompt.userChoice;
    setInstallPrompt(null);
  };

  const digestDate = digest?.digest_date || selectedDate || new Date().toISOString().slice(0, 10);
  const allItems = digest?.items ?? [];

  const filteredItems = useMemo(() => {
    const qLow = searchQuery.trim().toLowerCase();
    return allItems.filter((item) => {
      if (selectedTopic && !item.topics.includes(selectedTopic)) return false;
      if (qLow) {
        const match =
          item.title.toLowerCase().includes(qLow) ||
          item.summary_short.toLowerCase().includes(qLow) ||
          item.key_concepts.some((c) => c.toLowerCase().includes(qLow));
        if (!match) return false;
      }
      return true;
    });
  }, [allItems, selectedTopic, searchQuery]);

  const newsItems = filteredItems.filter((i) => i.item_type === "news");
  const paperItems = filteredItems.filter((i) => i.item_type === "paper" || i.item_type === "repo");
  const savedItems = filteredItems.filter((i) => i.is_bookmarked);

  const availableTopics = useMemo(() => {
    const set = new Set<string>();
    allItems.forEach((i) => i.topics.forEach((t) => set.add(t)));
    return Array.from(set).sort();
  }, [allItems]);

  const highlights = useMemo(
    () => [...allItems].sort((a, b) => b.importance_score - a.importance_score).slice(0, 3),
    [allItems]
  );

  const epubUrl = getEpubDownloadUrl(
    digestDate,
    activeTab === "papers"
      ? "papers"
      : activeTab === "interview"
        ? "interview"
        : activeTab === "saved"
          ? "bookmarked"
          : "full"
  );

  return (
    <div className="min-h-screen pb-20 md:pb-8">
      <HeaderBar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        digestDate={digestDate}
        archiveDates={archiveDates}
        onChangeDate={(d) => {
          setSelectedDate(d);
          loadAll(d).catch(() => {});
        }}
        searchQuery={searchQuery}
        onChangeSearch={setSearchQuery}
        onRefresh={handleRefresh}
        isRefreshing={isRefreshing}
        health={health}
        darkMode={darkMode}
        onToggleDark={() => setDarkMode((d) => !d)}
        canInstallPwa={installPrompt !== null}
        onInstallPwa={handleInstallPwa}
        onOpenSources={() => setSourcesOpen(true)}
        epubUrl={epubUrl}
      />

      <main className="mx-auto max-w-7xl px-4 py-6">
        {statusNotice && (
          <div className="mb-4 flex items-center justify-between rounded-xl border border-sky-500/30 bg-sky-500/10 px-4 py-2 text-xs text-sky-800 dark:text-sky-200">
            <span>{statusNotice}</span>
            <button type="button" onClick={() => setStatusNotice("")} className="font-semibold">
              Dismiss
            </button>
          </div>
        )}

        {activeTab !== "reader" && digest && (
          <DailySnapshot
            digestDate={digestDate}
            counts={digest.counts}
            highlights={highlights}
            dueQuestions={analytics?.due_questions ?? 0}
            onOpenItem={setOpenItem}
          />
        )}

        {(activeTab === "news" || activeTab === "papers") && availableTopics.length > 0 && (
          <div className="mb-5 flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => setSelectedTopic("")}
              className={`rounded-full px-3 py-1 text-xs font-medium ${
                selectedTopic === ""
                  ? "bg-slate-900 text-white dark:bg-emerald-600"
                  : "bg-slate-200/70 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
              }`}
            >
              All Topics
            </button>
            {availableTopics.map((topic) => (
              <button
                key={topic}
                type="button"
                onClick={() => setSelectedTopic(topic === selectedTopic ? "" : topic)}
                className={`rounded-full px-3 py-1 text-xs font-medium ${
                  selectedTopic === topic
                    ? "bg-slate-900 text-white dark:bg-emerald-600"
                    : "bg-slate-200/70 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                {topic}
              </button>
            ))}
          </div>
        )}

        {activeTab === "news" && (
          <section className="grid gap-4 md:grid-cols-2">
            {newsItems.length === 0 ? (
              <div className="col-span-full rounded-2xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500 dark:border-slate-700">
                No AI news stories loaded yet. Click <strong>Refresh</strong> to fetch today&apos;s edition.
              </div>
            ) : (
              newsItems.map((item) => (
                <NewsCard
                  key={item.id}
                  item={item}
                  onOpen={setOpenItem}
                  onToggleBookmark={handleToggleBookmark}
                />
              ))
            )}
          </section>
        )}

        {activeTab === "papers" && (
          <section className="grid gap-4 md:grid-cols-2">
            {paperItems.length === 0 ? (
              <div className="col-span-full rounded-2xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500 dark:border-slate-700">
                No research papers or AI repositories loaded yet.
              </div>
            ) : (
              paperItems.map((item) => (
                <PaperCard
                  key={item.id}
                  item={item}
                  onOpen={setOpenItem}
                  onToggleBookmark={handleToggleBookmark}
                />
              ))
            )}
          </section>
        )}

        {activeTab === "interview" && (
          <InterviewPrepView
            radarItems={radarItems}
            challenge={challenge}
            analytics={analytics}
            selectedTrack={selectedTrack}
            onSelectTrack={setSelectedTrack}
            selectedLevel={selectedLevel}
            onSelectLevel={setSelectedLevel}
            dueOnly={dueOnly}
            onToggleDueOnly={() => setDueOnly((d) => !d)}
            onPracticeQuestion={handlePracticeQuestion}
            onSelectConcept={(concept) => {
              setSearchQuery(concept);
              setActiveTab("news");
            }}
          />
        )}

        {activeTab === "reader" && (
          <ReaderView
            digestDate={digestDate}
            items={allItems}
            preferences={preferences}
            onUpdatePreferences={setPreferences}
            epubUrl={epubUrl}
          />
        )}

        {activeTab === "saved" && (
          <section className="grid gap-4 md:grid-cols-2">
            {savedItems.length === 0 ? (
              <div className="col-span-full rounded-2xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500 dark:border-slate-700">
                No bookmarked items yet. Tap the bookmark icon on any news story or paper to save it.
              </div>
            ) : (
              savedItems.map((item) =>
                item.item_type === "news" ? (
                  <NewsCard
                    key={item.id}
                    item={item}
                    onOpen={setOpenItem}
                    onToggleBookmark={handleToggleBookmark}
                  />
                ) : (
                  <PaperCard
                    key={item.id}
                    item={item}
                    onOpen={setOpenItem}
                    onToggleBookmark={handleToggleBookmark}
                  />
                )
              )
            )}
          </section>
        )}
      </main>

      <MobileBottomNav activeTab={activeTab} onSelectTab={setActiveTab} />

      {openItem && (
        <ItemDetailModal
          item={openItem}
          onClose={() => setOpenItem(null)}
          onUpdated={handleItemUpdated}
          onPracticeQuestion={handlePracticeQuestion}
        />
      )}

      {sourcesOpen && (
        <SourcesModal
          health={health}
          sources={sources}
          onSourcesChange={setSources}
          onClose={() => setSourcesOpen(false)}
        />
      )}
    </div>
  );
}

export default App;
