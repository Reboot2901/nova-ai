import type { ComponentType } from 'react';
import {
  Activity,
  BarChart3,
  Bot,
  Brain,
  Calendar,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Eye,
  FileText,
  GraduationCap,
  HeartPulse,
  LayoutDashboard,
  Lock,
  Mail,
  MessageSquare,
  Mic,
  Search,
  Settings,
  Shield,
  ShieldCheck,
  Smartphone,
  Sun,
  Wifi,
  Workflow,
  X,
} from 'lucide-react';
import type { NavModuleId, ReadinessState } from '../../types/nova';
import { NAV_GROUPS, NAV_ITEMS } from '../../utils/navigation';

interface SidebarProps {
  activeModule: NavModuleId;
  onSelect: (id: NavModuleId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  aiConfigured: boolean;
  aiStatus?: ReadinessState;
  aiStatusLabel?: string;
  backendOnline: boolean;
}

const ICONS: Record<NavModuleId, ComponentType<{ className?: string }>> = {
  'command-centre': LayoutDashboard,
  'ai-chat': MessageSquare,
  'voice-assistant': Mic,
  'my-day': Sun,
  'ai-agents': Bot,
  'tasks-reminders': CheckSquare,
  calendar: Calendar,
  email: Mail,
  documents: FileText,
  vision: Eye,
  research: Search,
  cybersecurity: Shield,
  learning: GraduationCap,
  'system-monitor': Cpu,
  lifestyle: HeartPulse,
  automations: Workflow,
  'connected-devices': Wifi,
  'mobile-access': Smartphone,
  memory: Brain,
  'approval-centre': ShieldCheck,
  analytics: BarChart3,
  'activity-logs': Activity,
  security: Lock,
  settings: Settings,
};

export function Sidebar({
  activeModule,
  onSelect,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  aiConfigured,
  aiStatus,
  aiStatusLabel,
  backendOnline,
}: SidebarProps) {
  const handleNavClick = (id: NavModuleId) => {
    onSelect(id);
    onCloseMobile();
  };

  const navContent = (isMobileDrawer: boolean) => {
    const isIconOnly = collapsed && !isMobileDrawer;
    return (
      <div className="flex flex-col h-full bg-[#0D1525] border-r border-[#00D9FF]/15">
        {/* Brand header */}
        <div className="h-16 px-3.5 flex items-center justify-between border-b border-slate-800/80 shrink-0">
          <button
            type="button"
            onClick={() => handleNavClick('command-centre')}
            className="flex items-center gap-2.5 min-w-0 cursor-pointer text-left"
          >
            <img src="/nova-icon.svg" alt="NOVA logo" className="w-8 h-8 shrink-0" />
            {!isIconOnly && (
              <div className="min-w-0">
                <div className="text-sm font-bold tracking-wider text-[#E6F1FF] leading-tight">
                  NOVA <span className="text-[#00D9FF]">AI</span>
                </div>
                <div className="text-[10px] text-[#94A3B8] truncate">v2.0 · 12 Active Agents</div>
              </div>
            )}
          </button>

          {isMobileDrawer ? (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#E6F1FF] hover:bg-slate-800/80 cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          ) : (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#00D9FF] hover:bg-slate-800/80 transition-colors cursor-pointer"
            >
              {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
            </button>
          )}
        </div>

        {/* Navigation list */}
        <nav aria-label="NOVA modules" className="flex-1 overflow-y-auto py-3 px-2 space-y-4">
          {NAV_GROUPS.map((group) => {
            const items = NAV_ITEMS.filter((item) => item.group === group);
            return (
              <div key={group}>
                {!isIconOnly && (
                  <div className="px-2.5 mb-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#94A3B8]/80">
                    {group}
                  </div>
                )}
                <ul className="space-y-0.5">
                  {items.map((item) => {
                    const Icon = ICONS[item.id];
                    const active = activeModule === item.id;
                    return (
                      <li key={item.id}>
                        <button
                          type="button"
                          onClick={() => handleNavClick(item.id)}
                          title={isIconOnly ? `${item.label}${item.activeInPhase1 ? '' : ` (Phase ${item.phase})`}` : undefined}
                          aria-current={active ? 'page' : undefined}
                          className={`w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors cursor-pointer ${
                            isIconOnly ? 'justify-center' : 'justify-between'
                          } ${
                            active
                              ? 'bg-[#00D9FF]/15 text-[#E6F1FF] border border-[#00D9FF]/35'
                              : 'text-[#94A3B8] hover:text-[#E6F1FF] hover:bg-[#111C2E]/80 border border-transparent'
                          }`}
                        >
                          <span className="flex items-center gap-2.5 min-w-0">
                            <Icon
                              className={`w-4 h-4 shrink-0 ${
                                active ? 'text-[#00D9FF]' : item.activeInPhase1 ? 'text-[#38BDF8]/80' : 'text-slate-500'
                              }`}
                            />
                            {!isIconOnly && <span className="truncate">{item.label}</span>}
                          </span>
                          {!isIconOnly && !item.activeInPhase1 && (
                            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800/90 text-slate-400 shrink-0">
                              P{item.phase}
                            </span>
                          )}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
        </nav>

        {/* Bottom connectivity indicator */}
        <div className="p-3 border-t border-slate-800/80 shrink-0">
          <div
            className={`flex items-center gap-2 rounded-lg bg-[#070B14]/70 border border-slate-800 px-2.5 py-2 ${
              isIconOnly ? 'justify-center' : ''
            }`}
          >
            <span
              className={`w-2 h-2 rounded-full shrink-0 ${
                !backendOnline ||
                aiStatus === 'authentication_failed' ||
                aiStatus === 'provider_unavailable'
                  ? 'bg-[#EF4444]'
                  : aiStatus === 'ai_operational'
                    ? 'bg-[#22C55E]'
                    : aiStatus === 'service_degraded' ||
                        aiStatus === 'rate_limited' ||
                        aiStatus === 'fallback_active' ||
                        aiStatus === 'retrying' ||
                        !aiConfigured
                      ? 'bg-[#F59E0B]'
                      : 'bg-[#38BDF8]'
              }`}
              aria-hidden="true"
            />
            {!isIconOnly && (
              <div className="min-w-0">
                <div className="text-xs font-medium text-[#E6F1FF] truncate">
                  {!backendOnline
                    ? 'Backend Offline'
                    : aiStatusLabel || (aiConfigured ? 'AI Configured' : 'Unconfigured')}
                </div>
                <div className="text-[10px] text-[#94A3B8] truncate">Local Dev Mode</div>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={`hidden lg:block shrink-0 transition-[width] duration-200 h-screen sticky top-0 ${
          collapsed ? 'w-[70px]' : 'w-64'
        }`}
      >
        {navContent(false)}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-xs"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 w-72 max-w-[85vw] h-full shadow-2xl">
            {navContent(true)}
          </div>
        </div>
      )}
    </>
  );
}
