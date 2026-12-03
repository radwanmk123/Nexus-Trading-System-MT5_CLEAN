/* Ticker Wire Component —Matching ed-wire design from YemenSmart NEXUS */
import React from 'react';

/* Props interface */
interface TickerWireProps {
  /** Array of ticker items (text + optional badge color) */
  items: Array<{ text: string; urgent?: boolean }>;
  /** Scroll speed in seconds (default 42s per the design system) */
  speed?: number;
}

/* --- TickerWire component --- */
export const TickerWire: React.FC<TickerWireProps> = ({
  items,
  speed = 42,
}) => {
  /* Calculate animation duration based on speed prop */
  const animationDuration = `${speed}s`;

  /* Keyframes for the marquee animation (matching design) */
  const marqueeKeyframes = {
    from: { transform: 'translateX(0)' },
    to: { transform: `translateX(-50%)` }, /* -50% to create infinite loop */
  };

  const style = {
    animation: `edmar ${animationDuration} linear infinite`,
    whiteSpace: 'nowrap',
  };

  /* Urgent badge styling */
  const getBadgeStyle = (urgent: boolean) => {
    if (!urgent) return {};
    return {
      background: '#9e4234', /* --rust color */
      color: '#ffebd9',
      borderRadius: '999px',
      padding: '1px 5px',
      font: '700 10px/1.15 ui-monospace, monospace',
    };
  };

  return (
    <section className="ed-wire">
      <div className="ed-wire-in">
        <div className="ed-marquee" style={style}>
          {items.map((item, index) => (
            <div key={index} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, marginRight: 30 }}>
              <span>{item.text}</span>
              {item.urgent && (
                <span style={getBadgeStyle(item.urgent)}>{item.urgent}</span>
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};

/* Export for use in layout/pages */
export default TickerWire;

/* Note: The actual CSS keyframes (edmar, edmar-rtl) should be added to a global CSS file
   or the existing globals.css to ensure the animation works correctly across the app.
   The design system defines:
   @keyframes edmar { 0%,4% { transform: translateX(0) }
                          100% { transform: translateX(-50%) } }
   [dir=rtl] .ed-marquee.moving { animation-name: edmar-rtl }
   where edmar-rtl is the reverse animation.
*/