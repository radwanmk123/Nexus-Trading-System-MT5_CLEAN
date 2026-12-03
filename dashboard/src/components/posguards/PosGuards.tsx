/* PosGuards Component —Matching ed-pos-guards from YemenSmart NEXUS */
import React from 'react';

/* Props interface */
interface PosGuardsProps {
  /** Current position: 'long', 'flat', 'short' */
  position: 'long' | 'flat' | 'short';
  /** On position change callback */
  onPositionChange?: (position: 'long' | 'flat' | 'short') => void;
}

/* --- PosGuards component --- */
export const PosGuards: React.FC<PosGuardsProps> = ({
  position,
  onPositionChange,
}) => {
  const handleChange = (newPosition: 'long' | 'flat' | 'short') => {
    onPositionChange?.(newPosition);
  };

  /* Button styling based on position */
  const buttonStyles = {
    long: { background: '#08665d', color: '#eaf2ef' },
    flat: { background: '#164c65', color: '#f5f3eb' },
    short: { background: '#9e4234', color: '#ffebd9' },
  } as {
    long: { background: string; color: string };
    flat: { background: string; color: string };
    short: { background: string; color: string };
  };

  return (
    <div className="ed-pos-guards">
      {['long', 'flat', 'short'].map((pos) => {
        const p = pos as 'long' | 'flat' | 'short';
        return (
          <button
            key={p}
            className="ed-pos-guards-btn"
            style={buttonStyles[p]}
            onClick={() => handleChange(p)}
            aria-label={p}
          >
            {p}
          </button>
        );
      })}
    </div>
  );
};

/* Export for use in layout */
export default PosGuards;

/* Note: The actual CSS class `.ed-pos-guards-btn` should be styled
   to match the design system specifications. The structure above provides
   the functional framework for position guard selection. */