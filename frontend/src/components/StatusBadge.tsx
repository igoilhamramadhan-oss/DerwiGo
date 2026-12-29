import type { HitlStatus, RiskBadge, StockHealthBadge } from '../types/api';

type SupportedBadge = RiskBadge | StockHealthBadge | HitlStatus;

const BADGE_CLASS_MAP: Record<SupportedBadge, string> = {
  SAFE: 'badge-safe',
  EXPIRING_SOON: 'badge-expiring',
  CRITICAL: 'badge-override',
  PENDING_APPROVAL: 'badge-pending',
  APPROVED: 'badge-received',
  STALE_REPLAN_REQUIRED: 'badge-expiring',
  REJECTED: 'badge-override',
  IN_TRANSIT: 'badge-transit',
  RECEIVED: 'badge-received',
  MANUAL_OVERRIDE: 'badge-override',
  WASTE_RISK_WARNING: 'badge-waste',
  REPLAY_MODE: 'badge-replay',
};

export interface StatusBadgeProps {
  status: SupportedBadge;
  className?: string;
}

/** Single semantic badge mapper grounded strictly in design-tokens.css. */
export default function StatusBadge({ status, className = '' }: StatusBadgeProps) {
  const badgeClass = BADGE_CLASS_MAP[status] ?? 'badge-pending';
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide whitespace-nowrap ${badgeClass} ${className}`}
    >
      {status}
    </span>
  );
}
