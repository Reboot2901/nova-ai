import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Check, Flame, GraduationCap, HeartPulse, Plus, Search, Trash2 } from 'lucide-react';
import { novaApi } from '../services/api';

export function ResearchPage({ onAskNova }: { onAskNova: (prompt: string) => void }) {
  const [topic, setTopic] = useState('');
  const [result, setResult] = useState<{
    provider_status: { external_search_configured: boolean; provider: string; note: string };
    evidence_separation: { retrieved_evidence: string; analysis_guidance: string };
  } | null>(null);

  const handleSearch = async (e: FormEvent) => {
    e.preventDefault();
    if (!topic.trim()) return;
    setResult(await novaApi.runResearch(topic.trim()));
  };

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <Search className="w-6 h-6 text-[#00D9FF]" />
          NOVA Research — Evidence-Based Analysis
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Separates retrieved web evidence from AI analysis and never fabricates citations or links.
        </p>
      </div>

      <form onSubmit={handleSearch} className="nova-glass rounded-2xl p-5 flex flex-col sm:flex-row gap-2.5">
        <input
          type="text"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="Enter a research topic to verify source provider & structure report..."
          className="flex-1 rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2.5 text-sm text-[#E6F1FF]"
        />
        <button
          type="submit"
          className="px-5 py-2.5 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs sm:text-sm cursor-pointer shrink-0"
        >
          Research
        </button>
      </form>

      {result && (
        <section className="nova-glass rounded-2xl p-5 space-y-3 text-xs">
          <div className="font-mono text-[#67E8F9]">
            External Search Provider: {result.provider_status.provider}
          </div>
          <p className="text-[#E6F1FF]">{result.evidence_separation.retrieved_evidence}</p>
          <p className="text-[#94A3B8]">{result.evidence_separation.analysis_guidance}</p>
          <button
            type="button"
            onClick={() =>
              onAskNova(
                `Provide a structured conceptual analysis on "${topic}" clearly distinguishing known principles from areas needing live web verification.`,
              )
            }
            className="px-4 py-2 rounded-xl bg-[#00D9FF]/15 text-[#67E8F9] border border-[#00D9FF]/35 font-semibold cursor-pointer"
          >
            Open Conceptual Analysis in AI Chat
          </button>
        </section>
      )}
    </div>
  );
}

