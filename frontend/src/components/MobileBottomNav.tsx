import { Bookmark, BookOpen, BrainCircuit, FlaskConical, Newspaper } from "lucide-react";
import type { ActiveTab } from "../types/digest";

interface MobileBottomNavProps {
  activeTab: ActiveTab;
  onSelectTab: (tab: ActiveTab) => void;
}

export function MobileBottomNav({ activeTab, onSelectTab }: MobileBottomNavProps) {
  const items: { id: ActiveTab; label: string; icon: typeof Newspaper }[] = [
    { id: "news", label: "News", icon: Newspaper },
    { id: "papers", label: "Papers", icon: FlaskConical },
    { id: "interview", label: "Interview", icon: BrainCircuit },
    { id: "reader", label: "Reader", icon: BookOpen },
    { id: "saved", label: "Saved", icon: Bookmark },
  ];

  return (
    <nav
      aria-label="Mobile navigation"
      className="safe-bottom fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 backdrop-blur-md md:hidden dark:border-slate-800 dark:bg-slate-950/95"
    >
      <div className="grid grid-cols-5">
        {items.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTab(item.id)}
              className={`flex min-h-[56px] flex-col items-center justify-center gap-0.5 px-1 text-[11px] font-medium transition ${
                active
                  ? "text-emerald-600 dark:text-emerald-400"
                  : "text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200"
              }`}
            >
              <Icon className="h-5 w-5" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
