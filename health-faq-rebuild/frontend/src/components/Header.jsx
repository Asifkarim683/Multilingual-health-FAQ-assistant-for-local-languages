import { BookOpen, Info } from 'lucide-react';
import { LanguageSwitcher } from './LanguageSwitcher';

export function Header({
  strings,
  languages,
  activeLanguage,
  onSelectLanguage,
  onOpenAbout,
  aboutButtonRef,
}) {
  return (
    <header className="sticky top-0 z-30 h-16 bg-surface border-b border-border">
      <div className="h-full max-w-tablet lg:max-w-desktop mx-auto px-4 md:px-6 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <span className="w-9 h-9 rounded-[8px] bg-primary-soft border border-primary-border flex items-center justify-center shrink-0">
            <BookOpen size={20} strokeWidth={1.75} className="text-primary" />
          </span>
          <h1 className="text-[20px] leading-[28px] font-semibold text-text truncate">
            {strings.app_title}
          </h1>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <LanguageSwitcher
            languages={languages}
            activeLanguage={activeLanguage}
            onSelect={onSelectLanguage}
          />
          <button
            ref={aboutButtonRef}
            type="button"
            onClick={onOpenAbout}
            aria-label={strings.about_title}
            className="inline-flex items-center justify-center gap-1.5 min-w-[44px] min-h-[44px] px-2.5 rounded-[8px] border border-border bg-surface hover:bg-surface-muted text-text text-[15px] leading-[20px] font-medium transition-colors duration-150"
          >
            <Info size={20} strokeWidth={1.75} className="text-text-muted shrink-0" />
            <span className="hidden sm:inline">{strings.about_title}</span>
          </button>
        </div>
      </div>
    </header>
  );
}