export function LearningPage() {
  const [tracks, setTracks] = useState<Array<{ id: string; name: string; modules: string[] }>>([]);
  const [cards, setCards] = useState<
    Array<{ id: string; track_id: string; front: string; back: string; mastery_level: number; review_count: number }>
  >([]);
  const [trackId, setTrackId] = useState('security_plus');
  const [front, setFront] = useState('');
  const [back, setBack] = useState('');
  const [flippedId, setFlippedId] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await novaApi.getScholarTracks();
    setTracks(res.tracks);
    setCards(res.flashcards);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAddCard = async (e: FormEvent) => {
    e.preventDefault();
    if (!front.trim() || !back.trim()) return;
    await novaApi.createFlashcard({ track_id: trackId, front: front.trim(), back: back.trim() });
    setFront('');
    setBack('');
    await load();
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <GraduationCap className="w-6 h-6 text-[#00D9FF]" />
          NOVA Scholar — Certification &amp; Study Coach
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Structured learning tracks (CEH, Security+, GRC, Python, AI, Cybersecurity Fundamentals)
          and spaced-repetition flashcards.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {tracks.map((tr) => (
          <div key={tr.id} className="nova-glass rounded-2xl p-4 space-y-2">
            <div className="text-sm font-semibold text-[#E6F1FF]">{tr.name}</div>
            <div className="flex flex-wrap gap-1.5">
              {tr.modules.map((m) => (
                <span key={m} className="text-[10px] px-2 py-0.5 rounded bg-[#070B14] border border-slate-800 text-[#94A3B8]">
                  {m}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <form onSubmit={handleAddCard} className="lg:col-span-5 nova-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider">Create Flashcard</h2>
          <select
            value={trackId}
            onChange={(e) => setTrackId(e.target.value)}
            className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
          >
            {tracks.map((t) => (
              <option key={t.id} value={t.id}>{t.name}</option>
            ))}
          </select>
          <input
            type="text"
            required
            value={front}
            onChange={(e) => setFront(e.target.value)}
            placeholder="Question / Front..."
            className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
          />
          <textarea
            rows={3}
            required
            value={back}
            onChange={(e) => setBack(e.target.value)}
            placeholder="Answer / Explanation..."
            className="w-full rounded-xl bg-[#070B14] border border-slate-700 p-2.5 text-xs text-[#E6F1FF]"
          />
          <button
            type="submit"
            className="w-full py-2 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer"
          >
            Add Flashcard
          </button>
        </form>

        <section className="lg:col-span-7 nova-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#E6F1FF]">Spaced-Repetition Deck ({cards.length})</h2>
          {cards.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-6 text-center">No flashcards yet.</p>
          ) : (
            <div className="space-y-2.5">
              {cards.map((c) => {
                const flipped = flippedId === c.id;
                return (
                  <div key={c.id} className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-3.5 space-y-2">
                    <div className="flex items-center justify-between text-[10px] font-mono text-[#67E8F9]">
                      <span>{c.track_id}</span>
                      <span>Mastery {c.mastery_level}/5 · Reviews {c.review_count}</span>
                    </div>
                    <p className="text-xs font-medium text-[#E6F1FF]">{c.front}</p>
                    {flipped && <p className="text-xs text-[#86EFAC] pt-1 border-t border-slate-800">{c.back}</p>}
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => setFlippedId(flipped ? null : c.id)}
                        className="text-xs px-2.5 py-1 rounded-lg bg-slate-800 text-[#E6F1FF] cursor-pointer"
                      >
                        {flipped ? 'Hide Answer' : 'Reveal Answer'}
                      </button>
                      <button
                        type="button"
                        onClick={() => void novaApi.reviewFlashcard(c.id, true).then(load)}
                        className="text-xs px-2.5 py-1 rounded-lg bg-[#22C55E]/15 text-[#4ADE80] cursor-pointer"
                      >
                        Got It
                      </button>
                      <button
                        type="button"
                        onClick={() => void novaApi.reviewFlashcard(c.id, false).then(load)}
                        className="text-xs px-2.5 py-1 rounded-lg bg-[#F59E0B]/15 text-[#FDE68A] cursor-pointer"
                      >
                        Review Again
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

export function LifestylePage() {
  const [habits, setHabits] = useState<
    Array<{ id: string; name: string; category: string; frequency: string; streak: number; last_completed_date: string | null }>
  >([]);
  const [disclaimer, setDisclaimer] = useState('');
  const [name, setName] = useState('');
  const [category, setCategory] = useState('fitness');

  const load = useCallback(async () => {
    const res = await novaApi.listHabits();
    setHabits(res.items);
    setDisclaimer(res.disclaimer);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    await novaApi.createHabit({ name: name.trim(), category, frequency: 'daily' });
    setName('');
    await load();
  };

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <HeartPulse className="w-6 h-6 text-[#00D9FF]" />
          NOVA Life — Habits &amp; Personal Routines
        </h1>
        <p className="text-xs text-[#94A3B8] mt-1">{disclaimer}</p>
      </div>

      <form onSubmit={handleAdd} className="nova-glass rounded-2xl p-4 flex flex-col sm:flex-row gap-2.5">
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Add a daily habit (e.g., 30-min mobility workout, hydrate 2L)..."
          className="flex-1 rounded-xl bg-[#070B14] border border-slate-700 px-3.5 py-2 text-sm text-[#E6F1FF]"
        />
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
        >
          <option value="fitness">Fitness</option>
          <option value="nutrition">Nutrition</option>
          <option value="focus">Focus</option>
          <option value="wellness">Wellness</option>
        </select>
        <button
          type="submit"
          className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer shrink-0"
        >
          <Plus className="w-4 h-4" />
          Add Habit
        </button>
      </form>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {habits.map((h) => (
          <div key={h.id} className="nova-glass rounded-2xl p-4 flex items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="text-sm font-semibold text-[#E6F1FF] truncate">{h.name}</div>
              <div className="text-[11px] text-[#94A3B8] flex items-center gap-2 mt-0.5">
                <span className="capitalize">{h.category}</span>
                <span className="inline-flex items-center gap-1 text-[#F59E0B] font-mono">
                  <Flame className="w-3.5 h-3.5" />
                  {h.streak} streak
                </span>
              </div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={() => void novaApi.checkInHabit(h.id).then(load)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-[#22C55E]/15 text-[#4ADE80] border border-[#22C55E]/35 text-xs font-medium cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" />
                Check In
              </button>
              <button
                type="button"
                onClick={() => void novaApi.deleteHabit(h.id).then(load)}
                aria-label={`Delete ${h.name}`}
                className="p-1.5 text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
