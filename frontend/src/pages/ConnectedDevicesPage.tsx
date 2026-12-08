import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  CheckCircle2,
  Laptop,
  QrCode,
  RefreshCw,
  ShieldAlert,
  ShieldOff,
  Smartphone,
  Wifi,
} from 'lucide-react';
import { novaApi } from '../services/api';
import { StatusBadge } from '../components/common/StatusBadge';
import { formatRelativeTime } from '../utils/navigation';

interface DeviceRecord {
  id: string;
  name: string;
  device_type: string;
  permissions: string[];
  status: string;
  last_active_at: string;
  created_at: string;
  revoked_at: string | null;
}

export function ConnectedDevicesPage({ onActivityChanged }: { onActivityChanged: () => void }) {
  const [devices, setDevices] = useState<DeviceRecord[]>([]);
  const [statusData, setStatusData] = useState<{
    desktop_companion: { status: string; disconnected_by_user: boolean; note: string };
    emergency_stop_active: boolean;
    paired_devices_active: number;
  } | null>(null);
  const [syncData, setSyncData] = useState<{
    sync_ready: boolean;
    active_devices: number;
    synced_events_count: number;
    last_synced_at: string | null;
    conflict_count: number;
    note: string;
  } | null>(null);

  const [deviceName, setDeviceName] = useState('My Smartphone');
  const [deviceType, setDeviceType] = useState<'mobile_android' | 'mobile_ios' | 'mobile_pwa' | 'tablet'>('mobile_android');
  const [pairing, setPairing] = useState<{
    pairing_code: string;
    expires_at: string;
    qr_payload: string;
    security_note: string;
  } | null>(null);
  const [verifyCode, setVerifyCode] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [devRes, stRes, synRes] = await Promise.all([
        novaApi.listDevices(),
        novaApi.getDevicesStatus(),
        novaApi.getSyncStatus(),
      ]);
      setDevices(devRes.items);
      setStatusData(stRes);
      setSyncData(synRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load connected devices.');
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleGenerateCode = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await novaApi.createDevicePairing({
        device_name: deviceName.trim(),
        device_type: deviceType,
      });
      setPairing(res);
      setVerifyCode(res.pairing_code);
      onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate pairing code.');
    }
  };

  const handleVerifyCode = async (e: FormEvent) => {
    e.preventDefault();
    if (!verifyCode.trim()) return;
    setError(null);
    try {
      const dev = await novaApi.verifyDevicePairing(verifyCode.trim());
      setNotice(`Authorised device "${dev.name}" (${dev.id}) paired successfully.`);
      setPairing(null);
      setVerifyCode('');
      await load();
      onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Pairing verification failed.');
    }
  };

  const handleRevoke = async (deviceId: string) => {
    setError(null);
    try {
      await novaApi.revokeDevice(deviceId);
      setNotice('Device access revoked immediately.');
      await load();
      onActivityChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to revoke device.');
    }
  };

  const handleManualSync = async () => {
    setError(null);
    try {
      const res = await novaApi.pushSyncEvents('primary-web', [
        {
          idempotency_key: `sync-${Date.now()}`,
          entity_type: 'heartbeat',
          entity_id: 'desktop-session',
          action: 'sync_state',
          client_updated_at: new Date().toISOString(),
        },
      ]);
      setNotice(`Cross-device sync complete (${res.applied} applied, ${res.conflicts.length} conflicts).`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sync push failed.');
    }
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <Smartphone className="w-6 h-6 text-[#00D9FF]" />
          Connected Devices &amp; Cross-Device Sync
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Pair authorised mobile/tablet devices with short-lived single-use codes (zero permanent
          credentials in QR payloads), manage permissions, and revoke lost devices instantly.
        </p>
      </div>

      {error && (
        <div role="alert" className="rounded-xl bg-[#EF4444]/10 border border-[#EF4444]/40 p-3 text-xs text-[#FCA5A5]">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-xl bg-[#22C55E]/10 border border-[#22C55E]/40 p-3 text-xs text-[#86EFAC] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          {notice}
        </div>
      )}

      {/* Desktop Companion & Sync Telemetry */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <section className="nova-glass rounded-2xl p-5 space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
              <Laptop className="w-4 h-4 text-[#00D9FF]" />
              Primary Windows 11 Companion
            </h2>
            <StatusBadge
              status={statusData?.desktop_companion.status === 'online' ? 'online' : 'offline'}
              label={statusData?.desktop_companion.status === 'online' ? 'Online' : 'Offline'}
            />
          </div>
          <p className="text-xs text-[#94A3B8] leading-relaxed">
            {statusData?.desktop_companion.note || 'Checking local Windows companion connectivity...'}
          </p>
          <p className="text-[11px] text-[#67E8F9] font-mono">
            Loopback-only (127.0.0.1:8765) · Never exposed publicly
          </p>
        </section>

        <section className="nova-glass rounded-2xl p-5 space-y-2.5">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
              <Wifi className="w-4 h-4 text-[#00D9FF]" />
              Cross-Device Synchronisation
            </h2>
            <button
              type="button"
              onClick={() => void handleManualSync()}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#00D9FF]/15 text-[#67E8F9] border border-[#00D9FF]/35 text-[11px] font-medium cursor-pointer"
            >
              <RefreshCw className="w-3 h-3" />
              Sync Now
            </button>
          </div>
          <div className="text-xs text-[#94A3B8] space-y-1">
            <div>
              Synced Events: <span className="font-mono text-[#E6F1FF]">{syncData?.synced_events_count ?? 0}</span> ·
              Conflicts: <span className="font-mono text-[#E6F1FF]">{syncData?.conflict_count ?? 0}</span>
            </div>
            <div>
              Last Sync:{' '}
              <span className="font-mono text-[#E6F1FF]">
                {syncData?.last_synced_at ? formatRelativeTime(syncData.last_synced_at) : 'Not synced yet'}
              </span>
            </div>
            <p className="text-[11px] text-[#94A3B8]">{syncData?.note}</p>
          </div>
        </section>
      </div>

      {/* Short-Lived Device Pairing */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <section className="lg:col-span-5 nova-glass rounded-2xl p-5 space-y-4">
          <h2 className="text-sm font-semibold text-[#67E8F9] uppercase tracking-wider flex items-center gap-2">
            <QrCode className="w-4 h-4" />
            Pair New Device
          </h2>
          <form onSubmit={handleGenerateCode} className="space-y-3">
            <input
              type="text"
              required
              value={deviceName}
              onChange={(e) => setDeviceName(e.target.value)}
              placeholder="Device name (e.g., Pixel 9 Pro, iPhone 16)"
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
            />
            <select
              aria-label="Device platform"
              value={deviceType}
              onChange={(e) =>
                setDeviceType(
                  e.target.value as 'mobile_android' | 'mobile_ios' | 'mobile_pwa' | 'tablet',
                )
              }
              className="w-full rounded-xl bg-[#070B14] border border-slate-700 px-3 py-2 text-xs text-[#E6F1FF]"
            >
              <option value="mobile_android">Android Mobile PWA</option>
              <option value="mobile_ios">iOS Mobile PWA</option>
              <option value="tablet">Tablet</option>
              <option value="mobile_pwa">Other Authorised Browser</option>
            </select>
            <button
              type="submit"
              className="w-full py-2 rounded-xl bg-[#00D9FF] text-[#070B14] font-semibold text-xs cursor-pointer"
            >
              Generate Short-Lived Pairing Code (5 min)
            </button>
          </form>

          {pairing && (
            <div className="rounded-xl bg-[#070B14]/85 border border-[#00D9FF]/40 p-4 space-y-2 text-center">
              <div className="text-[10px] uppercase tracking-widest text-[#94A3B8]">
                Single-Use Pairing Code
              </div>
              <div className="text-2xl font-mono font-bold tracking-[0.22em] text-[#00D9FF]">
                {pairing.pairing_code}
              </div>
              <div className="text-[10px] font-mono text-[#94A3B8]">
                Expires {new Date(pairing.expires_at).toLocaleTimeString()}
              </div>
              <p className="text-[11px] text-[#94A3B8] text-left leading-relaxed">
                {pairing.security_note}
              </p>
            </div>
          )}

          <form onSubmit={handleVerifyCode} className="pt-3 border-t border-slate-800 space-y-2">
            <label htmlFor="verify-code" className="block text-[11px] text-[#94A3B8]">
              Redeem / Complete Pairing Code
            </label>
            <div className="flex gap-2">
              <input
                id="verify-code"
                type="text"
                value={verifyCode}
                onChange={(e) => setVerifyCode(e.target.value)}
                placeholder="XXXX-XXXX"
                className="flex-1 rounded-xl bg-[#070B14] border border-slate-700 px-3 py-1.5 font-mono text-xs text-[#E6F1FF]"
              />
              <button
                type="submit"
                className="px-3.5 py-1.5 rounded-xl bg-[#22C55E]/20 text-[#4ADE80] border border-[#22C55E]/40 text-xs font-semibold cursor-pointer"
              >
                Authorise
              </button>
            </div>
          </form>
        </section>

        {/* Paired Devices Registry */}
        <section className="lg:col-span-7 nova-glass rounded-2xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#E6F1FF]">
              Registered Devices ({devices.length})
            </h2>
            <span className="text-[11px] text-[#94A3B8] flex items-center gap-1">
              <ShieldAlert className="w-3.5 h-3.5 text-[#F59E0B]" />
              Lost device? Revoke immediately
            </span>
          </div>
          {devices.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-8 text-center">
              No secondary devices paired yet. Generate a single-use code on the left to authorise
              a smartphone or tablet.
            </p>
          ) : (
            <div className="space-y-2.5">
              {devices.map((d) => (
                <div
                  key={d.id}
                  className="rounded-xl bg-[#070B14]/80 border border-slate-800 p-3.5 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-semibold text-[#E6F1FF] truncate">{d.name}</span>
                      <StatusBadge
                        status={d.status === 'active' ? 'online' : 'error'}
                        label={d.status === 'active' ? 'Active' : 'Revoked'}
                      />
                    </div>
                    <div className="text-[10px] font-mono text-[#94A3B8]">
                      {d.device_type} · Last active {formatRelativeTime(d.last_active_at)}
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {d.permissions.map((p) => (
                        <span
                          key={p}
                          className="text-[10px] px-1.5 py-0.5 rounded bg-slate-900 border border-slate-800 text-[#67E8F9]"
                        >
                          {p}
                        </span>
                      ))}
                    </div>
                  </div>
                  {d.status === 'active' && (
                    <button
                      type="button"
                      onClick={() => void handleRevoke(d.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#EF4444]/15 hover:bg-[#EF4444]/25 text-[#FCA5A5] border border-[#EF4444]/40 text-xs font-semibold cursor-pointer"
                    >
                      <ShieldOff className="w-3.5 h-3.5" />
                      Revoke Access
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
