import type {
  InterviewQuestionOut,
  ItemOut,
  ReadingProgressPayload,
  UserPreferencesPayload,
} from "../types/digest";

const STORAGE_KEY = "ainews_local_state_v1";

export interface LocalQuestionProgress {
  next_review_at: string | null;
  ease_factor: number;
  interval_days: number;
  repetitions: number;
  last_practiced_at: string | null;
}

export interface LocalPracticeSession {
  id: number;
  question_id: number;
  practiced_at: string;
  confidence_rating: number;
  notes: string;
}

export interface LocalStoreState {
  bookmarks: Record<number, boolean>;
  readItems: Record<number, boolean>;
  questionProgress: Record<number, LocalQuestionProgress>;
  practiceSessions: LocalPracticeSession[];
  preferences: UserPreferencesPayload;
  readingProgress: Record<string, ReadingProgressPayload>;
}

const DEFAULT_PREFS: UserPreferencesPayload = {
  theme: "system",
  reader_theme: "paper",
  reader_font: "serif",
  reader_font_size: "md",
  tracked_topics: [],
};

function defaultState(): LocalStoreState {
  return {
    bookmarks: {},
    readItems: {},
    questionProgress: {},
    practiceSessions: [],
    preferences: { ...DEFAULT_PREFS },
    readingProgress: {},
  };
}

export function loadLocalState(): LocalStoreState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return defaultState();
    const parsed = JSON.parse(raw) as Partial<LocalStoreState>;
    return {
      bookmarks: parsed.bookmarks ?? {},
      readItems: parsed.readItems ?? {},
      questionProgress: parsed.questionProgress ?? {},
      practiceSessions: parsed.practiceSessions ?? [],
      preferences: { ...DEFAULT_PREFS, ...(parsed.preferences ?? {}) },
      readingProgress: parsed.readingProgress ?? {},
    };
  } catch {
    return defaultState();
  }
}

export function saveLocalState(state: LocalStoreState): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors gracefully
  }
}

export function mergeItemState(item: ItemOut, state: LocalStoreState): ItemOut {
  const is_bookmarked = state.bookmarks[item.id] ?? item.is_bookmarked;
  const is_read = state.readItems[item.id] ?? item.is_read;
  const questions = item.questions?.map((q) => mergeQuestionState(q, state));
  return {
    ...item,
    is_bookmarked,
    is_read,
    questions,
  };
}

export function mergeQuestionState(
  question: InterviewQuestionOut,
  state: LocalStoreState
): InterviewQuestionOut {
  const local = state.questionProgress[question.id];
  if (!local) return question;
  const nowIso = new Date().toISOString();
  return {
    ...question,
    ...local,
    is_due: !local.next_review_at || local.next_review_at <= nowIso,
  };
}

export function computeClientSm2(
  confidenceRating: number,
  current: LocalQuestionProgress
): LocalQuestionProgress {
  const qMap: Record<number, number> = { 1: 0, 2: 2, 3: 3, 4: 4, 5: 5 };
  const q = qMap[confidenceRating] ?? 3;
  let nextReps = current.repetitions;
  let nextInterval = current.interval_days;

  if (q < 3) {
    nextReps = 0;
    nextInterval = 1;
  } else {
    if (nextReps <= 0) nextInterval = 1;
    else if (nextReps === 1) nextInterval = 6;
    else nextInterval = Math.max(1, Math.round(nextInterval * current.ease_factor));
    nextReps += 1;
  }

  const nextEase = Math.max(
    1.3,
    Number(
      (
        current.ease_factor +
        (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
      ).toFixed(3)
    )
  );
  const now = new Date();
  const nextReview = new Date(now.getTime() + nextInterval * 86_400_000).toISOString();

  return {
    next_review_at: nextReview,
    ease_factor: nextEase,
    interval_days: nextInterval,
    repetitions: nextReps,
    last_practiced_at: now.toISOString(),
  };
}

export function exportLocalBackupJson(): string {
  return JSON.stringify(loadLocalState(), null, 2);
}

export function importLocalBackupJson(rawJson: string): LocalStoreState {
  const parsed = JSON.parse(rawJson) as Partial<LocalStoreState>;
  const merged: LocalStoreState = {
    bookmarks: parsed.bookmarks ?? {},
    readItems: parsed.readItems ?? {},
    questionProgress: parsed.questionProgress ?? {},
    practiceSessions: parsed.practiceSessions ?? [],
    preferences: { ...DEFAULT_PREFS, ...(parsed.preferences ?? {}) },
    readingProgress: parsed.readingProgress ?? {},
  };
  saveLocalState(merged);
  return merged;
}
