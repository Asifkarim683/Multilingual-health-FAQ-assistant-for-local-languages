import { ExternalLink } from 'lucide-react';

export function CitationList({ citations, highlightedId, registerRowRef }) {
  if (!citations || citations.length === 0) return null;

  return (
    <div className="mt-4 space-y-2">
      {citations.map((cit) => {
        const isHighlighted = highlightedId === cit.id;
        return (
          <div
            key={cit.id}
            ref={(node) => registerRowRef?.(cit.id, node)}
            tabIndex={-1}
            className={`rounded-[8px] border p-2.5 flex items-start justify-between gap-3 transition-colors duration-150 ${
              isHighlighted
                ? 'bg-primary-soft border-primary-border'
                : 'bg-bg border-border'
            }`}
          >
            <div className="flex items-start gap-2.5 min-w-0">
              <span className="inline-flex items-center justify-center min-w-[24px] h-6 px-1.5 rounded-full bg-primary-soft text-primary border border-primary-border text-[13px] leading-[18px] font-medium shrink-0">
                {cit.id}
              </span>
              <div className="min-w-0">
                <p className="text-[14px] leading-[20px] font-medium text-text break-words">
                  {cit.title}
                </p>
                <p className="text-[13px] leading-[20px] text-text-muted">
                  {cit.authority}
                  {cit.section ? ` · ${cit.section}` : ''}
                </p>
              </div>
            </div>

            <a
              href={cit.url}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={`Open source: ${cit.title}`}
              className="min-w-[44px] min-h-[44px] -my-2 -mr-1.5 flex items-center justify-center rounded-[8px] text-primary hover:bg-primary-soft transition-colors duration-150 shrink-0"
            >
              <ExternalLink size={18} strokeWidth={1.75} />
            </a>
          </div>
        );
      })}
    </div>
  );
}
