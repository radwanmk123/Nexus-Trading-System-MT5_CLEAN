'use client';

import { cn } from '@/lib/utils';
import { useDashboardStore } from '@/stores/dashboardStore';
import { GlowText } from '@/components/shared/GlowText';
import { apiClient } from '@/lib/api-client';
import { ShieldAlert, ShieldCheck, X, AlertTriangle } from 'lucide-react';
import { useState, useCallback, useRef } from 'react';

interface KillSwitchProps {
  compact?: boolean;
}

type DialogStep = 'confirm' | 'pin';

export function KillSwitch({ compact = false }: KillSwitchProps) {
  const { isKilled, activateKillSwitch, deactivateKillSwitch, setAutoTrade } = useDashboardStore();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [step, setStep] = useState<DialogStep>('confirm');
  const [pin, setPin] = useState('');
  const [pinError, setPinError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [mode, setMode] = useState<'kill' | 'reactivate'>('kill');
  const inputRef = useRef<HTMLInputElement>(null);

  const openDialog = useCallback((action: 'kill' | 'reactivate') => {
    setMode(action);
    setStep('confirm');
    setPin('');
    setPinError(null);
    setDialogOpen(true);
  }, []);

  const handleAdvanceToPIN = useCallback(() => {
    setStep('pin');
    setTimeout(() => inputRef.current?.focus(), 80);
  }, []);

  const refreshSystemState = useCallback(async () => {
    try {
      const res = await apiClient.getSystemMode();
      const d = res.data as Record<string, unknown>;
      if (d.kill_switch === true) activateKillSwitch();
      else if (d.kill_switch === false) deactivateKillSwitch();
      if (typeof d.auto_trade === 'boolean') setAutoTrade(d.auto_trade);
    } catch {
      /* ignore; local optimistic state already updated */
    }
  }, [activateKillSwitch, deactivateKillSwitch, setAutoTrade]);

  const handleConfirmPIN = useCallback(async () => {
    if (!pin) {
      setPinError('PIN required');
      return;
    }
    setSubmitting(true);
    setPinError(null);
    try {
      if (mode === 'kill') {
        await apiClient.systemKillSwitch(pin, 'manual kill-switch from dashboard');
        activateKillSwitch();
      } else {
        await apiClient.systemResetKillSwitch(pin, 'manual reset from dashboard');
        deactivateKillSwitch();
      }
      await refreshSystemState();
      setDialogOpen(false);
      setPin('');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Invalid PIN or request failed';
      setPinError(msg);
      setPin('');
    } finally {
      setSubmitting(false);
    }
  }, [pin, mode, activateKillSwitch, deactivateKillSwitch, refreshSystemState]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === 'Enter') void handleConfirmPIN();
      if (e.key === 'Escape' && !submitting) setDialogOpen(false);
    },
    [handleConfirmPIN, submitting],
  );

  function KillDialog() {
    const isKillMode = mode === 'kill';
    return (
      <div className="fixed inset-0 z-[100] flex items-center justify-center bg-bg-overlay animate-fade-in">
        <div
          className={cn(
            'relative w-80 rounded-xl border bg-bg-card p-6 shadow-lg animate-slide-up',
            isKillMode ? 'border-neon-red/60 shadow-neon-red/20' : 'border-neon-green/60 shadow-neon-green/20',
          )}
        >
          <button
            onClick={() => !submitting && setDialogOpen(false)}
            className="absolute top-3 right-3 text-text-muted hover:text-text-primary transition-colors disabled:opacity-50"
            disabled={submitting}
          >
            <X className="h-4 w-4" />
          </button>

          <div className="flex flex-col items-center gap-3 mb-5">
            {isKillMode ? (
              <ShieldAlert className="h-10 w-10 text-neon-red animate-neon-pulse" />
            ) : (
              <ShieldCheck className="h-10 w-10 text-neon-green" />
            )}
            <h3 className="text-lg font-bold text-text-primary">
              {isKillMode ? 'EMERGENCY STOP' : 'Reactivate Trading'}
            </h3>
          </div>

          {/* Step 1 — Are you sure? */}
          {step === 'confirm' && (
            <>
              <div className={cn(
                'mb-4 rounded-lg px-3 py-2.5 text-xs leading-relaxed',
                isKillMode ? 'bg-neon-red/10 text-neon-red/90' : 'bg-neon-green/10 text-neon-green/90',
              )}>
                {isKillMode ? (
                  <>
                    <AlertTriangle className="inline h-3.5 w-3.5 mr-1 -mt-0.5" />
                    This will <strong>halt all autonomous trading</strong> immediately. Open positions will remain until manually closed.
                  </>
                ) : (
                  'This will re-enable the autonomous trading pipeline. Confirm you intend to resume.'
                )}
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => setDialogOpen(false)}
                  disabled={submitting}
                  className="flex-1 rounded-lg py-2.5 text-sm font-medium border border-border-primary text-text-secondary hover:text-text-primary transition-colors disabled:opacity-60"
                >
                  Cancel
                </button>
                <button
                  onClick={handleAdvanceToPIN}
                  disabled={submitting}
                  className={cn(
                    'flex-1 rounded-lg py-2.5 text-sm font-bold uppercase tracking-wider transition-all disabled:opacity-60',
                    isKillMode
                      ? 'bg-neon-red/20 border border-neon-red text-neon-red hover:bg-neon-red/30'
                      : 'bg-neon-green/20 border border-neon-green text-neon-green hover:bg-neon-green/30',
                  )}
                >
                  {isKillMode ? 'Yes, Stop' : 'Reactivate'}
                </button>
              </div>
            </>
          )}

          {/* Step 2 — Enter PIN */}
          {step === 'pin' && (
            <>
              <p className="text-xs text-text-secondary text-center mb-4">
                Enter PIN to confirm.
              </p>
              <div className="mb-4">
                <input
                  ref={inputRef}
                  type="password"
                  maxLength={12}
                  value={pin}
                  onChange={(e) => { setPin(e.target.value); setPinError(null); }}
                  onKeyDown={handleKeyDown}
                  placeholder="PIN"
                  className={cn(
                    'w-full rounded-lg bg-bg-input border px-4 py-3 text-center text-lg font-mono tracking-[0.3em]',
                    'focus:outline-none transition-colors',
                    pinError
                      ? 'border-neon-red text-neon-red'
                      : 'border-border-primary text-text-primary focus:border-neon-purple/60',
                  )}
                  disabled={submitting}
                />
                {pinError && (
                  <p className="text-xs text-neon-red mt-1 text-center">{pinError}</p>
                )}
              </div>
              <button
                onClick={() => void handleConfirmPIN()}
                disabled={submitting}
                className={cn(
                  'w-full rounded-lg py-3 text-sm font-bold uppercase tracking-wider transition-all disabled:opacity-60',
                  isKillMode
                    ? 'bg-neon-red/20 border border-neon-red text-neon-red hover:bg-neon-red/30 hover:shadow-neon-red'
                    : 'bg-neon-green/20 border border-neon-green text-neon-green hover:bg-neon-green/30 hover:shadow-neon-green',
                )}
              >
                {submitting ? '...' : isKillMode ? 'CONFIRM KILL' : 'REACTIVATE'}
              </button>
            </>
          )}
        </div>
      </div>
    );
  }

  if (compact) {
    return (
      <>
        <button
          onClick={() => isKilled ? openDialog('reactivate') : openDialog('kill')}
          className={cn(
            'flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-bold uppercase transition-all',
            isKilled
              ? 'bg-neon-red/20 border border-neon-red text-neon-red shadow-neon-red'
              : 'bg-neon-red/5 border border-neon-red/40 text-neon-red hover:bg-neon-red/10 hover:shadow-neon-red animate-neon-pulse',
          )}
        >
          <ShieldAlert className="h-3.5 w-3.5" />
          {isKilled ? 'KILLED' : 'KILL'}
        </button>
        {dialogOpen && <KillDialog />}
      </>
    );
  }

  return (
    <>
      <div className="flex flex-col items-center gap-3">
        <button
          onClick={() => isKilled ? openDialog('reactivate') : openDialog('kill')}
          className={cn(
            'relative flex flex-col items-center justify-center gap-2 rounded-2xl px-8 py-6 transition-all',
            isKilled
              ? 'bg-neon-red/20 border-2 border-neon-red text-neon-red shadow-neon-red'
              : 'bg-neon-red/5 border-2 border-neon-red/40 text-neon-red hover:bg-neon-red/10 hover:shadow-neon-red animate-neon-pulse',
          )}
        >
          <ShieldAlert className="h-8 w-8" />
          <span className="text-sm font-bold uppercase tracking-widest">Emergency Stop</span>
        </button>
        {isKilled && (
          <GlowText color="red" size="xs" pulse>
            TRADING HALTED
          </GlowText>
        )}
      </div>
      {dialogOpen && <KillDialog />}
    </>
  );
}
