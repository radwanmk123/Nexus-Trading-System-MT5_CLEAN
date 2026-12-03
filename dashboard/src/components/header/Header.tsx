/* Header Component —With Theme Toggle Integration */
import React, { useState } from 'react';

/* Props interface */
interface HeaderProps {
  /** Balance display value */
  balance?: string | number;
  /** Optional on-click for action buttons */
  onNotificationsClick?: () => void;
  onSettingsClick?: () => void;
  /** Current theme index (0=editorial, 1=midnight, 2=emerald, 3=sandstone) */
  themeIndex?: number;
  onThemeChange?: (index: number) => void;
}

/* --- Header component --- */
export const Header: React.FC<HeaderProps> = ({
  balance,
  onNotificationsClick,
  onSettingsClick,
  themeIndex = 0,
  onThemeChange,
}) => {
  const [localThemeIndex, setLocalThemeIndex] = useState(themeIndex);

  const themes = [
    { name: 'editorial', bg: '#f5f3eb', primary: '#102e33', accent: '#bc8448' },
    { name: 'midnight', bg: '#0b1a1f', primary: '#11262c', accent: '#34c5be' },
    { name: 'emerald', bg: '#eaf2ef', primary: '#ffffff', accent: '#067a63' },
    { name: 'sandstone', bg: '#f6efe2', primary: '#2b211a', accent: '#bc8448' },
  ];

  const handleThemeChange = (index: number) => {
    setLocalThemeIndex(index);
    onThemeChange?.(index);
  };

  const theme = themes[localThemeIndex];

  return (
    <header className="ed-head" style={{ background: theme.bg }}>
      <div className="ed-head-in">
        <div className="ed-brand">
          <img
            src="/images/logo.svg"
            alt="Nexus Trader"
            width={112}
            height={36}
            style={{ objectFit: 'contain' }}
          />
          <span>
            <strong>Nexus Trader</strong>
            <small className="muted">AI-Powered Terminal</small>
          </span>
        </div>

        <div className="ed-head-actions">
          {/* Notifications button */}
          <button
            onClick={onNotificationsClick}
            className="ed-head-actions button"
            aria-label="Notifications"
            title="Notifications"
          >
            <svg
              width={14}
              height={14}
              viewBox="0 0 24 24"
              fill="currentColor"
            >
              <path d="M12 22c1.1 0 2-.9 2-2h-2v-2h2v2h-2v2h2v-2h2v2zM2 12c0-1.1.9-2 2-2h6v2H8c0 1.1.9 2 2 2zM2 6C1.6 6 1 5.6 1 5h18c0-1.1.9-2 2-2h1c1 0 2 1.2 2 2v2H4V6z" />
            </svg>
            <span className="notification-dot" />
          </button>

          {/* Settings button */}
          <button
            onClick={onSettingsClick}
            className="ed-head-actions button"
            aria-label="Settings"
            title="Settings"
          >
            <svg width={14} height={14} viewBox="0 0 24 24" fill="currentColor">
              <path d="M3 13h2v8H3v-8zm4-4h2v8h-2V9zm4 8h2v2h-2v-2zm-6 4h2v8H3v-8zm4 4h2v2h-2V7zm4 4h2v2h-2V9z" />
            </svg>
          </button>

          {/* Theme toggle buttons */}
          {themes.map((t, i) => (
            <button
              key={i}
              onClick={() => handleThemeChange(i)}
              className={`ed-head-actions button ${localThemeIndex === i ? 'active' : ''}`}
              style={{ width: 36, margin: '0 4px' }}
            >
              <span style={{ color: theme.accent }}>{t.name}</span>
            </button>
          ))}
        </div>

        {/* Balance pill */}
        <div className="ed-bal-pill">
          <span>Balance:</span>
          <span className="monospace">{balance || '—'}</span>
        </div>
      </div>
    </header>
  );
};

/* Export for use in layout/pages */
export default Header;