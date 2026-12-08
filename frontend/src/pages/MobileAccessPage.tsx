import { useCallback, useEffect, useState } from 'react';
import { Bell, Check, Download, MapPinOff, Smartphone, Trash2 } from 'lucide-react';
import { novaApi } from '../services/api';
import type { NavModuleId } from '../types/nova';
import { formatRelativeTime } from '../utils/navigation';

interface NotificationItem {
  id: string;
  category: string;
  priority: string;
  title: string;
  body: string;
  privacy_safe_preview: string;
  action_module: string;
  is_read: boolean;
  created_at: string;
}

export function MobileAccessPage({ onNavigate }: { onNavigate: (id: NavModuleId) => void }) {
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [lockScreenSafe, setLockScreenSafe] = useState(true);
  const [locationOptIn, setLocationOptIn] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await novaApi.listNotifications();
      setNotifications(res.items);
    } catch {
      // Offline graceful
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleTestNotification = async () => {
    await novaApi.createNotification({
      category: 'system',
      priority: 'normal',
      title: 'NOVA Mobility Check-In',
      body: 'Cross-device notification delivery and lock-screen privacy preview are active.',
      action_module: 'mobile-access',
    });
    await load();
  };

  return (
    <div className="max-w-6xl mx-auto space-y-5">
      <div>
        <h1 className="text-xl sm:text-2xl font-bold text-[#E6F1FF] flex items-center gap-2.5">
          <Smartphone className="w-6 h-6 text-[#00D9FF]" />
          NOVA Mobility — PWA &amp; Mobile Notification Centre
        </h1>
        <p className="text-xs sm:text-sm text-[#94A3B8] mt-1">
          Install NOVA AI as a Progressive Web App on Android, iOS, or Windows, manage mobile
          notifications with privacy-safe lock-screen previews, and control mobile permissions.
        </p>
      </div>

      {/* PWA Install & Platform Honesty */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="nova-glass rounded-2xl p-4 space-y-2 text-xs">
          <div className="font-semibold text-[#67E8F9] flex items-center gap-1.5">
            <Download className="w-4 h-4" />
            Android (Chrome / Edge)
          </div>
          <p className="text-[#94A3B8] leading-relaxed">
            Open your authenticated NOVA URL over HTTPS, tap the browser menu, and select{' '}
            <strong className="text-[#E6F1FF]">Install App / Add to Home Screen</strong>.
          </p>
        </div>
        <div className="nova-glass rounded-2xl p-4 space-y-2 text-xs">
          <div className="font-semibold text-[#67E8F9] flex items-center gap-1.5">
            <Download className="w-4 h-4" />
            iOS / iPadOS (Safari)
          </div>
          <p className="text-[#94A3B8] leading-relaxed">
            Tap <strong className="text-[#E6F1FF]">Share &rarr; Add to Home Screen</strong>. iOS
            requires user interaction for microphone capture and restricts background wake-word
            execution.
          </p>
        </div>
        <div className="nova-glass rounded-2xl p-4 space-y-2 text-xs">
          <div className="font-semibold text-[#67E8F9] flex items-center gap-1.5">
            <MapPinOff className="w-4 h-4" />
            Mobile Privacy Controls
          </div>
          <label className="flex items-start gap-2 text-[#94A3B8] cursor-pointer">
            <input
              type="checkbox"
              checked={lockScreenSafe}
              onChange={(e) => setLockScreenSafe(e.target.checked)}
              className="accent-[#00D9FF] mt-0.5"
            />
            <span>Hide sensitive body text on lock-screen previews (recommended)</span>
          </label>
          <label className="flex items-start gap-2 text-[#94A3B8] cursor-pointer">
            <input
              type="checkbox"
              checked={locationOptIn}
              onChange={(e) => setLocationOptIn(e.target.checked)}
              className="accent-[#00D9FF] mt-0.5"
            />
            <span>
              Location-aware reminders (disabled by default; zero continuous location history)
            </span>
          </label>
        </div>
      </div>

      {/* Notification Centre */}
      <section className="nova-glass rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-[#E6F1FF] flex items-center gap-2">
            <Bell className="w-4 h-4 text-[#00D9FF]" />
            Mobile &amp; Dashboard Notifications ({notifications.length})
          </h2>
          <button
            type="button"
            onClick={() => void handleTestNotification()}
            className="px-3.5 py-1.5 rounded-lg bg-[#00D9FF]/15 hover:bg-[#00D9FF]/25 text-[#67E8F9] border border-[#00D9FF]/35 text-xs font-medium cursor-pointer"
          >
            Send Test Notification
          </button>
        </div>

        {notifications.length === 0 ? (
          <p className="text-xs text-[#94A3B8] py-8 text-center">
            No notifications recorded yet. Device pairing, security events, approvals, and workflow
            updates appear here.
          </p>
        ) : (
          <div className="space-y-2.5">
            {notifications.map((n) => (
              <div
                key={n.id}
                className={`rounded-xl border p-3.5 flex flex-wrap items-start justify-between gap-3 ${
                  n.is_read
                    ? 'bg-[#070B14]/50 border-slate-800/80 opacity-75'
                    : 'bg-[#070B14]/85 border-[#00D9FF]/30'
                }`}
              >
                <div className="space-y-1 min-w-0 flex-1">
                  <div className="flex items-center gap-2 text-xs">
                    <span className="font-semibold text-[#E6F1FF]">{n.title}</span>
                    <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-slate-800 text-[#67E8F9]">
                      {n.category}
                    </span>
                    <span className="text-[10px] text-[#94A3B8]">
                      {formatRelativeTime(n.created_at)}
                    </span>
                  </div>
                  <p className="text-xs text-[#94A3B8]">
                    {lockScreenSafe ? n.privacy_safe_preview : n.body}
                  </p>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => onNavigate((n.action_module as NavModuleId) || 'command-centre')}
                    className="px-2.5 py-1 rounded-lg bg-slate-800 text-[#E6F1FF] text-[11px] cursor-pointer"
                  >
                    Open
                  </button>
                  {!n.is_read && (
                    <button
                      type="button"
                      onClick={() => void novaApi.markNotificationRead(n.id).then(load)}
                      aria-label="Mark as read"
                      className="p-1.5 rounded-lg bg-[#22C55E]/15 text-[#4ADE80] cursor-pointer"
                    >
                      <Check className="w-3.5 h-3.5" />
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => void novaApi.deleteNotification(n.id).then(load)}
                    aria-label="Delete notification"
                    className="p-1.5 text-[#94A3B8] hover:text-[#EF4444] cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
