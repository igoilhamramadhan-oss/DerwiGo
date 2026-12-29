import { useEffect, useRef, useState } from 'react';

import type { WhatIfScenarioCode } from '../types/api';

interface ScenarioOption {
  code: Exclude<WhatIfScenarioCode, 'CUSTOM'>;
  label: string;
  description: string;
}

const SCENARIO_OPTIONS: ScenarioOption[] = [
  {
    code: 'DEMAND_SPIKE_DELAY',
    label: 'Lonjakan Permintaan + Pemasok Telat',
    description: 'Prioritaskan transfer FEFO dari cabang surplus, lalu hitung kebutuhan pemasok cadangan.',
  },
  {
    code: 'EXPIRY_SURPLUS_RESCUE',
    label: 'Penyelamatan Surplus Kedaluwarsa',
    description: 'Tutup kekurangan cabang tujuan memakai batch mendekati kedaluwarsa tanpa PO baru.',
  },
  {
    code: 'MOQ_WASTE_TRAP',
    label: 'Jebakan MOQ Berlebih',
    description: 'Uji batas kapasitas konsumsi terhadap MOQ pemasok hingga peringatan risiko muncul.',
  },
];

export interface WhatIfSimulatorPanelProps {
  demoSessionActive: boolean;
  isStreaming: boolean;
  isResetting: boolean;
  activeScenario: WhatIfScenarioCode | null;
  errorMessage: string | null;
  onTriggerScenario: (code: Exclude<WhatIfScenarioCode, 'CUSTOM'>) => void;
  onConfirmReset: () => void;
}

export default function WhatIfSimulatorPanel({
  demoSessionActive,
  isStreaming,
  isResetting,
  activeScenario,
  errorMessage,
  onTriggerScenario,
  onConfirmReset,
}: WhatIfSimulatorPanelProps) {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const resetButtonRef = useRef<HTMLButtonElement>(null);
  const cancelButtonRef = useRef<HTMLButtonElement>(null);

  const canTriggerScenario = demoSessionActive && !isStreaming && !isResetting;
  const canReset = demoSessionActive && !isResetting;

  useEffect(() => {
    if (!confirmOpen) return;
    cancelButtonRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setConfirmOpen(false);
        resetButtonRef.current?.focus();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [confirmOpen]);

  const closeDialog = () => {
    setConfirmOpen(false);
    resetButtonRef.current?.focus();
  };

  const handleConfirm = () => {
    setConfirmOpen(false);
    onConfirmReset();
  };

  return (
    <section
      aria-label="What-If Simulator"
      className="ledger-card border border-border-subtle bg-bg-card p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border-subtle pb-3">
        <div>
          <h2
            className="text-lg font-bold text-text-primary"
            style={{ fontFamily: 'var(--font-display)' }}
          >
            What-If Simulator
          </h2>
          <p className="mt-0.5 text-xs text-text-secondary">
            Pilih skenario krisis untuk memicu evaluasi 5 langkah Agen AI.
          </p>
        </div>

        <button
          ref={resetButtonRef}
          type="button"
          onClick={() => setConfirmOpen(true)}
          disabled={!canReset}
          className="ledger-btn ledger-focus-ring cursor-pointer border border-border-strong bg-bg-subtle px-3 text-xs font-semibold text-text-primary transition-colors hover:bg-bg-inset disabled:cursor-not-allowed disabled:opacity-55"
        >
          {isResetting ? 'Mereset...' : 'Reset Data Simulasi'}
        </button>
      </div>

      {!demoSessionActive && (
        <p className="ledger-panel mt-3 border border-border-subtle bg-bg-inset px-3 py-2 text-xs text-text-secondary">
          Aktifkan Sesi Demo (1-Klik) untuk menjalankan simulasi dan persetujuan.
        </p>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="ledger-panel mt-3 border border-danger-200 bg-danger-50 px-3 py-2 text-xs font-medium text-danger-700"
        >
          {errorMessage}
        </div>
      )}

      <div className="mt-4 space-y-2.5">
        {SCENARIO_OPTIONS.map((scenario) => {
          const isActive = isStreaming && activeScenario === scenario.code;
          return (
            <button
              key={scenario.code}
              type="button"
              disabled={!canTriggerScenario}
              onClick={() => onTriggerScenario(scenario.code)}
              className={`ledger-panel ledger-focus-ring w-full cursor-pointer border px-4 py-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
                isActive
                  ? 'border-emerald-600 bg-emerald-50'
                  : 'border-border-subtle bg-bg-card hover:border-emerald-600 hover:bg-bg-subtle'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-text-primary">
                  {scenario.label}
                </span>
                {isActive && (
                  <span className="font-mono text-xs font-semibold text-emerald-700">
                    Berjalan...
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs leading-relaxed text-text-secondary">
                {scenario.description}
              </p>
            </button>
          );
        })}
      </div>

      {confirmOpen && (
        <div className="fixed inset-0 z-modal flex items-center justify-center bg-bg-overlay px-4">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="reset-dialog-title"
            className="ledger-card w-full max-w-md border border-border-subtle bg-bg-card p-6"
          >
            <h3
              id="reset-dialog-title"
              className="text-lg font-bold text-text-primary"
              style={{ fontFamily: 'var(--font-display)' }}
            >
              Konfirmasi Reset Data Simulasi
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-text-secondary">
              Kembalikan stok batch, antrean keputusan HITL, tiket transfer, PO, dan Audit Log ke kondisi awal demo?
            </p>
            <div className="mt-5 flex flex-wrap justify-end gap-2">
              <button
                ref={cancelButtonRef}
                type="button"
                onClick={closeDialog}
                className="ledger-btn ledger-focus-ring cursor-pointer border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-subtle"
              >
                Batal
              </button>
              <button
                type="button"
                onClick={handleConfirm}
                className="ledger-btn ledger-focus-ring cursor-pointer bg-danger-600 px-4 text-sm font-semibold text-text-inverse transition-colors hover:bg-danger-700"
              >
                Ya, Reset Data
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
