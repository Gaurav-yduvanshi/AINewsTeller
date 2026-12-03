import { useState } from "react";
import { Award, BrainCircuit, CheckCircle, ChevronDown, ChevronUp, Flame, Target } from "lucide-react";
import type {
  DailyChallengeResponse,
  InterviewAnalyticsOut,
  InterviewQuestionOut,
  InterviewRadarItemOut,
} from "../types/digest";

interface InterviewPrepViewProps {
  radarItems: InterviewRadarItemOut[];
  challenge: DailyChallengeResponse | null;
  analytics: InterviewAnalyticsOut | null;
  selectedTrack: string;
  onSelectTrack: (track: string) => void;
  selectedLevel: string;
  onSelectLevel: (level: string) => void;
  dueOnly: boolean;
  onToggleDueOnly: () => void;
  onPracticeQuestion: (question: InterviewQuestionOut, rating: number) => Promise<void>;
  onSelectConcept: (concept: string) => void;
}

const TRACK_OPTIONS = [
  { id: "", label: "All Tracks" },
  { id: "applied_ml", label: "Applied ML & GenAI" },
  { id: "system_design", label: "ML System Design" },
  { id: "research", label: "Research & Foundations" },
  { id: "industry", label: "Product & Strategy" },
];

const LEVEL_OPTIONS = [
  { id: "", label: "All Levels" },
  { id: "understand", label: "L1: Understand" },
  { id: "explain", label: "L2: Explain" },
  { id: "apply", label: "L3: Apply" },
];

