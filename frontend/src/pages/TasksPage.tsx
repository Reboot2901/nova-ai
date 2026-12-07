import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Bell, CheckSquare, Plus, Search, Sparkles, Trash2 } from 'lucide-react';
import { novaApi } from '../services/api';

interface TaskItem {
  id: string;
  title: string;
  description: string;
  priority: 'low' | 'medium' | 'high' | 'critical';
  category: string;
  due_at: string | null;
  recurrence: string;
  completed: boolean;
  is_overdue: boolean;
}

interface ReminderItem {
  id: string;
  title: string;
  remind_at: string;
  timezone: string;
  status: string;
}

export function TasksPage({ timezone }: { timezone: string }) {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [reminders, setReminders] = useState<ReminderItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'overdue' | 'completed'>('all');
  const [search, setSearch] = useState('');
  const [nlInput, setNlInput] = useState('');
  const [remTitle, setRemTitle] = useState('');
  const [remAt, setRemAt] = useState('');

  const load = useCallback(async () => {
    const [tRes, rRes] = await Promise.all([
      novaApi.listTasks(search || undefined, statusFilter === 'all' ? undefined : statusFilter),
      novaApi.listReminders(),
    ]);
    setTasks(tRes.items);
    setReminders(rRes.items);
  }, [search, statusFilter]);

  useEffect(() => {
    const id = window.setTimeout(() => void load(), 150);
    return () => window.clearTimeout(id);
  }, [load]);

  const handleQuickCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!nlInput.trim()) return;
    await novaApi.parseAndCreateTask(nlInput.trim());
    setNlInput('');
    await load();
  };

  const handleToggleComplete = async (task: TaskItem) => {
    await novaApi.updateTask(task.id, { completed: !task.completed });
    await load();
  };

  const handleDeleteTask = async (id: string) => {
    await novaApi.deleteTask(id);
    await load();
  };

  const handleCreateReminder = async (e: FormEvent) => {
    e.preventDefault();
    if (!remTitle.trim() || !remAt) return;
    await novaApi.createReminder({
      title: remTitle.trim(),
      remind_at: new Date(remAt).toISOString(),
      timezone,
    });
    setRemTitle('');
    setRemAt('');
    await load();
  };

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <CheckSquare className="w-6 h-6 text-[#00D9FF]" />
          Tasks &amp; Reminders
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Natural-language task creation, overdue tracking, and timezone-aware reminders ({timezone}).
        </p>
      </div>

      {/* Natural Language Quick Add */}
      <form onSubmit={handleQuickCreate} className="nova-glass rounded-2xl p-4 flex flex-col sm:flex-row gap-2.5">
        <div className="relative flex-1 min-w-0">
          <Sparkles className="w-4 h-4 text-[#00D9FF] absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={nlInput}
            onChange={(e) => setNlInput(e.target.value)}
            placeholder='Try: "Finish Security+ chapter tomorrow urgent #study"'
            aria-label="Natural language task input"
            className="w-full rounded-xl bg-[#070B14] border border-[#00D9FF]/25 focus:border-[#00D9FF] pl-10 pr-3 py-2.5 text-sm text-[#E6F1FF]"
          />
        </div>
        <button
          type="submit"
          disabled={!nlInput.trim()}
          className="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] disabled:opacity-45 text-[#070B14] font-semibold text-xs sm:text-sm cursor-pointer shrink-0"
        >
          <Plus className="w-4 h-4" />
          Add Task
        </button>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Tasks List */}
        <section className="lg:col-span-8 nova-glass rounded-2xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="relative flex-1 min-w-[180px]">
              <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search tasks..."
                className="w-full rounded-lg bg-[#070B14] border border-slate-800 pl-8 pr-3 py-1.5 text-xs text-[#E6F1FF]"
              />
            </div>
            <div className="inline-flex rounded-lg bg-[#070B14] border border-slate-800 p-0.5">
              {(['all', 'active', 'overdue', 'completed'] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setStatusFilter(tab)}
                  className={`px-2.5 py-1 rounded-md text-xs capitalize cursor-pointer ${
                    statusFilter === tab ? 'bg-[#00D9FF]/15 text-[#67E8F9]' : 'text-[#94A3B8]'
                  }`}
                >
                  {tab}
                </button>
              ))}
            </div>
          </div>

          {tasks.length === 0 ? (
            <p className="text-xs text-[#94A3B8] text-center py-8">No tasks match this view.</p>
          ) : (
            <ul className="space-y-2">
              {tasks.map((task) => (
                <li
                  key={task.id}
                  className="rounded-xl bg-[#070B14]/75 border border-slate-800 px-3.5 py-3 flex items-center justify-between gap-3"
                >
                  <label className="flex items-start gap-3 min-w-0 cursor-pointer flex-1">
                    <input
                      type="checkbox"
                      checked={task.completed}
                      onChange={() => void handleToggleComplete(task)}
                      className="accent-[#00D9FF] mt-0.5"
                    />
                    <div className="min-w-0">
                      <div
                        className={`text-sm ${
                          task.completed ? 'line-through text-[#94A3B8]' : 'text-[#E6F1FF]'
                        }`}
                      >
                        {task.title}
                      </div>
                      <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#94A3B8] mt-0.5">
                        <span className="uppercase font-mono text-[10px] text-[#67E8F9]">
                          {task.priority}
                        </span>
                        <span>#{task.category}</span>
                        {task.due_at && (
                          <span className={task.is_overdue ? 'text-[#EF4444]' : ''}>
                            Due {new Date(task.due_at).toLocaleDateString()}
                          </span>
                        )}
                      </div>
                    </div>
                  </label>
                  <button
                    type="button"
                    onClick={() => void handleDeleteTask(task.id)}
                    aria-label={`Delete ${task.title}`}
                    className="p-1.5 text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        {/* Reminders */}
        <section className="lg:col-span-4 nova-glass rounded-2xl p-5 space-y-4">
          <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
            <Bell className="w-4 h-4 text-[#F59E0B]" />
            Reminders
          </h2>
          <form onSubmit={handleCreateReminder} className="space-y-2.5">
            <input
              type="text"
              value={remTitle}
              onChange={(e) => setRemTitle(e.target.value)}
              placeholder="Reminder title..."
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
            />
            <input
              type="datetime-local"
              value={remAt}
              onChange={(e) => setRemAt(e.target.value)}
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
            />
            <button
              type="submit"
              disabled={!remTitle.trim() || !remAt}
              className="w-full py-2 rounded-xl bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-semibold cursor-pointer disabled:opacity-45"
            >
              Schedule Reminder
            </button>
          </form>

          <ul className="space-y-2">
            {reminders.map((r) => (
              <li
                key={r.id}
                className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-3 flex items-center justify-between gap-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="text-[#E6F1FF] truncate">{r.title}</div>
                  <div className="text-[10px] text-[#94A3B8]">
                    {new Date(r.remind_at).toLocaleString()}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => void novaApi.deleteReminder(r.id).then(load)}
                  aria-label="Delete reminder"
                  className="text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
