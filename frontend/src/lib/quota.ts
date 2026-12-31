import type { ReplayReason } from '../types/api';

export interface ReplayReasonCopy {
  title: string;
  description: string;
  shortLabel: string;
}

const REPLAY_COPY_MAP: Record<ReplayReason, ReplayReasonCopy> = {
  SESSION_LIMIT_REACHED: {
    title: 'Mode Cadangan Replay Aktif (Batas Sesi 5/5)',
    description:
      'Jatah 5 run Gemini langsung untuk sesi browser ini telah tercapai. Anda tetap dapat menguji seluruh skenario dan alur HITL lewat jejak penalaran terstruktur.',
    shortLabel: 'Batas Sesi 5/5',
  },
  DAILY_LIMIT_REACHED: {
    title: 'Mode Cadangan Replay Aktif (Kuota Harian 40/40 WIB)',
    description:
      'Kuota harian global 40 run Gemini langsung hari ini telah penuh dan pulih otomatis pukul 00:00 WIB. Seluruh simulasi dan HITL tetap berjalan lewat mode cadangan.',
    shortLabel: 'Harian 40/40 WIB',
  },
  API_KEY_UNAVAILABLE: {
    title: 'Mode Cadangan Replay Aktif (Layanan AI Cadangan)',
    description:
      'Layanan Gemini langsung sedang dialihkan ke mode cadangan. Seluruh 5 langkah penalaran deterministik dan gerbang HITL tetap dapat diuji normal.',
    shortLabel: 'Layanan AI Cadangan',
  },
};

export function getReplayReasonCopy(reason: ReplayReason | null | undefined): ReplayReasonCopy {
  if (reason && reason in REPLAY_COPY_MAP) {
    return REPLAY_COPY_MAP[reason];
  }
  return REPLAY_COPY_MAP.API_KEY_UNAVAILABLE;
}

export function formatCooldownWaitLabel(seconds: number): string {
  const safeSeconds = Math.max(1, Math.ceil(seconds));
  return `Tunggu ${safeSeconds} dtk`;
}
