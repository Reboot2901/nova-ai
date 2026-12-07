import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  Activity,
  AlertTriangle,
  AppWindow,
  Battery,
  Cpu,
  FolderOpen,
  HardDrive,
  Network,
  Power,
  RefreshCw,
  Search,
  ShieldCheck,
  Wrench,
} from 'lucide-react';
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { novaApi } from '../services/api';
import { formatBytes } from '../utils/navigation';

interface TelemetrySample {
  time: string;
  cpu: number;
  ram: number;
}

interface SystemStatusPayload {
  connected: boolean;
  disconnected_by_user: boolean;
  companion_url: string;
  telemetry: {
    captured_at: string;
    os: {
      system: string;
      release: string;
      hostname: string;
      cpu_cores_logical: number;
      cpu_cores_physical: number;
    };
    uptime_seconds: number;
    cpu: { percent: number; per_core: number[]; temperature_c: number | null };
    memory: { total_gb: number; used_gb: number; available_gb: number; percent: number };
    disks: Array<{
      device: string;
      mountpoint: string;
      total_gb: number;
      used_gb: number;
      free_gb: number;
      percent: number;
    }>;
    battery: { percent: number; power_plugged: boolean; secs_left: number | null } | null;
    network: { bytes_sent_mb: number; bytes_recv_mb: number };
    gpu: {
      name: string;
      utilization_percent: number;
      memory_used_mb: number;
      memory_total_mb: number;
      temperature_c: number;
    } | null;
    top_processes: Array<{ pid: number; name: string; memory_percent: number; status: string }>;
  } | null;
  allowlisted_apps: Array<{ id: string; label: string; description: string }>;
  approved_roots: string[];
}

interface SystemMonitorPageProps {
  onActivityChanged: () => Promise<void>;
}

function formatUptime(sec: number): string {
  const days = Math.floor(sec / 86400);
  const hrs = Math.floor((sec % 86400) / 3600);
  const mins = Math.floor((sec % 3600) / 60);
  return days > 0 ? `${days}d ${hrs}h ${mins}m` : `${hrs}h ${mins}m`;
}

