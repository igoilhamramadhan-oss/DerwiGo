import { useDemoSession } from '../context/DemoSessionContext';

export function ReadOnlyBanner() {
  const {
    demoStatus,
    isStatusLoading,
    isActivating,
    activationError,
    role,
    selectedBranch,
    activateDemo,
  } = useDemoSession();

  const isActive = demoStatus.session_active;
  const activeRoleLabel =
    role === 'KITCHEN_HEAD' && selectedBranch
      ? `Kepala Dapur (${selectedBranch.code} - ${selectedBranch.name})`
      : 'Manajer Operasional (Multi-Cabang)';

  return (
    <section
      aria-live="polite"
      className={`border-b border-border-subtle ${
        isActive ? 'bg-emerald-50 border-l-4 border-l-emerald-600' : 'bg-bg-inset border-l-4 border-l-amber-700'
      }`}
    >
      <div className="mx-auto flex max-w-[90rem] flex-col gap-3 px-4 py-3 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2.5">
            <span
              className={`inline-flex items-center rounded-sm border px-2 py-0.5 text-xs font-semibold tracking-wide ${
                isActive ? 'badge-safe' : 'badge-pending'
              }`}
            >
              {isActive ? 'SESI DEMO AKTIF' : 'READ-ONLY PREVIEW'}
            </span>
            {demoStatus.replay_mode && (
              <span className="badge-replay inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold">
                REPLAY_MODE
              </span>
            )}
            <p className="text-sm font-medium text-text-primary">
              {isActive
                ? `Berjalan sebagai ${activeRoleLabel}`
                : 'Pratinjau terbuka tanpa login. Kontrol mutasi terkunci sampai sesi demo diaktifkan.'}
            </p>
          </div>

          <p className="text-xs text-text-secondary">
            <span>Akun demo: </span>
            <code className="rounded-sm bg-bg-card px-1.5 py-0.5 font-mono text-text-primary">
              demo-manager@derwigo.id
            </code>
            <span className="mx-2 text-border-strong">|</span>
            <span className="ledger-tabular">
              {isStatusLoading
                ? 'Memuat kuota harian...'
                : isActive
                  ? `Sesi ${demoStatus.session_runs_used}/${demoStatus.session_runs_limit} | Harian ${demoStatus.daily_runs_used}/${demoStatus.daily_runs_limit} WIB`
                  : `Batas sesi: ${demoStatus.session_runs_limit} run | Harian ${demoStatus.daily_runs_used}/${demoStatus.daily_runs_limit} WIB`}
            </span>
          </p>

          {activationError && (
            <p className="text-xs font-medium text-danger-700" role="alert">
              {activationError}
            </p>
          )}
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {!isActive && (
            <button
              type="button"
              onClick={() => void activateDemo()}
              disabled={isActivating}
              className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60 lg:min-h-10"
            >
              {isActivating ? 'Mengaktifkan sesi…' : 'Aktifkan Sesi Demo (1-Klik)'}
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
