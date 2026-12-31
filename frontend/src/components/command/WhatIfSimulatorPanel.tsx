import { useCallback, useEffect, useRef, useState } from 'react';

import { formatCooldownWaitLabel } from '../../lib/quota';
import type { DemoRole, DemoStatusResponse, WhatIfScenarioCode } from '../../types/api';
import { QuotaStatusStrip } from './QuotaStatusStrip';

interface WhatIfPresetItem {
  code: Exclude<WhatIfScenarioCode, 'CUSTOM'>;
  label: string;
  description: string;
  primary: boolean;
}

const WHAT_IF_PRESETS: readonly WhatIfPresetItem[] = [
  {
    code: 'DEMAND_SPIKE_DELAY',
    label: 'Jalankan Simulasi Lonjakan',
    description: 'Lonjakan permintaan 2x + keterlambatan pemasok di Kemang.',
    primary: true,
  },
  {
    code: 'EXPIRY_SURPLUS_RESCUE',
    label: 'Simulasi Penyelamatan FEFO',
    description: 'Cari surplus batch hampir kedaluwarsa untuk transfer antar-cabang.',
    primary: false,
  },
  {
    code: 'MOQ_WASTE_TRAP',
    label: 'Simulasi Jebakan MOQ',
    description: 'Uji batas minimum order pemasok terhadap risiko bahan busuk.',
    primary: false,
  },
];

interface WhatIfSimulatorPanelProps {
  sessionActive: boolean;
  demoStatus: DemoStatusResponse;
  isStatusLoading: boolean;
  cooldownRemainingSeconds: number;
  cooldownNotice: string | null;
  role: DemoRole;
  isStreaming: boolean;
  activeScenario: WhatIfScenarioCode | null;
  isResetting: boolean;
  whatIfError: string | null;
  resetError: string | null;
  resetSuccessMessage: string | null;
  onClearResetError: () => void;
  onTriggerScenario: (code: Exclude<WhatIfScenarioCode, 'CUSTOM'>) => Promise<void>;
  onConfirmReset: () => Promise<boolean>;
}

