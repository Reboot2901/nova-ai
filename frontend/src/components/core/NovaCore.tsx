import { motion, useReducedMotion } from 'framer-motion';
import type { NovaCoreState, UserPreferences } from '../../types/nova';

interface NovaCoreProps {
  state: NovaCoreState;
  size?: 'sm' | 'md' | 'lg';
  intensity?: UserPreferences['animation_intensity'];
  reducedMotion?: boolean;
  label?: string;
  sublabel?: string;
  showWaveform?: boolean;
  audioLevels?: number[];
}

const STATE_PALETTE: Record<
  NovaCoreState,
  {
    primary: string;
    secondary: string;
    glow: string;
    badge: string;
    ringDuration: number;
    pulseScale: number;
  }
> = {
  standby: {
    primary: '#00D9FF',
    secondary: '#38BDF8',
    glow: 'rgba(0, 217, 255, 0.34)',
    badge: 'Standby',
    ringDuration: 24,
    pulseScale: 1.04,
  },
  listening: {
    primary: '#67E8F9',
    secondary: '#00D9FF',
    glow: 'rgba(103, 232, 249, 0.52)',
    badge: 'Listening',
    ringDuration: 10,
    pulseScale: 1.1,
  },
  thinking: {
    primary: '#00D9FF',
    secondary: '#67E8F9',
    glow: 'rgba(0, 217, 255, 0.6)',
    badge: 'Thinking',
    ringDuration: 5.5,
    pulseScale: 1.08,
  },
  speaking: {
    primary: '#38BDF8',
    secondary: '#67E8F9',
    glow: 'rgba(56, 189, 248, 0.55)',
    badge: 'Speaking',
    ringDuration: 9,
    pulseScale: 1.09,
  },
  executing: {
    primary: '#00D9FF',
    secondary: '#22C55E',
    glow: 'rgba(0, 217, 255, 0.5)',
    badge: 'Executing',
    ringDuration: 4,
    pulseScale: 1.07,
  },
  retrying: {
    primary: '#F59E0B',
    secondary: '#FDE68A',
    glow: 'rgba(245, 158, 11, 0.52)',
    badge: 'Retrying',
    ringDuration: 4.5,
    pulseScale: 1.08,
  },
  fallback_active: {
    primary: '#F59E0B',
    secondary: '#38BDF8',
    glow: 'rgba(245, 158, 11, 0.42)',
    badge: 'Fallback Active',
    ringDuration: 12,
    pulseScale: 1.05,
  },
  awaiting_approval: {
    primary: '#F59E0B',
    secondary: '#FBBF24',
    glow: 'rgba(245, 158, 11, 0.45)',
    badge: 'Awaiting Approval',
    ringDuration: 14,
    pulseScale: 1.06,
  },
  synchronising: {
    primary: '#38BDF8',
    secondary: '#00D9FF',
    glow: 'rgba(56, 189, 248, 0.48)',
    badge: 'Synchronising',
    ringDuration: 6,
    pulseScale: 1.06,
  },
  connected_remotely: {
    primary: '#22C55E',
    secondary: '#00D9FF',
    glow: 'rgba(34, 197, 94, 0.42)',
    badge: 'Connected Remotely',
    ringDuration: 18,
    pulseScale: 1.04,
  },
  success: {
    primary: '#22C55E',
    secondary: '#4ADE80',
    glow: 'rgba(34, 197, 94, 0.5)',
    badge: 'Completed',
    ringDuration: 16,
    pulseScale: 1.08,
  },
  offline: {
    primary: '#64748B',
    secondary: '#475569',
    glow: 'rgba(100, 116, 139, 0.18)',
    badge: 'Offline',
    ringDuration: 0,
    pulseScale: 1,
  },
  error: {
    primary: '#EF4444',
    secondary: '#F87171',
    glow: 'rgba(239, 68, 68, 0.45)',
    badge: 'Error',
    ringDuration: 18,
    pulseScale: 1.04,
  },
  emergency_stopped: {
    primary: '#EF4444',
    secondary: '#DC2626',
    glow: 'rgba(239, 68, 68, 0.65)',
    badge: 'Emergency Stopped',
    ringDuration: 0,
    pulseScale: 1.02,
  },
};

const SIZE_PX: Record<'sm' | 'md' | 'lg', number> = {
  sm: 112,
  md: 176,
  lg: 228,
};

const WAVE_BARS = [0.35, 0.72, 0.55, 0.95, 0.62, 0.85, 0.45, 0.9, 0.5, 0.78, 0.4, 0.65];

