/* PnL Bars Component —Matching ed-pnl-bars, ed-pnl-row, ed-pnl-track, ed-pnl-fill from YemenSmart NEXUS */
import React from 'react';

/* Props interface */
interface PnLBarProps {
  /** Array of PnL values (positive = profit, negative = loss) */
  values: number[];
  /** Whether to show profit bars in green, loss bars in red */
  showProfitLoss?: boolean;
  /** Whether to show the track/filled bar */
  showTrack?: boolean;
}

/* --- PnL Bars component --- */
export const PnLBars: React.FC<PnLBarProps> = ({
  values,
  showProfitLoss = true,
  showTrack = true,
}) => {
  /* Calculate total PnL */
  const totalPnL = values.reduce((sum, val) => sum + val, 0);

  /* Row component */
  const PnLRow: React.FC<{ value: number; index: number }> = ({
    value,
    index,
  }) => {
    const isProfit = value >= 0;
    const color = showProfitLoss ? (isProfit ? '#067a63' : '#9e4234') : '#17383c';
    const barFillClass = isProfit ? 'ed-pnl-fill-profitable' : 'ed-pnl-fill-loss';
    return (
      <div className="ed-pnl-row" style={{ borderColor: color }}>
        <div className="ed-pnl-track" style={{ background: color }} />
        <div className={barFillClass} style={{ width: `${Math.abs(value)}%` }} />
        <span style={{ color: '#666', fontSize: '11px' }}>
          {value >= 0 ? `+${value}` : `${value}`}
        </span>
      </div>
    );
  };

  return (
    <div className="ed-pnl-bars">
      {values.map((value, index) => <PnLRow value={value} index={index} />)}
      {showTrack && (
        <div className="ed-pnl-track" style={{ height: '6px', background: '#e4e9db' }} />
      )}
    </div>
  );
};

/* Export for use in layout/pages */
export default PnLBars;

/* Note: The actual CSS classes (.ed-pnl-bars, .ed-pnl-row, .ed-pnl-track, .ed-pnl-fill-profitable, .ed-pnl-fill-loss)
   should be styled to match the design system specifications. The structure above is derived from
   DESIGN_SYSTEM.md and provides the layout framework for P&L visualization. */