export function WhatIfSimulatorPanel({
  sessionActive,
  demoStatus,
  isStatusLoading,
  cooldownRemainingSeconds,
  cooldownNotice,
  role,
  isStreaming,
  activeScenario,
  isResetting,
  whatIfError,
  resetError,
  resetSuccessMessage,
  onClearResetError,
  onTriggerScenario,
  onConfirmReset,
}: WhatIfSimulatorPanelProps) {
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const resetTriggerRef = useRef<HTMLButtonElement | null>(null);
  const cancelBtnRef = useRef<HTMLButtonElement | null>(null);
  const confirmBtnRef = useRef<HTMLButtonElement | null>(null);

  const canMutate = sessionActive && role === 'MANAGER';
  const isCooldownActive = cooldownRemainingSeconds > 0;
  const scenarioDisabled = !canMutate || isStreaming || isResetting || isCooldownActive;
  const resetDisabled = !canMutate || isStreaming || isResetting;

  const closeDialogAndRestoreFocus = useCallback(() => {
    setIsDialogOpen(false);
    // Wait one tick for dialog unmount before restoring focus to the trigger button.
    window.setTimeout(() => {
      resetTriggerRef.current?.focus();
    }, 0);
  }, []);

  const handleOpenDialog = () => {
    onClearResetError();
    setIsDialogOpen(true);
  };

  useEffect(() => {
    if (!isDialogOpen) {
      return;
    }

    cancelBtnRef.current?.focus();

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !isResetting) {
        event.preventDefault();
        closeDialogAndRestoreFocus();
        return;
      }

      if (event.key === 'Tab') {
        const focusables = [cancelBtnRef.current, confirmBtnRef.current].filter(
          (el): el is HTMLButtonElement => Boolean(el && !el.disabled),
        );
        if (focusables.length === 0) {
          event.preventDefault();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement;
        const isInsideDialog = focusables.some((el) => el === active);

        if (!isInsideDialog) {
          event.preventDefault();
          (event.shiftKey ? last : first).focus();
        } else if (event.shiftKey && active === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && active === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isDialogOpen, isResetting, closeDialogAndRestoreFocus]);

  const handleConfirmClick = async () => {
    const succeeded = await onConfirmReset();
    if (succeeded) {
      closeDialogAndRestoreFocus();
    }
  };

  return (
    <section
      aria-labelledby="whatif-panel-heading"
      className="ledger-card border border-border-subtle bg-bg-card p-5"
    >
      <div className="space-y-1">
        <h2
          id="whatif-panel-heading"
          className="text-base font-bold text-text-primary"
          style={{ fontFamily: 'var(--font-display)' }}
        >
          What-If Simulator
        </h2>
        <p className="text-xs text-text-secondary">
          Pilih 1 skenario gangguan operasional untuk memicu audit agen AI.
        </p>
      </div>

      <QuotaStatusStrip
        demoStatus={demoStatus}
        isStatusLoading={isStatusLoading}
        cooldownRemainingSeconds={cooldownRemainingSeconds}
      />

      {!sessionActive && (
        <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-700">
          Kontrol simulasi terkunci pada mode baca-saja. Aktifkan Sesi Demo (1-Klik) di bilah atas.
        </div>
      )}

      {sessionActive && role === 'KITCHEN_HEAD' && (
        <div className="mt-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-700">
          Simulasi dan reset hanya tersedia untuk Manajer Operasional. Ubah Role Switcher ke
          Manajer Operasional untuk mengaktifkan kontrol.
        </div>
      )}

      {cooldownNotice && (
        <div
          role="status"
          className="mt-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-700"
        >
          {cooldownNotice}
        </div>
      )}

      {whatIfError && (
        <div
          role="alert"
          className="mt-3 rounded-md border border-danger-200 bg-danger-50 px-3 py-2.5 text-xs font-medium text-danger-700"
        >
          {whatIfError}
        </div>
      )}

      {resetSuccessMessage && (
        <div
          role="status"
          className="mt-3 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs font-medium text-emerald-700"
        >
          {resetSuccessMessage}
        </div>
      )}

      <div className="mt-4 space-y-2.5">
        {WHAT_IF_PRESETS.map((preset) => {
          const isRunningThis = isStreaming && activeScenario === preset.code;
          const buttonStyle = isRunningThis
            ? 'border-emerald-600 bg-emerald-50 text-emerald-700'
            : preset.primary && canMutate && !isCooldownActive
              ? 'border-emerald-700 bg-emerald-600 text-white hover:bg-emerald-700'
              : 'border-border-strong bg-bg-subtle text-text-primary hover:bg-bg-inset';

          return (
            <button
              key={preset.code}
              type="button"
              disabled={scenarioDisabled}
              onClick={() => void onTriggerScenario(preset.code)}
              className={`ledger-focus-ring flex min-h-11 w-full flex-col items-start rounded-md border px-3.5 py-2.5 text-left transition-colors disabled:opacity-55 ${buttonStyle}`}
            >
              <span className="ledger-tabular text-sm font-semibold">
                {isRunningThis
                  ? `${preset.label} (berjalan...)`
                  : isCooldownActive
                    ? `${preset.label} (${formatCooldownWaitLabel(cooldownRemainingSeconds)})`
                    : preset.label}
              </span>
              <span
                className={`mt-0.5 text-xs ${
                  isRunningThis
                    ? 'text-emerald-700'
                    : preset.primary && canMutate && !isCooldownActive
                      ? 'text-emerald-50'
                      : 'text-text-secondary'
                }`}
              >
                {preset.description}
              </span>
            </button>
          );
        })}
      </div>

      <div className="mt-4 border-t border-border-subtle pt-4">
        <button
          ref={resetTriggerRef}
          type="button"
          disabled={resetDisabled}
          onClick={handleOpenDialog}
          className="ledger-focus-ring inline-flex min-h-11 w-full items-center justify-center rounded-md border border-danger-600 bg-bg-card px-4 text-sm font-semibold text-danger-700 transition-colors hover:bg-danger-50 disabled:opacity-50 sm:min-h-10"
        >
          Reset Data Simulasi
        </button>
      </div>

      {isDialogOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ backgroundColor: 'var(--color-bg-overlay)' }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="reset-dialog-title"
            className="w-full max-w-lg rounded-xl border border-border-strong bg-bg-card p-6"
            style={{ boxShadow: 'var(--shadow-modal)' }}
          >
            <span className="badge-override inline-flex items-center rounded-sm border px-2 py-0.5 font-mono text-xs font-semibold">
              KONFIRMASI RESET DEMO
            </span>

            <h3
              id="reset-dialog-title"
              className="mt-3 text-xl font-bold text-text-primary"
              style={{ fontFamily: 'var(--font-display)' }}
            >
              Reset seluruh data simulasi?
            </h3>

            <p className="mt-2 text-sm text-text-secondary">
              Tindakan ini mengembalikan panggung demo ke kondisi baseline awal agar skenario
              What-If dan HITL dapat diulang dari nol.
            </p>

            <div className="mt-4 rounded-md bg-bg-subtle p-3.5 text-xs text-text-secondary">
              <p className="font-semibold text-text-primary">Dampak pada Basis Data Simulasi:</p>
              <ul className="mt-2 list-disc space-y-1 pl-4">
                <li>
                  Dipulihkan ke baseline: 3 cabang, 6 bahan baku, 3 pemasok, 9 batch, dan 5 log
                  penjualan.
                </li>
                <li>
                  Dibersihkan: seluruh antrean HITL, tiket transfer FEFO, PO simulasi, dan catatan
                  Audit Log.
                </li>
                <li>Sesi demo aktif dan hitungan kuota harian tetap terjaga.</li>
              </ul>
            </div>

            {resetError && (
              <div
                role="alert"
                className="mt-3 rounded-md border border-danger-200 bg-danger-50 px-3 py-2 text-xs font-medium text-danger-700"
              >
                {resetError}
              </div>
            )}

            <div className="mt-5 flex flex-wrap items-center justify-end gap-3 border-t border-border-subtle pt-4">
              <button
                ref={cancelBtnRef}
                type="button"
                disabled={isResetting}
                onClick={closeDialogAndRestoreFocus}
                className="ledger-focus-ring inline-flex min-h-11 items-center justify-center rounded-md border border-border-strong bg-bg-card px-4 text-sm font-semibold text-text-primary transition-colors hover:bg-bg-subtle disabled:opacity-55"
              >
                Batal
              </button>
              <button
                ref={confirmBtnRef}
                type="button"
                disabled={isResetting}
                onClick={() => void handleConfirmClick()}
                className="ledger-focus-ring inline-flex min-h-11 items-center justify-center rounded-md bg-danger-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-danger-700 disabled:opacity-55"
              >
                {isResetting ? 'Mereset...' : 'Ya, Reset Semua Data'}
              </button>
            </div>

            <p className="mt-3 text-right text-xs text-text-muted">
              Tekan tombol Escape atau klik Batal untuk menutup dialog tanpa mengubah data.
            </p>
          </div>
        </div>
      )}
    </section>
  );
}
