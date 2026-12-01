import { useEffect, useRef, useState } from 'react';
import { ChevronDown, Globe } from 'lucide-react';

export function LanguageSwitcher({ languages, activeLanguage, onSelect }) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const handleClickOutside = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`Select language (${activeLanguage.native_name})`}
        className="inline-flex items-center gap-2 min-h-[44px] px-3 rounded-[8px] border border-border bg-surface hover:bg-surface-muted text-text text-[15px] leading-[20px] font-medium transition-colors duration-150"
      >
        <Globe size={20} strokeWidth={1.75} className="text-primary shrink-0" />
        <span className="truncate max-w-[100px] sm:max-w-none">{activeLanguage.native_name}</span>
        <ChevronDown size={16} strokeWidth={1.75} className="text-text-muted shrink-0" />
      </button>

      {open && (
        <ul
          role="listbox"
          aria-label="Supported languages"
          className="absolute right-0 mt-2 w-64 rounded-[12px] border border-border bg-surface shadow-composer py-1 z-40"
        >
          {languages.map((lang) => {
            const isSelected = lang.code === activeLanguage.code;
            return (
              <li key={lang.code}>
                <button
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => {
                    onSelect(lang.code);
                    setOpen(false);
                  }}
                  className={`w-full min-h-[44px] px-3 py-2 flex items-center justify-between gap-2 text-left text-[15px] leading-[20px] transition-colors duration-150 ${
                    isSelected ? 'bg-primary-soft text-primary font-medium' : 'text-text hover:bg-surface-muted'
                  }`}
                >
                  <span className="flex flex-col">
                    <span>{lang.native_name}</span>
                    <span className="text-[13px] leading-[20px] text-text-muted font-normal">
                      {lang.name}
                    </span>
                  </span>
                  {lang.status === 'experimental' && (
                    <span className="px-2 py-0.5 rounded-full text-[13px] leading-[18px] bg-warning-bg text-warning border border-warning-border shrink-0">
                      Experimental
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
