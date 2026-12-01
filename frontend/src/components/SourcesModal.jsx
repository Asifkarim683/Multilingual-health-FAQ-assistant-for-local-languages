import { useCallback, useEffect, useState } from 'react';
import { ExternalLink, RotateCcw } from 'lucide-react';
import { fetchSources } from '../lib/api';
import { Modal } from './Modal';

export function SourcesModal({ isOpen, languages, strings, onClose, returnFocusRef }) {
  const [filterLang, setFilterLang] = useState('');
  const [sources, setSources] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async (langCode) => {
    setLoading(true);
    setError('');
    try {
      const items = await fetchSources(langCode);
      setSources(items);
    } catch {
      setError(strings.error_network);
    } finally {
      setLoading(false);
    }
  }, [strings.error_network]);

  useEffect(() => {
    if (isOpen) {
      load(filterLang);
    }
  }, [isOpen, filterLang, load]);

  return (
    <Modal
      isOpen={isOpen}
      title={strings.sources_title}
      onClose={onClose}
      returnFocusRef={returnFocusRef}
    >
      <div className="space-y-4">
        <div className="flex items-center justify-between gap-3">
          <label htmlFor="sources-lang-filter" className="text-[14px] text-text-muted">
            Language filter
          </label>
          <select
            id="sources-lang-filter"
            value={filterLang}
            onChange={(e) => setFilterLang(e.target.value)}
            className="min-h-[44px] py-2 px-3 rounded-[8px] border border-border bg-surface text-text text-[14px] leading-[20px]"
          >
            <option value="">All languages</option>
            {languages.map((lang) => (
              <option key={lang.code} value={lang.code}>
                {lang.native_name} ({lang.name})
              </option>
            ))}
          </select>
        </div>

        {loading ? (
          <div className="space-y-2 animate-pulse" aria-live="polite">
            <div className="h-12 rounded-[8px] bg-surface-muted" />
            <div className="h-12 rounded-[8px] bg-surface-muted" />
            <div className="h-12 rounded-[8px] bg-surface-muted" />
          </div>
        ) : error ? (
          <div className="rounded-[8px] border border-border p-4 space-y-3">
            <p className="text-[14px] text-text">{error}</p>
            <button
              type="button"
              onClick={() => load(filterLang)}
              className="inline-flex items-center gap-2 min-h-[44px] px-4 rounded-[8px] border border-primary text-primary hover:bg-primary-soft text-[14px] font-medium"
            >
              <RotateCcw size={18} strokeWidth={1.75} />
              <span>{strings.retry}</span>
            </button>
          </div>
        ) : (
          <ul className="divide-y divide-border border border-border rounded-[8px]">
            {sources.map((src) => (
              <li key={src.source_id} className="p-3 flex items-start justify-between gap-3">
                <div className="min-w-0 space-y-0.5">
                  <p className="text-[14px] leading-[20px] font-medium text-text break-words">
                    {src.title}
                  </p>
                  <p className="text-[13px] leading-[20px] text-text-muted">
                    {src.authority} · {src.language.toUpperCase()} · {src.retrieved_at} · {src.review_status}
                  </p>
                </div>
                <a
                  href={src.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={`Open ${src.title}`}
                  className="min-w-[44px] min-h-[44px] -my-1 flex items-center justify-center rounded-[8px] text-primary hover:bg-primary-soft shrink-0"
                >
                  <ExternalLink size={18} strokeWidth={1.75} />
                </a>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Modal>
  );
}
