import { useState, type ReactNode } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';

import { useDemoSession } from '../context/DemoSessionContext';
import { ReadOnlyBanner } from './ReadOnlyBanner';

const NAV_ITEMS = [
  { to: '/', label: 'Komando', end: true },
  { to: '/inventory', label: 'Inventaris', end: false },
  { to: '/logistics', label: 'Logistik', end: false },
  { to: '/audit-logs', label: 'Audit', end: false },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const {
    demoStatus,
    isActivating,
    role,
    selectedBranch,
    branchesState,
    branches,
    activateDemo,
    switchToManager,
    switchToKitchen,
  } = useDemoSession();

  const roleSelectValue =
    role === 'KITCHEN_HEAD' && selectedBranch ? `KITCHEN:${selectedBranch.id}` : 'MANAGER';

  const handleRoleChange = (nextValue: string) => {
    if (nextValue === 'MANAGER') {
      switchToManager();
      setMobileMenuOpen(false);
      return;
    }

    if (nextValue.startsWith('KITCHEN:')) {
      const branchId = nextValue.slice('KITCHEN:'.length);
      switchToKitchen(branchId);
      setMobileMenuOpen(false);
      navigate(`/logistics?branch=${encodeURIComponent(branchId)}`);
    }
  };

  const quotaBadgeLabel = demoStatus.replay_mode
    ? 'REPLAY_MODE'
    : `Kuota ${demoStatus.session_runs_used}/${demoStatus.session_runs_limit} run`;

  return (
    <div className="min-h-screen bg-bg-canvas text-text-primary">
      <header className="sticky top-0 z-20 h-16 border-b border-border-subtle bg-bg-card">
        <div className="mx-auto flex h-full max-w-[90rem] items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-6">
            <NavLink
              to="/"
              className="ledger-focus-ring flex shrink-0 items-baseline gap-2 rounded-sm px-1 py-0.5"
            >
              <span
                className="text-xl font-extrabold tracking-tight text-text-primary"
                style={{ fontFamily: 'var(--font-display)' }}
              >
                DerwiGo
              </span>
              <span className="hidden text-xs font-medium text-text-muted sm:inline">
                Buku Stok Dapur
              </span>
            </NavLink>

            <nav aria-label="Navigasi utama" className="hidden items-center gap-1 lg:flex">
              {NAV_ITEMS.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  className={({ isActive }) =>
                    `ledger-focus-ring inline-flex h-16 items-center border-b-2 px-3 text-sm font-semibold transition-colors ${
                      isActive
                        ? 'border-emerald-600 text-text-primary'
                        : 'border-transparent text-text-secondary hover:text-text-primary'
                    }`
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
          </div>

          <div className="hidden items-center gap-3 lg:flex">
            <div className="flex items-center gap-2">
              <label
                htmlFor="role-switcher-desktop"
                className="text-xs font-medium text-text-secondary"
              >
                Peran:
              </label>
              <select
                id="role-switcher-desktop"
                aria-label="Role Switcher"
                value={roleSelectValue}
                onChange={(event) => handleRoleChange(event.target.value)}
                disabled={branchesState.status === 'loading'}
                className="ledger-focus-ring h-10 max-w-64 rounded-md border border-border-strong bg-bg-subtle px-2.5 text-sm font-medium text-text-primary disabled:cursor-not-allowed disabled:opacity-60"
              >
                <option value="MANAGER">Manajer Operasional (Multi-Cabang)</option>
                {branches.map((branch) => (
                  <option key={branch.id} value={`KITCHEN:${branch.id}`}>
                    Kepala Dapur — {branch.code} ({branch.name})
                  </option>
                ))}
              </select>
            </div>

            <span
              className={`ledger-tabular inline-flex h-8 items-center rounded-sm border px-2.5 font-mono text-xs font-semibold ${
                demoStatus.replay_mode ? 'badge-replay' : 'border-border-subtle bg-bg-subtle text-text-secondary'
              }`}
            >
              {quotaBadgeLabel}
            </span>

            {demoStatus.session_active ? (
              <span className="inline-flex h-10 items-center rounded-md border border-emerald-200 bg-emerald-50 px-3 text-xs font-semibold text-emerald-700">
                Demo Aktif
              </span>
            ) : (
              <button
                type="button"
                onClick={() => void activateDemo()}
                disabled={isActivating}
                className="ledger-focus-ring inline-flex h-10 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-3 text-xs font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isActivating ? 'Mengaktifkan…' : 'Aktifkan Demo'}
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 lg:hidden">
            {!demoStatus.session_active && (
              <button
                type="button"
                onClick={() => void activateDemo()}
                disabled={isActivating}
                className="ledger-focus-ring inline-flex min-h-11 cursor-pointer items-center justify-center rounded-md bg-emerald-600 px-3 text-xs font-semibold text-white transition-colors hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isActivating ? 'Memproses…' : 'Demo 1-Klik'}
              </button>
            )}

            <button
              type="button"
              aria-label={mobileMenuOpen ? 'Tutup menu navigasi' : 'Buka menu navigasi'}
              aria-expanded={mobileMenuOpen}
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              className="ledger-focus-ring inline-flex min-h-11 min-w-11 cursor-pointer items-center justify-center rounded-md border border-border-strong bg-bg-subtle px-3 text-sm font-semibold text-text-primary"
            >
              {mobileMenuOpen ? 'Tutup' : 'Menu'}
            </button>
          </div>
        </div>

        {mobileMenuOpen && (
          <div className="border-b border-border-strong bg-bg-card px-4 py-4 shadow-sm lg:hidden">
            <nav aria-label="Navigasi seluler" className="flex flex-col divide-y divide-border-subtle">
              {NAV_ITEMS.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) =>
                    `ledger-focus-ring flex min-h-11 items-center justify-between py-2 text-sm font-semibold ${
                      isActive ? 'text-emerald-700' : 'text-text-secondary'
                    }`
                  }
                >
                  <span>{item.label}</span>
                  <span className="font-mono text-xs text-text-muted">{item.to}</span>
                </NavLink>
              ))}
            </nav>

            <div className="mt-4 space-y-3 border-t border-border-subtle pt-4">
              <div>
                <label
                  htmlFor="role-switcher-mobile"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Role Switcher
                </label>
                <select
                  id="role-switcher-mobile"
                  aria-label="Role Switcher Seluler"
                  value={roleSelectValue}
                  onChange={(event) => handleRoleChange(event.target.value)}
                  disabled={branchesState.status === 'loading'}
                  className="ledger-focus-ring min-h-11 w-full rounded-md border border-border-strong bg-bg-subtle px-3 text-sm font-medium text-text-primary disabled:opacity-60"
                >
                  <option value="MANAGER">Manajer Operasional (Multi-Cabang)</option>
                  {branches.map((branch) => (
                    <option key={branch.id} value={`KITCHEN:${branch.id}`}>
                      Kepala Dapur — {branch.code} ({branch.name})
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>Indikator Kuota Q1</span>
                <span className="ledger-tabular font-mono font-semibold text-text-primary">
                  {quotaBadgeLabel}
                </span>
              </div>
            </div>
          </div>
        )}
      </header>

      <ReadOnlyBanner />

      <main className="mx-auto max-w-[90rem] px-4 py-6 sm:px-6 lg:py-8">
        {children}
      </main>
    </div>
  );
}
