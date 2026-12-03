import type {
  ArchiveDateOut,
  DailyChallengeResponse,
  DigestResponse,
  DigestRunOut,
  HealthResponse,
  InterviewAnalyticsOut,
  InterviewQuestionOut,
  InterviewRadarResponse,
  ItemOut,
  PracticeSessionOut,
  ReadingProgressPayload,
  SourceOut,
  UserPreferencesPayload,
} from "../types/digest";
import {
  computeClientSm2,
  loadLocalState,
  mergeItemState,
  mergeQuestionState,
  saveLocalState,
} from "./localStore";

export const IS_STATIC_MODE = import.meta.env.VITE_API_MODE === "static";

const TRACK_LABELS: Record<string, string> = {
  applied_ml: "Applied ML & GenAI",
  system_design: "ML System Design & MLOps",
  research: "AI Research & Foundations",
  industry: "Product, Strategy & Industry",
};

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}: ${await res.text()}`);
  }
  return (await res.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  if (IS_STATIC_MODE) {
    return fetchJson<HealthResponse>("./api/health.json");
  }
  return fetchJson<HealthResponse>("/api/health");
}

export async function fetchArchiveDates(): Promise<ArchiveDateOut[]> {
  if (IS_STATIC_MODE) {
    return fetchJson<ArchiveDateOut[]>("./api/archive/dates.json");
  }
  return fetchJson<ArchiveDateOut[]>("/api/archive/dates");
}

export async function fetchDigest(params?: {
  date?: string;
  section?: string;
  track?: string;
  topic?: string;
  q?: string;
  bookmarked?: boolean;
}): Promise<DigestResponse> {
  if (IS_STATIC_MODE) {
    const file = params?.date ? `./api/digest/${params.date}.json` : "./api/digest/latest.json";
    const data = await fetchJson<DigestResponse>(file);
    const local = loadLocalState();
    let items = data.items.map((it) => mergeItemState(it, local));

    if (params?.section === "news") items = items.filter((i) => i.item_type === "news");
    else if (params?.section === "papers") items = items.filter((i) => i.item_type === "paper");
    else if (params?.section === "repos") items = items.filter((i) => i.item_type === "repo");
    else if (params?.section === "interview") items = items.filter((i) => i.interview_score >= 6.0);

    if (params?.track) {
      items = items.filter((i) => i.interview_tracks.includes(params.track!));
    }
    if (params?.topic) {
      const tLow = params.topic.toLowerCase();
      items = items.filter((i) => i.topics.some((t) => t.toLowerCase() === tLow));
    }
    if (params?.bookmarked) {
      items = items.filter((i) => i.is_bookmarked);
    }
    if (params?.q?.trim()) {
      const qLow = params.q.trim().toLowerCase();
      items = items.filter(
        (i) =>
          i.title.toLowerCase().includes(qLow) ||
          i.summary_short.toLowerCase().includes(qLow) ||
          i.key_concepts.some((c) => c.toLowerCase().includes(qLow))
      );
    }
    return {
      digest_date: data.digest_date,
      counts: {
        ...data.counts,
        bookmarked: data.items.filter((i) => mergeItemState(i, local).is_bookmarked).length,
      },
      items,
    };
  }

  const usp = new URLSearchParams();
  if (params?.date) usp.set("date", params.date);
  if (params?.section) usp.set("section", params.section);
  if (params?.track) usp.set("track", params.track);
  if (params?.topic) usp.set("topic", params.topic);
  if (params?.q) usp.set("q", params.q);
  if (params?.bookmarked !== undefined) usp.set("bookmarked", String(params.bookmarked));
  const qs = usp.toString();
  return fetchJson<DigestResponse>(`/api/digest${qs ? `?${qs}` : ""}`);
}

export async function fetchItemById(itemId: number, date?: string): Promise<ItemOut> {
  if (IS_STATIC_MODE) {
    const digest = await fetchDigest({ date });
    const found = digest.items.find((i) => i.id === itemId);
    if (!found) throw new Error("Item not found in static edition");
    return found;
  }
  return fetchJson<ItemOut>(`/api/items/${itemId}`);
}

export async function patchItemFlags(
  itemId: number,
  patch: { is_bookmarked?: boolean; is_read?: boolean },
  currentItem?: ItemOut
): Promise<ItemOut> {
  if (IS_STATIC_MODE) {
    const local = loadLocalState();
    if (patch.is_bookmarked !== undefined) local.bookmarks[itemId] = patch.is_bookmarked;
    if (patch.is_read !== undefined) local.readItems[itemId] = patch.is_read;
    saveLocalState(local);
    if (currentItem) return mergeItemState(currentItem, local);
    return fetchItemById(itemId);
  }
  return fetchJson<ItemOut>(`/api/items/${itemId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
}

