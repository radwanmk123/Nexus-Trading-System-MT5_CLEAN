/* Session Bar Component —Matching ed-session-bar, ed-session-track, ed-session-seg, ed-session-now from YemenSmart NEXUS */
import React from 'react';

/* Props interface */
interface SessionBarProps {
  /** Current session date (ISO string, e.g., "2026-11-27") */
  date: string;
  /** Start hour (24h format, default 09:00) */
  startHour?: number;
  /** End hour (24h format, default 17:00) */
  endHour?: number;
  /** Whether to show "now" marker */
  showNowMarker?: boolean;
}

/* --- SessionBar component --- */
export const SessionBar: React.FC<SessionBarProps> = ({
  date,
  startHour = 9,
  endHour = 17,
  showNowMarker = true,
}) => {
  const [hours, setHours] = React.useState<number[]>([]);

  React.useEffect(() => {
    // Generate hour segments for the trading day
    const hoursRange: number[] = [];
    for (let h = startHour; h < endHour; h++) {
      hoursRange.push(h);
    }
    setHours(hoursRange);
  }, [date, startHour, endHour]);

  const segmentStyle = (hour: number) => ({
    position: 'absolute' as const,
    top: 0,
    bottom: 0,
    opacity: 0.85,
    background: hour % 2 === 0 ? '#e4e9db' : '#f0f4f8',
    transition: 'background 0.3s',
  } as const);

  const nowMarkerStyle = showNowMarker ? {
    position: 'absolute' as const,
    top: -2,
    bottom: -2,
    width: 3,
    background: '#102e33',
    boxShadow: '0 0 0 1px #fffdf7',
  } : null;

  return (
    <div className="ed-session-bar">
      <div className="ed-session-track" style={{ height: '8px', borderRadius: '99px', background: '#e4e9db', direction: 'ltr' as const, overflow: 'hidden' }}>
        {hours.map((hour) => {
          const segStyle = segmentStyle(hour);
          const isNow = showNowMarker && hour === new Date(date).getHours();
          return (
            <div
              key={hour}
              className="ed-session-seg"
              style={isNow ? { ...segStyle, ...nowMarkerStyle } : segStyle}
            />
          );
        })}
      </div>
      {showNowMarker && (
        <div className="ed-session-now" style={{ position: 'absolute' as const, top: -2, bottom: -2, width: 3, background: '#102e33', boxShadow: '0 0 0 1px #fffdf7' }} />
      )}
      <div className="ed-session-ticks" style={{ fontSize: '10px', color: '#546965', direction: 'ltr' as const }}>
        {hours.map((hour) => (
          <span key={hour} style={{ marginRight: '40px' }}>
            {hour}:00
          </span>
        ))}
      </div>
    </div>
  );
};

/* Export for use in layout/pages */
export default SessionBar;

/* Note: The actual CSS classes (.ed-session-bar, .ed-session-track, etc.) should have their styles
   defined in the existing globals.css or a dedicated sessionbar.css file to ensure the layout
   matches the design system exactly. The keyframes and component structure above are derived
   from the DESIGN_SYSTEM.md specifications. */