import { useState } from "react";
import { Download, Upload, X } from "lucide-react";
import { IS_STATIC_MODE, toggleSource } from "../api/client";
import { exportLocalBackupJson, importLocalBackupJson } from "../api/localStore";
import type { HealthResponse, SourceOut } from "../types/digest";

interface SourcesModalProps {
  health: HealthResponse | null;
  sources: SourceOut[];
  onSourcesChange: (sources: SourceOut[]) => void;
  onClose: () => void;
}

export function SourcesModal({
  health,
  sources,
  onSourcesChange,
  onClose,
}: SourcesModalProps) {
  const [backupMessage, setBackupMessage] = useState("");
  const eh = health?.enrichment_health;

  const handleToggle = async (src: SourceOut) => {
    const updated = await toggleSource(src.id, !src.enabled);
    onSourcesChange(sources.map((s) => (s.id === updated.id ? updated : s)));
  };

  const handleExportBackup = () => {
    const blob = new Blob([exportLocalBackupJson()], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ainews-study-backup.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportBackup = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      importLocalBackupJson(text);
      setBackupMessage("Backup imported! Reloading study state...");
      window.location.reload();
    } catch {
      setBackupMessage("Invalid backup JSON file.");
    }
  };

  const opdsUrl = IS_STATIC_MODE
    ? `${window.location.origin}${window.location.pathname.replace(/\/$/, "")}/api/opds.xml`
    : `${window.location.origin}/api/opds`;

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs"
    >
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 pb-3 dark:border-slate-800">
          <h2 className="text-lg font-bold">Provider Health, OPDS &amp; Sources</h2>
          <button type="button" onClick={onClose} aria-label="Close settings">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 space-y-5 text-xs">
          <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <div className="font-bold text-slate-900 dark:text-slate-100">
              Active Provider: {health?.active_provider ?? "unknown"} ({health?.active_model ?? "—"})
            </div>
            {eh && (
              <div className="mt-2 grid grid-cols-2 gap-2 text-slate-600 sm:grid-cols-3 dark:text-slate-300">
                <div>Success rate: {(eh.success_rate * 100).toFixed(0)}%</div>
                <div>Avg latency: {eh.avg_latency_ms} ms</div>
                <div>Cache hits: {eh.cache_hits}</div>
                <div>Fallbacks: {eh.fallback_count}</div>
                <div>Rate limits: {eh.rate_limit_errors}</div>
                <div>Invalid JSON: {eh.invalid_json_errors}</div>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <div className="font-bold text-slate-900 dark:text-slate-100">
              Android E-Reader OPDS Catalog URL
            </div>
            <p className="mt-1 text-slate-500 dark:text-slate-400">
              Add this URL inside KOReader, Moon+ Reader, or Librera to pull daily .epub editions directly:
            </p>
            <code className="mt-2 block break-all rounded bg-slate-100 p-2 font-mono text-[11px] dark:bg-slate-800">
              {opdsUrl}
            </code>
          </div>

          <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
            <div className="font-bold text-slate-900 dark:text-slate-100">
              On-Device Study &amp; Bookmark Backup
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={handleExportBackup}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5" />
                <span>Export Backup (.json)</span>
              </button>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800">
                <Upload className="h-3.5 w-3.5" />
                <span>Import Backup</span>
                <input type="file" accept="application/json" onChange={handleImportBackup} className="hidden" />
              </label>
            </div>
            {backupMessage && <p className="mt-2 text-emerald-600">{backupMessage}</p>}
          </div>

          {!IS_STATIC_MODE && sources.length > 0 && (
            <div>
              <h3 className="mb-2 font-bold text-slate-900 dark:text-slate-100">
                Feed Sources ({sources.length})
              </h3>
              <div className="space-y-2">
                {sources.map((src) => (
                  <div
                    key={src.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 p-3 dark:border-slate-800"
                  >
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-900 dark:text-slate-100">{src.name}</div>
                      <div className="truncate text-[11px] text-slate-500">
                        {src.category} · {src.source_type}
                        {src.consecutive_failures > 0 && (
                          <span className="ml-2 text-rose-600">
                            ({src.consecutive_failures} failure{src.consecutive_failures > 1 ? "s" : ""})
                          </span>
                        )}
                      </div>
                    </div>
                    <input
                      type="checkbox"
                      checked={src.enabled}
                      onChange={() => handleToggle(src)}
                      aria-label={`Toggle ${src.name}`}
                      className="h-4 w-4 rounded border-slate-300 text-emerald-600"
                    />
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