function QuestionFlashcard({
  q,
  onPractice,
}: {
  q: InterviewQuestionOut;
  onPractice: (q: InterviewQuestionOut, rating: number) => Promise<void>;
}) {
  const [revealed, setRevealed] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleRate = async (rating: number) => {
    setSubmitting(true);
    try {
      await onPractice(q, rating);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      data-testid={`flashcard-${q.id}`}
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded bg-emerald-500/10 px-2 py-0.5 font-semibold text-emerald-700 dark:text-emerald-300">
            {q.track}
          </span>
          <span className="rounded bg-sky-500/10 px-2 py-0.5 font-semibold uppercase text-sky-700 dark:text-sky-300">
            {q.level}
          </span>
          <span className="rounded bg-slate-100 px-2 py-0.5 font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
            {q.difficulty}
          </span>
          <span className="rounded bg-slate-100 px-2 py-0.5 text-slate-500 dark:bg-slate-800 dark:text-slate-400">
            {q.score_source === "llm" ? "Nemotron" : "Heuristic"}
          </span>
        </div>

        <div className="text-slate-500 dark:text-slate-400">
          {q.last_practiced_at ? (
            <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
              <CheckCircle className="h-3.5 w-3.5" />
              Next: {q.interval_days}d (rep {q.repetitions})
            </span>
          ) : (
            <span>New</span>
          )}
        </div>
      </div>

      {q.item_title && (
        <p className="mt-2 text-xs font-medium text-slate-500 dark:text-slate-400">
          Context: {q.item_title}
        </p>
      )}
      <h4 className="mt-1 text-sm font-semibold text-slate-900 dark:text-slate-100">
        {q.question}
      </h4>

      <div className="mt-3">
        <button
          type="button"
          onClick={() => setRevealed((prev) => !prev)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
        >
          {revealed ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          <span>{revealed ? "Hide Answer Framework" : "Reveal Answer Framework"}</span>
        </button>
      </div>

      {revealed && (
        <div className="mt-3 space-y-3 rounded-xl bg-slate-50 p-3.5 text-xs dark:bg-slate-800/70">
          <div>
            <div className="font-semibold text-slate-900 dark:text-slate-100">
              Answer Framework:
            </div>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-slate-700 dark:text-slate-300">
              {q.answer_framework.map((pt, idx) => (
                <li key={idx}>{pt}</li>
              ))}
            </ul>
          </div>
          {q.follow_up && (
            <div className="border-t border-slate-200 pt-2 text-slate-600 dark:border-slate-700 dark:text-slate-300">
              <span className="font-semibold text-slate-900 dark:text-slate-100">Follow-up Probe: </span>
              {q.follow_up}
            </div>
          )}

          <div className="border-t border-slate-200 pt-2.5 dark:border-slate-700">
            <div className="mb-1.5 text-[11px] font-medium text-slate-500 dark:text-slate-400">
              Rate your recall (SM-2 Spaced Repetition):
            </div>
            <div className="flex flex-wrap gap-1.5">
              {[
                { r: 1, label: "1 · Forgot" },
                { r: 2, label: "2 · Hard" },
                { r: 3, label: "3 · Okay" },
                { r: 4, label: "4 · Good" },
                { r: 5, label: "5 · Mastered" },
              ].map((opt) => (
                <button
                  key={opt.r}
                  type="button"
                  disabled={submitting}
                  onClick={() => handleRate(opt.r)}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-emerald-500 hover:bg-emerald-50 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-emerald-500/20"
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function InterviewPrepView({
  radarItems,
  challenge,
  analytics,
  selectedTrack,
  onSelectTrack,
  selectedLevel,
  onSelectLevel,
  dueOnly,
  onToggleDueOnly,
  onPracticeQuestion,
  onSelectConcept,
}: InterviewPrepViewProps) {
  const [subMode, setSubMode] = useState<"challenge" | "radar">("radar");

  const filteredQuestionsForItem = (item: InterviewRadarItemOut) =>
    item.questions.filter((q) => {
      if (selectedTrack && q.track !== selectedTrack) return false;
      if (selectedLevel && q.level !== selectedLevel) return false;
      if (dueOnly && !q.is_due) return false;
      return true;
    });

  return (
    <div className="space-y-6">
      {analytics && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <Flame className="h-4 w-4 text-amber-500" />
              <span>Practice Streak</span>
            </div>
            <div className="mt-1 text-2xl font-bold">{analytics.streak_days} day(s)</div>
            <div className="text-xs text-slate-500 dark:text-slate-400">
              {analytics.total_sessions} total reviews
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <Target className="h-4 w-4 text-emerald-500" />
              <span>Coverage & Due</span>
            </div>
            <div className="mt-1 text-2xl font-bold">
              {analytics.practiced_questions}/{analytics.total_questions}
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400">
              {analytics.due_questions} due for review
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <Award className="h-4 w-4 text-sky-500" />
              <span>Avg Confidence</span>
            </div>
            <div className="mt-1 text-2xl font-bold">
              {analytics.avg_confidence !== null ? `${analytics.avg_confidence}/5` : "—"}
            </div>
            <div className="text-xs text-slate-500 dark:text-slate-400">SM-2 spaced recall</div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
              <BrainCircuit className="h-4 w-4 text-violet-500" />
              <span>Weak Topics</span>
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {analytics.weak_topics.length === 0 ? (
                <span className="text-xs text-slate-500">All practiced topics healthy</span>
              ) : (
                analytics.weak_topics.slice(0, 3).map((wt) => (
                  <span
                    key={wt.topic}
                    className="rounded bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:text-amber-300"
                  >
                    {wt.topic}
                  </span>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setSubMode("radar")}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              subMode === "radar"
                ? "bg-slate-900 text-white dark:bg-emerald-600"
                : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            Interview Radar ({radarItems.length})
          </button>
          <button
            type="button"
            onClick={() => setSubMode("challenge")}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              subMode === "challenge"
                ? "bg-slate-900 text-white dark:bg-emerald-600"
                : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            }`}
          >
            Daily 5-Question Challenge ({challenge?.questions.length ?? 0})
          </button>
        </div>

        {subMode === "radar" && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex flex-wrap gap-1">
              {TRACK_OPTIONS.map((opt) => (
                <button
                  key={opt.id || "all-tracks"}
                  type="button"
                  onClick={() => onSelectTrack(opt.id)}
                  className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                    selectedTrack === opt.id
                      ? "bg-emerald-600 text-white"
                      : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <select
              aria-label="Filter preparation level"
              value={selectedLevel}
              onChange={(e) => onSelectLevel(e.target.value)}
              className="h-8 rounded-lg border border-slate-200 bg-white px-2 text-xs dark:border-slate-700 dark:bg-slate-800"
            >
              {LEVEL_OPTIONS.map((lvl) => (
                <option key={lvl.id || "all-levels"} value={lvl.id}>
                  {lvl.label}
                </option>
              ))}
            </select>

            <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={dueOnly}
                onChange={onToggleDueOnly}
                className="rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
              />
              <span>Due only</span>
            </label>
          </div>
        )}
      </div>

      {subMode === "challenge" ? (
        <div className="space-y-4">
          <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3 text-xs text-slate-700 dark:text-slate-300">
            Curated mix of <strong>{challenge?.due_included ?? 0}</strong> overdue spaced-repetition
            reviews and <strong>{challenge?.new_included ?? 0}</strong> new high-signal interview prompts
            for <strong>{challenge?.digest_date}</strong>.
          </div>
          {challenge?.questions.length ? (
            <div className="grid gap-4 lg:grid-cols-2">
              {challenge.questions.map((q) => (
                <QuestionFlashcard key={q.id} q={q} onPractice={onPracticeQuestion} />
              ))}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700">
              No challenge questions yet. Refresh the daily briefing first.
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-5">
          {radarItems.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700">
              No interview items match the selected filters.
            </div>
          ) : (
            radarItems.map((entry) => {
              const { item } = entry;
              const questions = filteredQuestionsForItem(entry);
              const rubricEntries = Object.entries(item.rubric || {});
              return (
                <section
                  key={item.id}
                  className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="font-semibold text-emerald-700 dark:text-emerald-400">
                          {item.source_name}
                        </span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                          {item.score_source === "llm" ? "LLM Rubric" : "Heuristic Rubric"}
                        </span>
                        <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 font-bold text-emerald-700 dark:text-emerald-300">
                          Score {item.interview_score.toFixed(1)}/10
                        </span>
                      </div>
                      <h3 className="mt-1.5 text-lg font-bold text-slate-900 dark:text-slate-100">
                        {item.title}
                      </h3>
                    </div>
                  </div>

                  {item.why_interviewers_care && (
                    <p className="mt-2.5 text-sm text-slate-700 dark:text-slate-300">
                      <span className="font-semibold text-slate-900 dark:text-slate-100">
                        Why interviewers care:{" "}
                      </span>
                      {item.why_interviewers_care}
                    </p>
                  )}

                  {item.system_design_angle && (
                    <p className="mt-2 rounded-xl bg-slate-50 p-3 text-xs text-slate-700 dark:bg-slate-800/60 dark:text-slate-300">
                      <span className="font-semibold text-slate-900 dark:text-slate-100">
                        System design &amp; trade-offs:{" "}
                      </span>
                      {item.system_design_angle}
                    </p>
                  )}

                  {rubricEntries.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {rubricEntries.map(([dim, val]) => (
                        <span
                          key={dim}
                          className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                        >
                          {dim.replaceAll("_", " ")}: <strong>{Number(val).toFixed(1)}</strong>
                        </span>
                      ))}
                    </div>
                  )}

                  {item.key_concepts.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {item.key_concepts.map((concept) => (
                        <button
                          key={concept}
                          type="button"
                          onClick={() => onSelectConcept(concept)}
                          className="rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-0.5 text-[11px] font-medium text-sky-700 hover:bg-sky-500/20 dark:text-sky-300"
                        >
                          {concept}
                        </button>
                      ))}
                    </div>
                  )}

                  {questions.length > 0 && (
                    <div className="mt-4 grid gap-3 lg:grid-cols-2">
                      {questions.map((q) => (
                        <QuestionFlashcard key={q.id} q={q} onPractice={onPracticeQuestion} />
                      ))}
                    </div>
                  )}
                </section>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