export function NovaCore({
  state,
  size = 'md',
  intensity = 'standard',
  reducedMotion = false,
  label,
  sublabel,
  showWaveform = true,
  audioLevels,
}: NovaCoreProps) {
  const osReducedMotion = useReducedMotion();
  const disableMotion = Boolean(reducedMotion || osReducedMotion || intensity === 'off');
  const speedMultiplier = intensity === 'subtle' ? 1.5 : intensity === 'enhanced' ? 0.72 : 1;

  const palette = STATE_PALETTE[state];
  const dim = SIZE_PX[size];
  const isAnimated = !disableMotion && palette.ringDuration > 0;
  const activeWave = state === 'listening' || state === 'speaking' || state === 'thinking';

  return (
    <div
      className="flex flex-col items-center justify-center select-none"
      role="status"
      aria-live="polite"
      aria-label={`NOVA Core state: ${palette.badge}`}
      data-testid="nova-core"
      data-core-state={state}
    >
      <div
        className="relative flex items-center justify-center"
        style={{ width: dim, height: dim }}
      >
        {/* Radial holographic aura */}
        <motion.div
          aria-hidden="true"
          className="absolute inset-3 rounded-full blur-2xl"
          style={{ background: `radial-gradient(circle, ${palette.glow} 0%, transparent 72%)` }}
          animate={
            isAnimated
              ? { scale: [0.95, palette.pulseScale, 0.95], opacity: [0.55, 0.92, 0.55] }
              : { scale: 1, opacity: state === 'offline' ? 0.35 : 0.7 }
          }
          transition={{ duration: 3.4 * speedMultiplier, repeat: Infinity, ease: 'easeInOut' }}
        />

        {/* Listening expanding echo ring */}
        {isAnimated && (state === 'listening' || state === 'executing' || state === 'thinking') && (
          <motion.div
            aria-hidden="true"
            className="absolute inset-2 rounded-full border"
            style={{ borderColor: palette.primary }}
            initial={{ scale: 0.72, opacity: 0.65 }}
            animate={{ scale: 1.14, opacity: 0 }}
            transition={{
              duration: (state === 'listening' ? 1.7 : 2.3) * speedMultiplier,
              repeat: Infinity,
              ease: 'easeOut',
            }}
          />
        )}

        <svg
          viewBox="0 0 240 240"
          width={dim}
          height={dim}
          className="relative z-10 overflow-visible"
          aria-hidden="true"
        >
          <defs>
            <radialGradient id={`nova-grid-fade-${size}`} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor={palette.primary} stopOpacity="0.22" />
              <stop offset="70%" stopColor={palette.secondary} stopOpacity="0.06" />
              <stop offset="100%" stopColor={palette.primary} stopOpacity="0" />
            </radialGradient>
            <linearGradient id={`nova-star-${size}-${state}`} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#E6F1FF" />
              <stop offset="45%" stopColor={palette.primary} />
              <stop offset="100%" stopColor={palette.secondary} />
            </linearGradient>
          </defs>

          {/* Subtle holographic crosshair grid */}
          <circle cx="120" cy="120" r="98" fill={`url(#nova-grid-fade-${size})`} />
          <line x1="26" y1="120" x2="214" y2="120" stroke={palette.primary} strokeOpacity="0.14" strokeWidth="1" />
          <line x1="120" y1="26" x2="120" y2="214" stroke={palette.primary} strokeOpacity="0.14" strokeWidth="1" />
          <circle cx="120" cy="120" r="102" fill="none" stroke={palette.primary} strokeOpacity="0.16" strokeWidth="1" />

          {/* Outer slowly rotating orbital ring */}
          <motion.g
            style={{ transformOrigin: '120px 120px', transformBox: 'view-box' }}
            animate={isAnimated ? { rotate: 360 } : { rotate: 0 }}
            transition={{
              duration: palette.ringDuration * speedMultiplier,
              repeat: Infinity,
              ease: 'linear',
            }}
          >
            <circle
              cx="120"
              cy="120"
              r="94"
              fill="none"
              stroke={palette.primary}
              strokeOpacity="0.55"
              strokeWidth="1.6"
              strokeDasharray="16 10 4 10"
            />
            <circle cx="120" cy="26" r="3" fill={palette.primary} />
            <circle cx="214" cy="120" r="2.5" fill={palette.secondary} />
            <circle cx="120" cy="214" r="2.5" fill={palette.secondary} />
          </motion.g>

          {/* Counter-rotating segmented telemetry arc ring */}
          <motion.g
            style={{ transformOrigin: '120px 120px', transformBox: 'view-box' }}
            animate={isAnimated ? { rotate: -360 } : { rotate: 0 }}
            transition={{
              duration: Math.max(3, palette.ringDuration * 0.68) * speedMultiplier,
              repeat: Infinity,
              ease: 'linear',
            }}
          >
            <circle
              cx="120"
              cy="120"
              r="76"
              fill="none"
              stroke={palette.secondary}
              strokeOpacity="0.65"
              strokeWidth="2.2"
              strokeDasharray="44 22 18 22"
              strokeLinecap="round"
            />
          </motion.g>

          {/* Inner harmonic ring */}
          <motion.circle
            cx="120"
            cy="120"
            r="56"
            fill="none"
            stroke={palette.primary}
            strokeOpacity="0.48"
            strokeWidth="1.4"
            initial={{ scale: 1, opacity: 0.5 }}
            animate={
              isAnimated
                ? { scale: [0.97, 1.03, 0.97], opacity: [0.42, 0.85, 0.42] }
                : { scale: 1, opacity: 0.5 }
            }
            style={{ transformOrigin: '120px 120px', transformBox: 'view-box' }}
            transition={{ duration: 2.8 * speedMultiplier, repeat: Infinity, ease: 'easeInOut' }}
          />

          {/* Four-point NOVA Star */}
          <motion.g
            style={{ transformOrigin: '120px 120px', transformBox: 'view-box' }}
            animate={
              isAnimated
                ? {
                    scale: [0.96, palette.pulseScale, 0.96],
                    rotate: state === 'thinking' || state === 'executing' ? [0, 90, 0] : 0,
                  }
                : { scale: 1, rotate: 0 }
            }
            transition={{
              duration: (state === 'thinking' || state === 'executing' ? 3.2 : 3.8) * speedMultiplier,
              repeat: Infinity,
              ease: 'easeInOut',
            }}
          >
            <path
              d="M120 72 L131 109 L168 120 L131 131 L120 168 L109 131 L72 120 L109 109 Z"
              fill={`url(#nova-star-${size}-${state})`}
              stroke="#E6F1FF"
              strokeOpacity="0.45"
              strokeWidth="1"
            />
            <circle cx="120" cy="120" r="8.5" fill="#E6F1FF" />
          </motion.g>
        </svg>
      </div>

      {/* Audio-reactive waveform strip (uses real Web Audio levels when available) */}
      {showWaveform && (
        <div
          className="mt-2 flex items-center justify-center gap-1 h-6"
          aria-hidden="true"
          data-testid="nova-core-waveform"
        >
          {WAVE_BARS.map((heightFactor, idx) => {
            const liveLevel =
              audioLevels && audioLevels.length === WAVE_BARS.length ? audioLevels[idx] : null;
            if (liveLevel !== null && (state === 'listening' || state === 'speaking')) {
              const barPx = Math.max(4, Math.min(24, Math.round(4 + liveLevel * 20)));
              return (
                <span
                  key={idx}
                  className="w-1 rounded-full transition-[height] duration-75"
                  style={{
                    backgroundColor: palette.primary,
                    height: `${barPx}px`,
                    opacity: Math.min(1, 0.45 + liveLevel * 0.55),
                  }}
                />
              );
            }
            return (
              <motion.span
                key={idx}
                className="w-1 rounded-full"
                style={{ backgroundColor: palette.primary }}
                animate={
                  !disableMotion && activeWave
                    ? {
                        height: [
                          `${Math.max(4, heightFactor * 8)}px`,
                          `${Math.max(6, heightFactor * 20)}px`,
                          `${Math.max(4, heightFactor * 7)}px`,
                        ],
                        opacity: [0.45, 0.95, 0.45],
                      }
                    : {
                        height: state === 'offline' ? '3px' : `${Math.max(4, heightFactor * 7)}px`,
                        opacity: state === 'offline' ? 0.28 : 0.42,
                      }
                }
                transition={{
                  duration: 0.75 + (idx % 4) * 0.14,
                  repeat: Infinity,
                  ease: 'easeInOut',
                  delay: idx * 0.05,
                }}
              />
            );
          })}
        </div>
      )}

      {/* Status caption */}
      <div className="mt-2 text-center">
        <span
          className="inline-flex items-center gap-1.5 text-xs font-semibold tracking-wider uppercase"
          style={{ color: palette.primary }}
        >
          <span
            className="w-1.5 h-1.5 rounded-full"
            style={{ backgroundColor: palette.primary }}
            aria-hidden="true"
          />
          {label || palette.badge}
        </span>
        {sublabel && <p className="text-xs text-[#94A3B8] mt-0.5">{sublabel}</p>}
      </div>
    </div>
  );
}