export async function triggerRefresh(forceReenrich = false): Promise<{
  accepted: boolean;
  already_running: boolean;
  run_id: number;
  message: string;
}> {
  if (IS_STATIC_MODE) {
    return {
      accepted: false,
      already_running: false,
      run_id: 0,
      message: "Static GitHub Pages edition updates daily via GitHub Actions.",
    };
  }
  return fetchJson(`/api/refresh?force_reenrich=${forceReenrich}`, { method: "POST" });
}

export async function fetchRunStatus(runId: number): Promise<DigestRunOut> {
  return fetchJson<DigestRunOut>(`/api/runs/${runId}`);
}

export async function fetchSources(): Promise<SourceOut[]> {
  if (IS_STATIC_MODE) return [];
  return fetchJson<SourceOut[]>("/api/sources");
}

export async function toggleSource(sourceId: number, enabled: boolean): Promise<SourceOut> {
  return fetchJson<SourceOut>(`/api/sources/${sourceId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
}

export async function fetchInterviewRadar(params?: {
  date?: string;
  track?: string;
  topic?: string;
  min_score?: number;
  q?: string;
}): Promise<InterviewRadarResponse> {
  if (IS_STATIC_MODE) {
    const digest = await fetchDigest({ date: params?.date, track: params?.track, topic: params?.topic, q: params?.q });
    const filtered = digest.items.filter((i) => i.interview_score >= (params?.min_score ?? 0));
    return {
      digest_date: digest.digest_date,
      total: filtered.length,
      items: filtered.map((item) => ({
        item,
        questions: item.questions ?? [],
      })),
    };
  }
  const usp = new URLSearchParams();
  if (params?.date) usp.set("date", params.date);
  if (params?.track) usp.set("track", params.track);
  if (params?.topic) usp.set("topic", params.topic);
  if (params?.min_score !== undefined) usp.set("min_score", String(params.min_score));
  if (params?.q) usp.set("q", params.q);
  const qs = usp.toString();
  return fetchJson<InterviewRadarResponse>(`/api/interview/radar${qs ? `?${qs}` : ""}`);
}

export async function fetchDailyChallenge(date?: string): Promise<DailyChallengeResponse> {
  if (IS_STATIC_MODE) {
    const data = await fetchJson<DailyChallengeResponse>("./api/interview/challenge.json");
    const local = loadLocalState();
    return {
      ...data,
      questions: data.questions.map((q) => mergeQuestionState(q, local)),
    };
  }
  const qs = date ? `?date=${encodeURIComponent(date)}` : "";
  return fetchJson<DailyChallengeResponse>(`/api/interview/challenge${qs}`);
}

export async function fetchInterviewQuestions(params?: {
  track?: string;
  level?: string;
  due_only?: boolean;
  date?: string;
}): Promise<InterviewQuestionOut[]> {
  if (IS_STATIC_MODE) {
    const all = await fetchJson<InterviewQuestionOut[]>("./api/interview/questions.json");
    const local = loadLocalState();
    let list = all.map((q) => mergeQuestionState(q, local));
    if (params?.track) list = list.filter((q) => q.track === params.track);
    if (params?.level) list = list.filter((q) => q.level === params.level);
    if (params?.date) list = list.filter((q) => q.digest_date === params.date);
    if (params?.due_only) list = list.filter((q) => q.is_due);
    return list;
  }
  const usp = new URLSearchParams();
  if (params?.track) usp.set("track", params.track);
  if (params?.level) usp.set("level", params.level);
  if (params?.due_only) usp.set("due_only", "true");
  if (params?.date) usp.set("date", params.date);
  const qs = usp.toString();
  return fetchJson<InterviewQuestionOut[]>(`/api/interview/questions${qs ? `?${qs}` : ""}`);
}

export async function submitPracticeSession(
  question: InterviewQuestionOut,
  confidence_rating: number,
  notes = ""
): Promise<PracticeSessionOut> {
  if (IS_STATIC_MODE) {
    const local = loadLocalState();
    const updatedProgress = computeClientSm2(confidence_rating, {
      next_review_at: question.next_review_at,
      ease_factor: question.ease_factor,
      interval_days: question.interval_days,
      repetitions: question.repetitions,
      last_practiced_at: question.last_practiced_at,
    });
    local.questionProgress[question.id] = updatedProgress;
    const sessionId = local.practiceSessions.length + 1;
    const practiced_at = updatedProgress.last_practiced_at!;
    local.practiceSessions.unshift({
      id: sessionId,
      question_id: question.id,
      practiced_at,
      confidence_rating,
      notes,
    });
    saveLocalState(local);
    return {
      session_id: sessionId,
      question_id: question.id,
      confidence_rating,
      practiced_at,
      notes,
      question: mergeQuestionState(question, local),
    };
  }

  return fetchJson<PracticeSessionOut>(`/api/interview/questions/${question.id}/practice`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confidence_rating, notes }),
  });
}

export async function fetchInterviewAnalytics(): Promise<InterviewAnalyticsOut> {
  if (IS_STATIC_MODE) {
    const questions = await fetchInterviewQuestions();
    const local = loadLocalState();
    const latestConf: Record<number, number> = {};
    for (const s of local.practiceSessions) {
      if (latestConf[s.question_id] === undefined) latestConf[s.question_id] = s.confidence_rating;
    }
    const practiced_questions = questions.filter((q) => q.last_practiced_at !== null).length;
    const due_questions = questions.filter((q) => q.is_due).length;
    const total_sessions = local.practiceSessions.length;
    const avg_confidence =
      total_sessions > 0
        ? Number(
            (
              local.practiceSessions.reduce((acc, s) => acc + s.confidence_rating, 0) /
              total_sessions
            ).toFixed(2)
          )
        : null;

    const tracks = Object.entries(TRACK_LABELS).map(([track, label]) => {
      const qs = questions.filter((q) => q.track === track);
      const confs = qs.map((q) => latestConf[q.id]).filter((v) => v !== undefined);
      return {
        track,
        label,
        total_questions: qs.length,
        practiced_questions: qs.filter((q) => q.last_practiced_at !== null).length,
        due_questions: qs.filter((q) => q.is_due).length,
        avg_confidence: confs.length
          ? Number((confs.reduce((a, b) => a + b, 0) / confs.length).toFixed(2))
          : null,
      };
    });

    const levels = (["understand", "explain", "apply"] as const).map((level) => {
      const qs = questions.filter((q) => q.level === level);
      return {
        level,
        total_questions: qs.length,
        practiced_questions: qs.filter((q) => q.last_practiced_at !== null).length,
      };
    });

    return {
      total_questions: questions.length,
      practiced_questions,
      due_questions,
      total_sessions,
      avg_confidence,
      streak_days: total_sessions > 0 ? 1 : 0,
      tracks,
      levels,
      weak_topics: [],
    };
  }

  return fetchJson<InterviewAnalyticsOut>("/api/interview/analytics");
}

export async function fetchPreferences(): Promise<UserPreferencesPayload> {
  if (IS_STATIC_MODE) {
    return loadLocalState().preferences;
  }
  return fetchJson<UserPreferencesPayload>("/api/preferences");
}

export async function savePreferences(
  prefs: UserPreferencesPayload
): Promise<UserPreferencesPayload> {
  const local = loadLocalState();
  local.preferences = prefs;
  saveLocalState(local);
  if (IS_STATIC_MODE) return prefs;
  return fetchJson<UserPreferencesPayload>("/api/preferences", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(prefs),
  });
}

export async function fetchReadingProgress(editionKey: string): Promise<ReadingProgressPayload> {
  if (IS_STATIC_MODE) {
    return (
      loadLocalState().readingProgress[editionKey] ?? {
        edition_key: editionKey,
        item_id: null,
        chapter_index: 0,
        scroll_pct: 0,
      }
    );
  }
  return fetchJson<ReadingProgressPayload>(`/api/reading-progress/${encodeURIComponent(editionKey)}`);
}

export async function saveReadingProgress(
  payload: ReadingProgressPayload
): Promise<ReadingProgressPayload> {
  const local = loadLocalState();
  local.readingProgress[payload.edition_key] = payload;
  saveLocalState(local);
  if (IS_STATIC_MODE) return payload;
  return fetchJson<ReadingProgressPayload>("/api/reading-progress", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getEpubDownloadUrl(
  digestDate: string,
  edition: "full" | "news" | "papers" | "interview" | "bookmarked" = "full"
): string {
  if (IS_STATIC_MODE) {
    const [y, m, d] = digestDate.split("-");
    const safeEdition = edition === "bookmarked" ? "full" : edition;
    return `./editions/${y}/${m}/${d}/${safeEdition}.epub`;
  }
  return `/api/epub?date=${encodeURIComponent(digestDate)}&edition=${encodeURIComponent(edition)}`;
}
