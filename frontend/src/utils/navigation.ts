import type { NavModuleId, UserPreferences } from '../types/nova';

export interface NavItemConfig {
  id: NavModuleId;
  label: string;
  shortLabel: string;
  group: 'Core' | 'Productivity' | 'Intelligence' | 'Governance';
  phase: number;
  activeInPhase1: boolean;
  description: string;
  plannedHighlights: string[];
  suggestedPrompt: string;
}

export const NAV_ITEMS: NavItemConfig[] = [
  {
    id: 'command-centre',
    label: 'Command Centre',
    shortLabel: 'Command',
    group: 'Core',
    phase: 1,
    activeInPhase1: true,
    description: 'Central operational overview, NOVA Core state, readiness probes, and quick commands.',
    plannedHighlights: [],
    suggestedPrompt: 'Give me a concise briefing on my NOVA Phase 1 capabilities.',
  },
  {
    id: 'ai-chat',
    label: 'AI Chat',
    shortLabel: 'Chat',
    group: 'Core',
    phase: 1,
    activeInPhase1: true,
    description: 'Natural multi-turn Gemini conversations with streaming responses and local history.',
    plannedHighlights: [],
    suggestedPrompt: 'Help me plan my priorities for today.',
  },
  {
    id: 'voice-assistant',
    label: 'Voice Assistant',
    shortLabel: 'Voice',
    group: 'Core',
    phase: 2,
    activeInPhase1: true,
    description: 'Two-way push-to-talk speech recognition, neural Edge TTS, live waveforms, and consent-gated local wake word.',
    plannedHighlights: [],
    suggestedPrompt: 'Hello NOVA, introduce your Phase 2 voice capabilities concisely.',
  },
  {
    id: 'my-day',
    label: 'My Day',
    shortLabel: 'My Day',
    group: 'Productivity',
    phase: 5,
    activeInPhase1: true,
    description: 'Morning briefings, daily agenda, priority tasks, goals, and end-of-day reflections.',
    plannedHighlights: [],
    suggestedPrompt: 'Help me structure a realistic daily schedule for work and study.',
  },
  {
    id: 'tasks-reminders',
    label: 'Tasks & Reminders',
    shortLabel: 'Tasks',
    group: 'Productivity',
    phase: 5,
    activeInPhase1: true,
    description: 'Persistent task tracker with priorities, subtasks, recurring items, and timezone-aware reminders.',
    plannedHighlights: [],
    suggestedPrompt: 'Help me break a complex software project into prioritised milestones.',
  },
  {
    id: 'calendar',
    label: 'Calendar',
    shortLabel: 'Calendar',
    group: 'Productivity',
    phase: 5,
    activeInPhase1: true,
    description: 'Authorised Google Calendar synchronisation, conflict detection, and approval-gated scheduling.',
    plannedHighlights: [],
    suggestedPrompt: 'What OAuth scopes are needed for least-privilege Google Calendar integration?',
  },
  {
    id: 'email',
    label: 'Email',
    shortLabel: 'Email',
    group: 'Productivity',
    phase: 5,
    activeInPhase1: true,
    description: 'Authorised Gmail triage, unread digests, deadline extraction, and approval-gated replies.',
    plannedHighlights: [],
    suggestedPrompt: 'Draft a concise, professional follow-up email for a project status update.',
  },
  {
    id: 'documents',
    label: 'Documents',
    shortLabel: 'Docs',
    group: 'Intelligence',
    phase: 6,
    activeInPhase1: true,
    description: 'NOVA Docs secure RAG pipeline for PDF, DOCX, XLSX, CSV, TXT, and supported images.',
    plannedHighlights: [],
    suggestedPrompt: 'Explain how a secure RAG pipeline prevents document prompt injection.',
  },
  {
    id: 'vision',
    label: 'Vision',
    shortLabel: 'Vision',
    group: 'Intelligence',
    phase: 8,
    activeInPhase1: true,
    description: 'NOVA Vision consent-gated screenshot, image, OCR, and optional webcam analysis.',
    plannedHighlights: [],
    suggestedPrompt: 'How does NOVA Vision keep uploaded screenshots private?',
  },
  {
    id: 'research',
    label: 'Research',
    shortLabel: 'Research',
    group: 'Intelligence',
    phase: 6,
    activeInPhase1: true,
    description: 'NOVA Research evidence-based multi-source web synthesis and citation verification.',
    plannedHighlights: [],
    suggestedPrompt: 'Create a structured research plan to evaluate vector databases for personal AI.',
  },
  {
    id: 'cybersecurity',
    label: 'Cybersecurity',
    shortLabel: 'Security Ops',
    group: 'Intelligence',
    phase: 6,
    activeInPhase1: true,
    description: 'NOVA Guard defensive SOC alert triage, log analysis, MITRE ATT&CK mapping, and GRC reviews.',
    plannedHighlights: [],
    suggestedPrompt: 'Walk me through a defensive SOC triage checklist for suspicious login alerts.',
  },
  {
    id: 'learning',
    label: 'Learning',
    shortLabel: 'Scholar',
    group: 'Intelligence',
    phase: 6,
    activeInPhase1: true,
    description: 'NOVA Scholar structured certification paths, quizzes, flashcards, and spaced repetition.',
    plannedHighlights: [],
    suggestedPrompt: 'Create a 5-question CompTIA Security+ practice quiz with explanations.',
  },
  {
    id: 'lifestyle',
    label: 'Lifestyle',
    shortLabel: 'Life',
    group: 'Intelligence',
    phase: 6,
    activeInPhase1: true,
    description: 'NOVA Life habit tracking, routines, workout schedules, meal planning, and reflections.',
    plannedHighlights: [],
    suggestedPrompt: 'Design a balanced 30-minute weekday desk-worker mobility and exercise routine.',
  },
  {
    id: 'ai-agents',
    label: 'AI Agents',
    shortLabel: 'Agents',
    group: 'Intelligence',
    phase: 1,
    activeInPhase1: true,
    description: 'Registry of all 12 NOVA agents, their permissions, execution limits, and rollout status.',
    plannedHighlights: [],
    suggestedPrompt: 'Explain how NOVA Core coordinates specialised agents safely.',
  },
  {
    id: 'system-monitor',
    label: 'System Monitor',
    shortLabel: 'System',
    group: 'Governance',
    phase: 4,
    activeInPhase1: true,
    description: 'NOVA System Windows 11 desktop companion for real psutil telemetry and allowlisted control.',
    plannedHighlights: [],
    suggestedPrompt: 'What diagnostics help identify why a Windows 11 laptop is running slowly?',
  },
  {
    id: 'automations',
    label: 'Automation Studio',
    shortLabel: 'Auto',
    group: 'Governance',
    phase: 7,
    activeInPhase1: true,
    description: 'NOVA Automation Studio: persistent scheduler, natural-language creator, dry-run preview & quiet hours.',
    plannedHighlights: [],
    suggestedPrompt: 'Design a safe weekday morning briefing workflow with approval gates.',
  },
  {
    id: 'connected-devices',
    label: 'Connected Devices',
    shortLabel: 'Devices',
    group: 'Governance',
    phase: 8,
    activeInPhase1: true,
    description: 'Pair authorised mobile/tablet devices with short-lived single-use codes, view sync status & revoke access.',
    plannedHighlights: [],
    suggestedPrompt: 'How does NOVA secure cross-device pairing without permanent QR credentials?',
  },
  {
    id: 'mobile-access',
    label: 'Mobile Access',
    shortLabel: 'Mobile',
    group: 'Governance',
    phase: 8,
    activeInPhase1: true,
    description: 'Installable PWA guidance, mobile notification centre, lock-screen privacy & mobile controls.',
    plannedHighlights: [],
    suggestedPrompt: 'How do I install NOVA AI as a Progressive Web App on Android or iOS?',
  },
  {
    id: 'memory',
    label: 'Memory',
    shortLabel: 'Memory',
    group: 'Governance',
    phase: 3,
    activeInPhase1: true,
    description: 'NOVA Memory short-term, long-term, and semantic memory with provenance and deletion controls.',
    plannedHighlights: [],
    suggestedPrompt: 'What safeguards prevent untrusted content from poisoning an AI memory store?',
  },
  {
    id: 'approval-centre',
    label: 'Approval Centre',
    shortLabel: 'Approvals',
    group: 'Governance',
    phase: 7,
    activeInPhase1: true,
    description: 'Human-in-the-loop risk classification gate for sensitive actions and global emergency stop.',
    plannedHighlights: [],
    suggestedPrompt: 'How should actions be classified across read-only, low-impact, and sensitive tiers?',
  },
  {
    id: 'analytics',
    label: 'Analytics',
    shortLabel: 'Analytics',
    group: 'Governance',
    phase: 8,
    activeInPhase1: true,
    description: 'Genuine recorded productivity, token usage, estimated cost, agent success, and security metrics.',
    plannedHighlights: [],
    suggestedPrompt: 'How can I optimise my Gemini token usage and latency in NOVA?',
  },
  {
    id: 'activity-logs',
    label: 'Activity Logs',
    shortLabel: 'Activity',
    group: 'Governance',
    phase: 1,
    activeInPhase1: true,
    description: 'Real server-recorded audit trail of NOVA Core requests, settings updates, and errors.',
    plannedHighlights: [],
    suggestedPrompt: 'What fields belong in a privacy-safe AI assistant audit log?',
  },
  {
    id: 'security',
    label: 'Security',
    shortLabel: 'Security',
    group: 'Governance',
    phase: 1,
    activeInPhase1: true,
    description: 'NOVA Security Centre displaying active Phase 1 safeguards and upcoming security milestones.',
    plannedHighlights: [],
    suggestedPrompt: 'Review my Phase 1 security posture and recommend next hardening steps.',
  },
  {
    id: 'settings',
    label: 'Settings',
    shortLabel: 'Settings',
    group: 'Governance',
    phase: 1,
    activeInPhase1: true,
    description: 'Configure user identity, Gemini model selection, personality, motion, and integration status.',
    plannedHighlights: [],
    suggestedPrompt: 'What model should I choose between Gemini 3.8 Flash and Gemini 4 Neon?',
  },
];

export const NAV_GROUPS: Array<NavItemConfig['group']> = [
  'Core',
  'Productivity',
  'Intelligence',
  'Governance',
];

export function getNavItem(id: NavModuleId): NavItemConfig {
  return NAV_ITEMS.find((item) => item.id === id) ?? NAV_ITEMS[0];
}

export function getTimeOfDayGreeting(
  name: string,
  style: UserPreferences['greeting_style'],
  now: Date = new Date(),
): string {
  const hour = now.getHours();
  const period = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
  const cleanName = name.trim() || 'Operator';
  if (style === 'minimal') {
    return `${period}, ${cleanName}`;
  }
  if (style === 'warm') {
    return `${period}, ${cleanName}. Ready when you are.`;
  }
  return `${period}, ${cleanName}. NOVA Core standing by.`;
}

export function formatRelativeTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const diffSec = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (diffSec < 45) return 'Just now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
