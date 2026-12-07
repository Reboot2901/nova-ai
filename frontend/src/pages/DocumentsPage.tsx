import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from 'react';
import { AlertTriangle, FileText, Search, ShieldCheck, Trash2, Upload } from 'lucide-react';
import { novaApi } from '../services/api';
import { formatBytes } from '../utils/navigation';

interface DocItem {
  id: string;
  filename: string;
  ext: string;
  size_bytes: number;
  chunk_count: number;
  injection_flagged: boolean;
  external_ai_consented: boolean;
  summary: string;
  created_at: string;
}

interface CitationItem {
  chunk_id: string;
  filename: string;
  section_ref: string;
  content: string;
  score: number;
  injection_flagged: boolean;
}

export function DocumentsPage() {
  const [docs, setDocs] = useState<DocItem[]>([]);
  const [consentExternal, setConsentExternal] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [question, setQuestion] = useState('');
  const [selectedDocId, setSelectedDocId] = useState('');
  const [citations, setCitations] = useState<CitationItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    const res = await novaApi.listDocuments();
    setDocs(res.items);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      await novaApi.uploadDocument(file, consentExternal);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Document upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleQuery = async (e: FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setError(null);
    try {
      const res = await novaApi.queryDocuments(question.trim(), selectedDocId || undefined);
      setCitations(res.citations);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Document query failed.');
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <FileText className="w-6 h-6 text-[#00D9FF]" />
          NOVA Docs — Document Intelligence &amp; Secure RAG
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Upload PDF, DOCX, XLSX, CSV, TXT, or Markdown files for page-referenced chunking,
          injection detection, and source-attributed retrieval.
        </p>
      </div>

      {error && (
        <div role="alert" className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3 text-xs text-[#FCA5A5]">
          {error}
        </div>
      )}

      {/* Upload & Confidentiality Consent */}
      <section className="nova-glass rounded-2xl p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <label className="flex items-start gap-2.5 text-xs text-[#94A3B8] cursor-pointer max-w-xl">
          <input
            type="checkbox"
            checked={consentExternal}
            onChange={(e) => setConsentExternal(e.target.checked)}
            className="accent-[#00D9FF] mt-0.5"
          />
          <span>
            Allow sending excerpts of this document to external AI providers (uncheck to keep
            indexing &amp; retrieval strictly local).
          </span>
        </label>

        <label className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-[#00D9FF] hover:bg-[#38BDF8] text-[#070B14] font-semibold text-xs cursor-pointer shrink-0">
          <Upload className="w-4 h-4" />
          {uploading ? 'Indexing...' : 'Upload Document'}
          <input
            type="file"
            onChange={(e) => void handleUpload(e)}
            accept=".pdf,.docx,.xlsx,.csv,.txt,.md"
            className="hidden"
          />
        </label>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Indexed Docs */}
        <section className="lg:col-span-5 nova-glass rounded-2xl p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#E6F1FF]">Indexed Documents ({docs.length})</h2>
          {docs.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-6 text-center">No documents indexed yet.</p>
          ) : (
            <div className="space-y-2.5">
              {docs.map((d) => (
                <div key={d.id} className="rounded-xl bg-[#070B14]/75 border border-slate-800 p-3 space-y-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-[#E6F1FF] truncate">{d.filename}</div>
                      <div className="text-[10px] text-[#94A3B8]">
                        {formatBytes(d.size_bytes)} · {d.chunk_count} chunks
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void novaApi.deleteDocument(d.id).then(load)}
                      aria-label={`Delete ${d.filename}`}
                      className="text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {d.injection_flagged && (
                    <div className="text-[10px] text-[#FBBF24] flex items-center gap-1">
                      <AlertTriangle className="w-3 h-3" />
                      Prompt-injection pattern isolated as untrusted text
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Grounded RAG Query */}
        <section className="lg:col-span-7 nova-glass rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#E6F1FF]">Source-Attributed RAG Retrieval</h2>
            <span className="inline-flex items-center gap-1 text-[10px] text-[#4ADE80] font-mono">
              <ShieldCheck className="w-3.5 h-3.5" />
              Untrusted Isolation Active
            </span>
          </div>

          <form onSubmit={handleQuery} className="flex flex-col sm:flex-row gap-2">
            <select
              aria-label="Filter document"
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
            >
              <option value="">All documents</option>
              {docs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.filename}
                </option>
              ))}
            </select>
            <div className="relative flex-1 min-w-0">
              <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a question across your indexed documents..."
                className="w-full rounded-xl bg-[#070B14] border border-slate-700 pl-8 pr-3 py-2 text-xs text-[#E6F1FF]"
              />
            </div>
            <button
              type="submit"
              className="px-4 py-2 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer shrink-0"
            >
              Retrieve
            </button>
          </form>

          {citations.length > 0 && (
            <div className="space-y-2.5">
              {citations.map((c) => (
                <div key={c.chunk_id} className="rounded-xl bg-[#070B14]/80 border border-slate-800 p-3.5 space-y-1.5">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-mono text-[#67E8F9]">
                      {c.filename} &middot; {c.section_ref}
                    </span>
                    <span className="text-[#22C55E] font-mono">score {(c.score * 100).toFixed(0)}%</span>
                  </div>
                  <p className="text-xs text-[#E6F1FF]/90 leading-relaxed">{c.content}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