export function SystemMonitorPage({ onActivityChanged }: SystemMonitorPageProps) {
  const [status, setStatus] = useState<SystemStatusPayload | null>(null);
  const [history, setHistory] = useState<TelemetrySample[]>([]);
  const [refreshMs, setRefreshMs] = useState<number>(5000);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [selectedRoot, setSelectedRoot] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<
    Array<{ name: string; path: string; is_dir: boolean; size_bytes: number }>
  >([]);
  const [duplicates, setDuplicates] = useState<
    Array<{ sha256: string; size_bytes: number; files: string[] }>
  >([]);
  const [diagFindings, setDiagFindings] = useState<
    Array<{ severity: string; category: string; summary: string; recommendation: string }>
  >([]);

  const fetchStatus = useCallback(async () => {
    try {
      const data = (await novaApi.getSystemStatus()) as SystemStatusPayload;
      setStatus(data);
      setError(null);
      if (data.approved_roots.length > 0) {
        setSelectedRoot((prev) => prev || data.approved_roots[0]);
      }
      if (data.connected && data.telemetry) {
        const label = new Date(data.telemetry.captured_at).toLocaleTimeString(undefined, {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        });
        setHistory((prev) => [
          ...prev.slice(-19),
          { time: label, cpu: data.telemetry!.cpu.percent, ram: data.telemetry!.memory.percent },
        ]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach system telemetry endpoint.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchStatus();
  }, [fetchStatus]);

  useEffect(() => {
    if (refreshMs <= 0) return;
    const id = window.setInterval(() => void fetchStatus(), refreshMs);
    return () => window.clearInterval(id);
  }, [refreshMs, fetchStatus]);

  const handleToggleConnection = async () => {
    setNotice(null);
    setError(null);
    try {
      if (status?.disconnected_by_user) {
        await novaApi.connectCompanion();
        setNotice('Reconnected NOVA Desktop Companion.');
      } else {
        await novaApi.disconnectCompanion();
        setNotice('Disconnected NOVA Desktop Companion.');
      }
      await Promise.all([fetchStatus(), onActivityChanged()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update companion state.');
    }
  };

  const handleLaunchApp = async (appId: string, label: string) => {
    setError(null);
    setNotice(null);
    try {
      await novaApi.launchSystemApp(appId);
      setNotice(`Launched allowlisted application: ${label}`);
      await onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Unable to launch ${label}.`);
    }
  };

  const handleFileSearch = async (e: FormEvent) => {
    e.preventDefault();
    if (searchQuery.trim().length < 2) return;
    setError(null);
    try {
      const res = await novaApi.searchSystemFiles(searchQuery.trim(), selectedRoot || undefined);
      setSearchResults(res.matches || []);
      await onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'File search failed.');
    }
  };

  const handleDetectDuplicates = async () => {
    if (!selectedRoot) return;
    setError(null);
    try {
      const res = await novaApi.detectSystemDuplicates(selectedRoot);
      setDuplicates(res.duplicate_groups || []);
      setNotice(`Scanned ${res.scanned_files} files in approved directory.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Duplicate scan failed.');
    }
  };

  const handleDiagnostics = async () => {
    setError(null);
    try {
      const res = await novaApi.runSystemDiagnostics();
      setDiagFindings(res.findings || []);
      await onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Diagnostics failed.');
    }
  };

  const t = status?.telemetry;

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
            <Cpu className="w-6 h-6 text-[#00D9FF]" />
            NOVA System Monitor
          </h1>
          <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
            Live Windows 11 hardware telemetry, allowlisted app launching, and sandboxed file
            intelligence over loopback ({status?.companion_url || '127.0.0.1:8765'}).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Telemetry refresh interval"
            value={refreshMs}
            onChange={(e) => setRefreshMs(Number(e.target.value))}
            className="rounded-xl bg-[#0D1525] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
          >
            <option value={2000}>Refresh: 2s</option>
            <option value={5000}>Refresh: 5s</option>
            <option value={10000}>Refresh: 10s</option>
            <option value={0}>Refresh: Manual</option>
          </select>

          <button
            type="button"
            onClick={() => void fetchStatus()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-[#111C2E] hover:bg-slate-800 border border-slate-700 text-xs text-[#E6F1FF] cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>

          <button
            type="button"
            onClick={() => void handleToggleConnection()}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border text-xs font-semibold cursor-pointer ${
              status?.disconnected_by_user
                ? 'bg-[#22C55E]/15 text-[#4ADE80] border-[#22C55E]/40'
                : 'bg-[#EF4444]/15 text-[#FCA5A5] border-[#EF4444]/40'
            }`}
          >
            <Power className="w-3.5 h-3.5" />
            {status?.disconnected_by_user ? 'Reconnect Companion' : 'Disconnect Companion'}
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3.5 text-xs text-[#FCA5A5]">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/35 p-3 text-xs text-[#86EFAC]">
          {notice}
        </div>
      )}

      {loading ? (
        <div className="nova-glass rounded-2xl p-10 text-center text-xs text-[#94A3B8]">
          Probing loopback Windows Desktop Companion...
        </div>
      ) : !status?.connected || !t ? (
        <section className="nova-glass rounded-2xl p-6 sm:p-8 space-y-3">
          <div className="flex items-center gap-2 text-[#F59E0B] font-semibold text-sm">
            <AlertTriangle className="w-5 h-5" />
            {status?.disconnected_by_user
              ? 'Desktop Companion Disconnected by User'
              : 'Windows Desktop Companion Offline'}
          </div>
          <p className="text-xs sm:text-sm text-[#94A3B8] leading-relaxed">
            NOVA never fabricates hardware telemetry. Start the loopback companion locally via{' '}
            <code className="text-[#67E8F9]">powershell -ExecutionPolicy Bypass -File .\scripts\start-companion.ps1</code>{' '}
            (or click Reconnect Companion if disconnected).
          </p>
        </section>
      ) : (
        <>
          {/* Real Hardware Metric Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <div className="nova-glass rounded-2xl p-4 space-y-1.5">
              <div className="flex items-center justify-between text-xs text-[#94A3B8]">
                <span className="flex items-center gap-1.5"><Cpu className="w-4 h-4 text-[#00D9FF]" />CPU Utilisation</span>
                <span className="font-mono text-[#67E8F9]">{t.os.cpu_cores_logical} threads</span>
              </div>
              <div className="text-2xl font-bold text-[#E6F1FF]">{t.cpu.percent}%</div>
              <div className="text-[11px] text-[#94A3B8]">
                Temp: {t.cpu.temperature_c !== null ? `${t.cpu.temperature_c}°C` : 'Sensor not exposed'}
              </div>
            </div>

            <div className="nova-glass rounded-2xl p-4 space-y-1.5">
              <div className="flex items-center justify-between text-xs text-[#94A3B8]">
                <span className="flex items-center gap-1.5"><Activity className="w-4 h-4 text-[#38BDF8]" />RAM Utilisation</span>
                <span className="font-mono text-[#67E8F9]">{t.memory.total_gb} GB</span>
              </div>
              <div className="text-2xl font-bold text-[#E6F1FF]">{t.memory.percent}%</div>
              <div className="text-[11px] text-[#94A3B8]">
                {t.memory.used_gb} GB used · {t.memory.available_gb} GB free
              </div>
            </div>

            <div className="nova-glass rounded-2xl p-4 space-y-1.5">
              <div className="flex items-center justify-between text-xs text-[#94A3B8]">
                <span className="flex items-center gap-1.5"><Battery className="w-4 h-4 text-[#22C55E]" />Battery &amp; Power</span>
                <span className="font-mono text-[#67E8F9]">Up {formatUptime(t.uptime_seconds)}</span>
              </div>
              <div className="text-2xl font-bold text-[#E6F1FF]">
                {t.battery ? `${t.battery.percent}%` : 'AC / Desktop'}
              </div>
              <div className="text-[11px] text-[#94A3B8]">
                {t.battery ? (t.battery.power_plugged ? 'Plugged in' : 'On battery') : `${t.os.system} ${t.os.release}`}
              </div>
            </div>

            <div className="nova-glass rounded-2xl p-4 space-y-1.5">
              <div className="flex items-center justify-between text-xs text-[#94A3B8]">
                <span className="flex items-center gap-1.5"><Network className="w-4 h-4 text-[#67E8F9]" />Network &amp; GPU</span>
              </div>
              <div className="text-sm font-semibold text-[#E6F1FF]">
                ↑ {t.network.bytes_sent_mb} MB · ↓ {t.network.bytes_recv_mb} MB
              </div>
              <div className="text-[11px] text-[#94A3B8] truncate">
                {t.gpu
                  ? `${t.gpu.name} (${t.gpu.utilization_percent}% · ${t.gpu.temperature_c}°C)`
                  : 'Dedicated NVIDIA GPU telemetry unavailable'}
              </div>
            </div>
          </div>

          {/* Live Telemetry Chart + Allowlisted Apps */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <section className="lg:col-span-7 nova-glass rounded-2xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[#E6F1FF]">Live CPU &amp; RAM Telemetry</h2>
                <span className="text-[11px] font-mono text-[#94A3B8]">{t.os.hostname}</span>
              </div>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={history} margin={{ top: 8, right: 8, left: -24, bottom: 0 }}>
                    <XAxis dataKey="time" stroke="#94A3B8" fontSize={10} tickLine={false} />
                    <YAxis domain={[0, 100]} stroke="#94A3B8" fontSize={10} tickLine={false} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#0D1525',
                        borderColor: 'rgba(0, 217, 255, 0.3)',
                        borderRadius: '10px',
                        fontSize: '12px',
                      }}
                    />
                    <Area type="monotone" dataKey="cpu" name="CPU %" stroke="#00D9FF" fill="#00D9FF" fillOpacity={0.18} />
                    <Area type="monotone" dataKey="ram" name="RAM %" stroke="#38BDF8" fill="#38BDF8" fillOpacity={0.14} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>

              {/* Disks */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2">
                {t.disks.map((d) => (
                  <div key={d.mountpoint} className="rounded-xl bg-[#070B14]/70 border border-slate-800 p-3">
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="flex items-center gap-1.5 text-[#E6F1FF] font-mono">
                        <HardDrive className="w-3.5 h-3.5 text-[#38BDF8]" />
                        {d.mountpoint}
                      </span>
                      <span className="text-[#94A3B8]">{d.percent}%</span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden">
                      <div
                        className={`h-full ${d.percent > 88 ? 'bg-[#EF4444]' : 'bg-[#00D9FF]'}`}
                        style={{ width: `${Math.min(100, d.percent)}%` }}
                      />
                    </div>
                    <div className="text-[10px] text-[#94A3B8] mt-1">
                      {d.used_gb} GB / {d.total_gb} GB ({d.free_gb} GB free)
                    </div>
                  </div>
                ))}
              </div>
            </section>

            {/* Allowlisted App Launcher + Safe Diagnostics */}
            <section className="lg:col-span-5 nova-glass rounded-2xl p-5 space-y-4">
              <div>
                <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2 mb-3">
                  <AppWindow className="w-4 h-4 text-[#00D9FF]" />
                  Allowlisted Applications
                </h2>
                <div className="grid grid-cols-2 gap-2">
                  {status.allowlisted_apps.map((app) => (
                    <button
                      key={app.id}
                      type="button"
                      onClick={() => void handleLaunchApp(app.id, app.label)}
                      className="text-left rounded-xl bg-[#070B14]/75 hover:bg-[#111C2E] border border-slate-800 hover:border-[#00D9FF]/40 p-2.5 transition-colors cursor-pointer"
                    >
                      <div className="text-xs font-medium text-[#E6F1FF] truncate">{app.label}</div>
                      <div className="text-[10px] text-[#94A3B8] truncate">{app.description}</div>
                    </button>
                  ))}
                </div>
              </div>

              <div className="pt-3 border-t border-slate-800 space-y-2.5">
                <div className="flex items-center justify-between">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-[#67E8F9] flex items-center gap-1.5">
                    <Wrench className="w-3.5 h-3.5" />
                    Safe Diagnostics
                  </h3>
                  <button
                    type="button"
                    onClick={() => void handleDiagnostics()}
                    className="px-3 py-1 rounded-lg bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-medium cursor-pointer"
                  >
                    Run Check
                  </button>
                </div>
                {diagFindings.length > 0 && (
                  <div className="space-y-2">
                    {diagFindings.map((f, i) => (
                      <div key={i} className="rounded-lg bg-[#070B14]/80 border border-slate-800 p-2.5 text-xs">
                        <div className="font-semibold text-[#E6F1FF]">{f.category}: {f.summary}</div>
                        <div className="text-[11px] text-[#94A3B8] mt-0.5">{f.recommendation}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </div>

          {/* Sandboxed File Intelligence + Top Processes */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <section className="lg:col-span-7 nova-glass rounded-2xl p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
                  <FolderOpen className="w-4 h-4 text-[#00D9FF]" />
                  Sandboxed File Intelligence
                </h2>
                <span className="inline-flex items-center gap-1 text-[10px] text-[#4ADE80] font-mono">
                  <ShieldCheck className="w-3.5 h-3.5" />
                  Approved Directories Only
                </span>
              </div>

              <div className="flex flex-col sm:flex-row gap-2">
                <select
                  aria-label="Approved directory"
                  value={selectedRoot}
                  onChange={(e) => setSelectedRoot(e.target.value)}
                  className="rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF] max-w-full sm:max-w-[260px]"
                >
                  {status.approved_roots.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
                <form onSubmit={handleFileSearch} className="flex-1 flex gap-2 min-w-0">
                  <div className="relative flex-1 min-w-0">
                    <Search className="w-3.5 h-3.5 text-[#94A3B8] absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      placeholder="Locate files by name..."
                      className="w-full rounded-xl bg-[#070B14] border border-slate-700 pl-8 pr-3 py-2 text-xs text-[#E6F1FF]"
                    />
                  </div>
                  <button
                    type="submit"
                    className="px-3 py-2 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer shrink-0"
                  >
                    Search
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDetectDuplicates()}
                    className="px-3 py-2 rounded-xl bg-[#111C2E] border border-slate-700 text-[#E6F1FF] text-xs cursor-pointer shrink-0"
                  >
                    Duplicates
                  </button>
                </form>
              </div>

              {searchResults.length > 0 && (
                <div className="max-h-48 overflow-y-auto divide-y divide-slate-800/80 rounded-xl bg-[#070B14]/70 border border-slate-800">
                  {searchResults.slice(0, 20).map((m) => (
                    <div key={m.path} className="px-3 py-2 flex items-center justify-between gap-2 text-xs">
                      <div className="min-w-0">
                        <div className="text-[#E6F1FF] truncate">{m.name}</div>
                        <div className="text-[10px] text-[#94A3B8] truncate">{m.path}</div>
                      </div>
                      <span className="text-[10px] font-mono text-[#94A3B8] shrink-0">
                        {m.is_dir ? 'DIR' : formatBytes(m.size_bytes)}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {duplicates.length > 0 && (
                <div className="rounded-xl bg-[#F59E0B]/10 border border-[#F59E0B]/30 p-3 space-y-1.5 text-xs">
                  <div className="font-semibold text-[#FDE68A]">
                    Detected {duplicates.length} duplicate file groups (read-only report)
                  </div>
                  {duplicates.slice(0, 5).map((g) => (
                    <div key={g.sha256} className="text-[11px] text-[#E6F1FF]/85 truncate">
                      [{formatBytes(g.size_bytes)}] {g.files.join(' · ')}
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Top Processes */}
            <section className="lg:col-span-5 nova-glass rounded-2xl p-5 space-y-3">
              <h2 className="text-sm font-semibold text-[#E6F1FF]">Top Processes by RAM</h2>
              <div className="max-h-60 overflow-y-auto divide-y divide-slate-800/70">
                {t.top_processes.map((proc) => (
                  <div key={proc.pid} className="py-2 flex items-center justify-between gap-2 text-xs">
                    <div className="min-w-0">
                      <span className="text-[#E6F1FF] font-medium truncate block">{proc.name}</span>
                      <span className="text-[10px] font-mono text-[#94A3B8]">PID {proc.pid}</span>
                    </div>
                    <span className="font-mono text-[#67E8F9] shrink-0">{proc.memory_percent}%</span>
                  </div>
                ))}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
