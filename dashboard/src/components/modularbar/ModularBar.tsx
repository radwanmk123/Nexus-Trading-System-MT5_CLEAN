/* Modular Bar Component —Matching ed-modbar design from YemenSmart NEXUS */
import React from 'react';

/* Props interface */
interface ModularBarProps {
  /** Array of module labels */
  modules: string[];
  /** Selected/active module index */
  activeIndex?: number;
  /** On module select callback */
  onSelect?: (index: number) => void;
  /** Additional metadata to display on the right */
  meta?: string;
}

/* --- ModularBar component --- */
export const ModularBar: React.FC<ModularBarProps> = ({
  modules,
  activeIndex = 0,
  onSelect,
  meta,
}) => {
  return (
    <div className="ed-modbar">
      <div className="ed-modbar-in">
        <div className="ed-modlist">
          {modules.map((mod, index) => (
            <button
              key={index}
              className={`ed-modbtn ${activeIndex === index ? 'active' : ''}`}
              onClick={() => onSelect?.(index)}
              style={{ flex: '1 1 calc(25% - 3px)' }} /* 4 buttons per row max */
            >
              {mod}
            </button>
          ))}
        </div>
        {/* Metadata on the right side */}
        {meta && (
          <div className="ed-modmeta" style={{ maxWidth: '265px' }}>
            <span>{meta}</span>
          </div>
        )}
      </div>
    </div>
  );
};

/* Export for use in layout */
export default ModularBar;

/* Sub-component styles are handled via CSS classes defined in globals.css
   or can be added to a dedicated modularbar.css file if needed. */