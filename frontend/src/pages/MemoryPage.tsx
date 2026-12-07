import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  AlertCircle,
  Brain,
  Check,
  Download,
  Edit3,
  Plus,
  Search,
  ShieldAlert,
  Trash2,
  X,
} from 'lucide-react';
import type { MemoryCategory, MemoryRecord, UserPreferences } from '../types/nova';
import { novaApi } from '../services/api';
import { formatRelativeTime } from '../utils/navigation';

interface MemoryPageProps {
  preferences: UserPreferences;
  onSavePreferences: (next: UserPreferences) => Promise<void>;
  onConversationsCleared: () => Promise<void>;
  onActivityChanged: () => Promise<void>;
}

const CATEGORIES: Array<{ value: MemoryCategory; label: string }> = [
  { value: 'preference', label: 'Preference' },
  { value: 'personal_fact', label: 'Personal Fact' },
  { value: 'project', label: 'Project' },
  { value: 'learning_goal', label: 'Learning Goal' },
  { value: 'routine', label: 'Routine' },
  { value: 'decision', label: 'Decision' },
  { value: 'summary', label: 'Summary' },
];

export function MemoryPage({
  preferences,
  onSavePreferences,
  onConversationsCleared,
  onActivityChanged,
}: MemoryPageProps) {
  const [items, setItems] = useState<MemoryRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');

  const [newContent, setNewContent] = useState('');
  const [newCategory, setNewCategory] = useState<MemoryCategory>('preference');
  const [savingNew, setSavingNew] = useState(false);

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editContent, setEditContent] = useState('');
  const [editCategory, setEditCategory] = useState<MemoryCategory>('preference');

  const [confirmAction, setConfirmAction] = useState<'clear_memories' | 'clear_chats' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadMemories = useCallback(
    async (q = searchQuery, cat = categoryFilter) => {
      setLoading(true);
      setError(null);
      try {
        const res = await novaApi.listMemories(
          q.trim() || undefined,
          cat === 'all' ? undefined : cat,
        );
        setItems(res.items);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to load NOVA Memory.');
      } finally {
        setLoading(false);
      }
    },
    [searchQuery, categoryFilter],
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadMemories(searchQuery, categoryFilter);
    }, 180);
    return () => window.clearTimeout(timer);
  }, [searchQuery, categoryFilter, loadMemories]);

  const handleAddMemory = async (e: FormEvent) => {
    e.preventDefault();
    if (!newContent.trim() || savingNew) return;
    setSavingNew(true);
    setError(null);
    setNotice(null);
    try {
      await novaApi.createMemory({
        content: newContent.trim(),
        category: newCategory,
        source: 'manual_dashboard',
      });
      setNewContent('');
      setNotice('Saved to NOVA Memory with semantic indexing.');
      await Promise.all([loadMemories(), onActivityChanged()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save memory.');
    } finally {
      setSavingNew(false);
    }
  };

  const handleSaveEdit = async (id: string) => {
    if (!editContent.trim()) return;
    setError(null);
    try {
      await novaApi.updateMemory(id, { content: editContent.trim(), category: editCategory });
      setEditingId(null);
      await Promise.all([loadMemories(), onActivityChanged()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update memory.');
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await novaApi.deleteMemory(id);
      setItems((prev) => prev.filter((m) => m.id !== id));
      await onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to delete memory.');
    }
  };

  const handleExport = async () => {
    setError(null);
    try {
      const data = await novaApi.exportMemories();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `nova-memories-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setNotice(`Exported ${data.count} memories to JSON.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.');
    }
  };

  const handleConfirmDestructive = async () => {
    const action = confirmAction;
    setConfirmAction(null);
    setError(null);
    try {
      if (action === 'clear_memories') {
        const res = await novaApi.clearMemories();
        setItems([]);
        setNotice(`Permanently deleted ${res.deleted_count} memories and vectors.`);
      } else if (action === 'clear_chats') {
        const res = await novaApi.clearConversations();
        await onConversationsCleared();
        setNotice(`Cleared ${res.deleted_count} saved conversations.`);
      }
      await onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Action failed.');
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <Brain className="w-6 h-6 text-[#00D9FF]" />
            NOVA Memory
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            User-approved long-term &amp; semantic memory. Secrets, passwords, and prompt injections
            are automatically blocked.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleExport()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#111C2E] hover:bg-slate-800 border border-slate-700 text-xs text-[#E6F1FF] cursor-pointer"
          >
            <Download className="w-3.5 h-3.5 text-[#00D9FF]" />
            Export JSON
          </button>

          <button
            type="button"
            onClick={() =>
              void onSavePreferences({ ...preferences, memory_enabled: !preferences.memory_enabled })
            }
            className={`px-3.5 py-2 rounded-xl border text-xs font-semibold cursor-pointer ${
              preferences.memory_enabled
                ? 'bg-[#00D9FF]/15 text-[#67E8F9] border-[#00D9FF]/35'
                : 'bg-slate-800 text-[#94A3B8] border-slate-700'
            }`}
          >
            {preferences.memory_enabled ? 'Memory Enabled' : 'Memory Disabled'}
          </button>
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div
          role="alert"
          className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3.5 text-xs text-[#FCA5A5] flex items-start gap-2"
        >
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div className="rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/35 p-3 text-xs text-[#86EFAC]">
          {notice}
        </div>
      )}

      {/* Confirmation Banner for Destructive Clear Actions */}
      {confirmAction && (
        <div className="rounded-xl bg-[#F59E0B]/12 border border-[#F59E0B]/45 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-2.5 text-xs">
            <ShieldAlert className="w-5 h-5 text-[#F59E0B] shrink-0" />
            <div>
              <div className="font-semibold text-[#FDE68A]">
                {confirmAction === 'clear_memories'
                  ? 'Permanently delete all saved memories?'
                  : 'Permanently clear all conversation history?'}
              </div>
              <p className="text-[#E6F1FF]/85 mt-0.5">
                This hard-deletes records and vector indexes immediately and cannot be undone.
              </p>
            </div>
          </div>
          <div className="flex gap-2 shrink-0">
            <button
              type="button"
              onClick={() => void handleConfirmDestructive()}
              className="px-3.5 py-1.5 rounded-lg bg-[#EF4444] text-white text-xs font-semibold cursor-pointer"
            >
              Confirm Delete
            </button>
            <button
              type="button"
              onClick={() => setConfirmAction(null)}
              className="px-3 py-1.5 rounded-lg bg-slate-800 text-[#E6F1FF] text-xs cursor-pointer"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Add Memory + Retention Controls */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <form onSubmit={handleAddMemory} className="lg:col-span-8 nova-glass rounded-2xl p-5 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-wider text-[#67E8F9]">
            Add Approved Memory
          </div>
          <div className="flex flex-col sm:flex-row gap-2.5">
            <label htmlFor="new-memory-input" className="sr-only">
              Memory fact or preference
            </label>
            <input
              id="new-memory-input"
              type="text"
              value={newContent}
              onChange={(e) => setNewContent(e.target.value)}
              disabled={!preferences.memory_enabled || savingNew}
              placeholder="e.g., I prefer concise explanations with Python code examples..."
              className="flex-1 min-w-0 rounded-xl bg-[#070B14] border border-slate-700 focus:border-[#00D9FF] px-3.5 py-2.5 text-sm text-[#E6F1FF] placeholder:text-[#94A3B8]/70"
            />
            <select
              aria-label="Memory category"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value as MemoryCategory)}
              disabled={!preferences.memory_enabled}
              className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2.5 text-xs text-[#E6F1FF]"
            >
              {CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
            <button
              type="submit"
              disabled={!preferences.memory_enabled || !newContent.trim() || savingNew}
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] disabled:opacity-45 text-[#070B14] font-semibold text-xs sm:text-sm cursor-pointer shrink-0"
            >
              <Plus className="w-4 h-4" />
              Save
            </button>
          </div>
        </form>

        <section className="lg:col-span-4 nova-glass rounded-2xl p-5 flex flex-col justify-between gap-3">
          <div>
            <label htmlFor="mem-retention" className="block text-xs font-semibold uppercase tracking-wider text-[#67E8F9] mb-2">
              Retention &amp; Privacy
            </label>
            <select
              id="mem-retention"
              value={preferences.memory_retention_days}
              onChange={(e) =>
                void onSavePreferences({
                  ...preferences,
                  memory_retention_days: Number(e.target.value),
                })
              }
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
            >
              <option value={30}>Auto-expire after 30 days</option>
              <option value={90}>Auto-expire after 90 days</option>
              <option value={365}>Auto-expire after 1 year</option>
              <option value={0}>Keep until manually deleted</option>
            </select>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setConfirmAction('clear_memories')}
              className="flex-1 text-xs px-2.5 py-1.5 rounded-lg bg-[#EF4444]/12 hover:bg-[#EF4444]/20 text-[#FCA5A5] border border-[#EF4444]/35 cursor-pointer"
            >
              Clear Memories
            </button>
            <button
              type="button"
              onClick={() => setConfirmAction('clear_chats')}
              className="flex-1 text-xs px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-[#94A3B8] hover:text-[#E6F1FF] border border-slate-700 cursor-pointer"
            >
              Clear Chats
            </button>
          </div>
        </section>
      </div>

      {/* Semantic Search & Category Filters */}
      <section className="nova-glass rounded-2xl p-5 space-y-4">
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1 min-w-0">
            <Search className="w-4 h-4 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Semantic search memories (e.g., coding style, workout time, goals)..."
              aria-label="Search memories"
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 focus:border-[#00D9FF] pl-9 pr-3 py-2 text-xs sm:text-sm text-[#E6F1FF]"
            />
          </div>
          <select
            aria-label="Filter by memory category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
          >
            <option value="all">All categories</option>
            {CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <p className="text-xs text-[#94A3B8] text-center py-6">Loading NOVA Memory...</p>
        ) : items.length === 0 ? (
          <div className="rounded-xl bg-[#070B14]/60 border border-dashed border-slate-700 p-8 text-center text-xs text-[#94A3B8]">
            {searchQuery.trim()
              ? 'No memories matched your semantic search.'
              : 'No memories stored yet. Add a preference above or say "NOVA, remember that..." in AI Chat.'}
          </div>
        ) : (
          <div className="space-y-2.5">
            {items.map((mem) => {
              const isEditing = editingId === mem.id;
              return (
                <article
                  key={mem.id}
                  className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-4 space-y-2"
                >
                  {isEditing ? (
                    <div className="space-y-2.5">
                      <textarea
                        rows={2}
                        value={editContent}
                        onChange={(e) => setEditContent(e.target.value)}
                        aria-label="Edit memory content"
                        className="w-full rounded-lg bg-[#0D1525] border border-[#00D9FF]/50 px-3 py-2 text-sm text-[#E6F1FF]"
                      />
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <select
                          value={editCategory}
                          onChange={(e) => setEditCategory(e.target.value as MemoryCategory)}
                          className="rounded-lg bg-[#0D1525] border border-slate-700 px-2.5 py-1.5 text-xs text-[#E6F1FF]"
                        >
                          {CATEGORIES.map((c) => (
                            <option key={c.value} value={c.value}>
                              {c.label}
                            </option>
                          ))}
                        </select>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => void handleSaveEdit(mem.id)}
                            className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-[#00D9FF] text-[#070B14] text-xs font-semibold cursor-pointer"
                          >
                            <Check className="w-3.5 h-3.5" />
                            Save
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 text-[#94A3B8] text-xs cursor-pointer"
                          >
                            <X className="w-3.5 h-3.5" />
                            Cancel
                          </button>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="flex items-start justify-between gap-3">
                        <p className="text-sm text-[#E6F1FF] leading-relaxed break-words">
                          {mem.content}
                        </p>
                        <div className="flex items-center gap-1 shrink-0">
                          <button
                            type="button"
                            onClick={() => {
                              setEditingId(mem.id);
                              setEditContent(mem.content);
                              setEditCategory(mem.category);
                            }}
                            aria-label="Edit memory"
                            className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#67E8F9] hover:bg-slate-800 cursor-pointer"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => void handleDelete(mem.id)}
                            aria-label="Delete memory"
                            className="p-1.5 rounded-lg text-[#94A3B8] hover:text-[#EF4444] hover:bg-slate-800 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#94A3B8]">
                        <span className="px-2 py-0.5 rounded-full bg-[#00D9FF]/12 text-[#67E8F9] border border-[#00D9FF]/25 capitalize">
                          {mem.category.replace('_', ' ')}
                        </span>
                        <span>source: {mem.source}</span>
                        <span>&middot;</span>
                        <span className="font-mono text-[10px]">{mem.embedding_model}</span>
                        <span>&middot;</span>
                        <span>{formatRelativeTime(mem.updated_at)}</span>
                        {typeof mem.relevance_score === 'number' && (
                          <>
                            <span>&middot;</span>
                            <span className="text-[#22C55E] font-mono">
                              match {Math.round(mem.relevance_score * 100)}%
                            </span>
                          </>
                        )}
                      </div>
                    </>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
