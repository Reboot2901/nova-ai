import { ArrowRight, CheckCircle2, Layers, MessageSquare } from 'lucide-react';
import type { NavItemConfig } from '../utils/navigation';

interface ModuleRoadmapPageProps {
  module: NavItemConfig;
  onAskNova: (prompt: string) => void;
  onReturnHome: () => void;
}

export function ModuleRoadmapPage({ module, onAskNova, onReturnHome }: ModuleRoadmapPageProps) {
  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <section className="nova-glass rounded-2xl p-6 sm:p-8 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="inline-flex items-center gap-1.5 text-xs font-mono uppercase tracking-wider px-3 py-1 rounded-full bg-[#38BDF8]/15 text-[#7DD3FC] border border-[#38BDF8]/35">
            <Layers className="w-3.5 h-3.5" />
            Scheduled for Phase {module.phase}
          </span>
          <span className="text-xs text-[#94A3B8]">Current build: Phase 1 — NOVA Foundation</span>
        </div>

        <div>
          <h1 className="text-2xl font-bold text-[#E6F1FF]">{module.label}</h1>
          <p className="text-sm text-[#94A3B8] mt-1.5 leading-relaxed">{module.description}</p>
        </div>

        <div className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-4 space-y-2.5">
          <div className="text-xs font-semibold uppercase tracking-wider text-[#67E8F9]">
            Planned Capabilities (Phase {module.phase})
          </div>
          <ul className="space-y-2">
            {module.plannedHighlights.map((item) => (
              <li key={item} className="flex items-start gap-2.5 text-xs sm:text-sm text-[#E6F1FF]/90">
                <CheckCircle2 className="w-4 h-4 text-[#00D9FF] shrink-0 mt-0.5" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <p className="text-xs text-[#94A3B8] leading-relaxed">
          Following NOVA&apos;s phase-gated engineering rules, no simulated telemetry, mock external
          integrations, or non-functional action buttons are placed here prior to Phase {module.phase}.
        </p>

        <div className="flex flex-wrap gap-3 pt-1">
          <button
            type="button"
            onClick={() => onAskNova(module.suggestedPrompt)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14] font-semibold text-xs sm:text-sm transition-colors cursor-pointer"
          >
            <MessageSquare className="w-4 h-4" />
            Ask NOVA Core About {module.shortLabel}
          </button>
          <button
            type="button"
            onClick={onReturnHome}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#111C2E] hover:bg-slate-800 text-[#E6F1FF] border border-slate-700 text-xs sm:text-sm font-medium cursor-pointer"
          >
            Back to Command Centre
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </section>
    </div>
  );
}
