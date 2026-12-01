import { useCallback, useRef, useState } from 'react';
import { Info } from 'lucide-react';
import { parseInlineSegments, parseMarkdownBlocks } from '../lib/markdown';
import {
  doesSpeechTextMatchLanguage,
  getTtsLocale,
  isTtsSupportedForLanguage,
} from '../lib/voiceSupport';
import { AudioPlayer } from './AudioPlayer';
import { CitationList } from './CitationList';
import { FeedbackButtons } from './FeedbackButtons';

export function AnswerCard({
  payload,
  questionText,
  suggestedLanguage,
  languages,
  strings,
  onReAskInLanguage,
}) {
  const [highlightedId, setHighlightedId] = useState(null);
  const rowRefs = useRef(new Map());

  const registerRowRef = useCallback((id, node) => {
    if (node) rowRefs.current.set(id, node);
    else rowRefs.current.delete(id);
  }, []);

  const handleCitationTap = (id) => {
    setHighlightedId(id);
    const target = rowRefs.current.get(id);
    if (target && typeof target.scrollIntoView === 'function') {
      target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  const renderSegments = (text, keyPrefix) =>
    parseInlineSegments(text).map((seg, idx) => {
      if (seg.type === 'bold') {
        return <strong key={`${keyPrefix}-${idx}`} className="font-semibold">{seg.value}</strong>;
      }
      if (seg.type === 'citation') {
        return (
          <button
            key={`${keyPrefix}-${idx}`}
            type="button"
            onClick={() => handleCitationTap(seg.id)}
            aria-label={`Jump to source ${seg.id}`}
            className="inline-flex items-center justify-center align-baseline ml-1 mr-0 min-w-[20px] h-5 px-1.5 rounded-full bg-primary-soft text-primary border border-primary-border text-[13px] leading-[18px] font-medium hover:bg-primary hover:text-white transition-colors duration-150"
          >
            {seg.id}
          </button>
        );
      }
      return <span key={`${keyPrefix}-${idx}`}>{seg.value}</span>;
    });

  const blocks = parseMarkdownBlocks(payload.answer);
  const suggestedLangObj = suggestedLanguage
    ? languages.find((l) => l.code === suggestedLanguage)
    : null;
  const readInLanguages = languages.filter((l) => l.code !== payload.language);
  const ttsLocale = getTtsLocale(payload.language, languages);
  const ttsSupported =
    isTtsSupportedForLanguage(payload.language, languages) &&
    Boolean(ttsLocale) &&
    doesSpeechTextMatchLanguage(payload.answer, payload.language);

  return (
    <article className="rounded-[12px] bg-surface border border-border p-4 space-y-3">
      {payload.is_experimental && (
        <div className="rounded-[8px] bg-warning-bg border border-warning-border px-3 py-2 flex items-start gap-2 text-[13px] leading-[20px] text-warning">
          <Info size={18} strokeWidth={1.75} className="shrink-0 mt-0.5" />
          <span>{strings.experimental_notice}</span>
        </div>
      )}

      {payload.generation_mode === 'extractive' && (
        <div className="rounded-[8px] bg-surface-muted border border-border px-3 py-2 flex items-start gap-2 text-[13px] leading-[20px] text-text-muted">
          <Info size={18} strokeWidth={1.75} className="shrink-0 mt-0.5" />
          <span>{strings.simplified_notice}</span>
        </div>
      )}

      {payload.corrected_query && (
        <p className="text-[13px] leading-[20px] text-text-muted">
          <span className="font-medium text-text">{strings.interpreted_as}:</span>{' '}
          {payload.corrected_query}
        </p>
      )}

      {suggestedLangObj && questionText && (
        <div>
          <button
            type="button"
            onClick={() => onReAskInLanguage(questionText, suggestedLangObj.code, true)}
            className="inline-flex items-center gap-1.5 min-h-[36px] px-3 rounded-full bg-primary-soft border border-primary-border text-primary text-[13px] leading-[20px] font-medium hover:bg-primary hover:text-white transition-colors duration-150"
          >
            <span>Answer in {suggestedLangObj.native_name}</span>
          </button>
        </div>
      )}

      <div className="space-y-3 text-text">
        {blocks.map((block, bIdx) => {
          if (block.type === 'heading') {
            return (
              <h2
                key={bIdx}
                className="text-[17px] leading-[26px] font-semibold text-primary pt-1"
              >
                {block.text}
              </h2>
            );
          }
          if (block.type === 'ul') {
            return (
              <ul key={bIdx} className="space-y-2 pl-1">
                {block.items.map((item, iIdx) => (
                  <li key={iIdx} className="flex items-start gap-2.5">
                    <span
                      aria-hidden="true"
                      className="w-1.5 h-1.5 rounded-full bg-primary mt-2.5 shrink-0"
                    />
                    <span className="min-w-0 break-words">
                      {renderSegments(item, `${bIdx}-${iIdx}`)}
                    </span>
                  </li>
                ))}
              </ul>
            );
          }
          if (block.type === 'ol') {
            return (
              <ol key={bIdx} className="list-decimal list-inside space-y-2">
                {block.items.map((item, iIdx) => (
                  <li key={iIdx} className="break-words">
                    {renderSegments(item, `${bIdx}-${iIdx}`)}
                  </li>
                ))}
              </ol>
            );
          }
          return (
            <p key={bIdx} className="break-words">
              {renderSegments(block.text, `${bIdx}`)}
            </p>
          );
        })}
      </div>

      <CitationList
        citations={payload.citations}
        highlightedId={highlightedId}
        registerRowRef={registerRowRef}
      />

      <p className="text-[13px] leading-[20px] text-text-muted pt-2 border-t border-border">
        {payload.disclaimer}
      </p>

      <div className="pt-1 flex flex-col gap-3">
        {questionText && readInLanguages.length > 0 && (
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-[13px] leading-[20px] text-text-muted">{strings.read_in}:</span>
            {readInLanguages.map((lang) => (
              <button
                key={lang.code}
                type="button"
                onClick={() => onReAskInLanguage(questionText, lang.code, true)}
                className="h-8 px-2.5 rounded-full bg-surface-muted hover:bg-primary-soft border border-border hover:border-primary-border text-[13px] leading-[18px] text-text transition-colors duration-150"
              >
                {lang.native_name}
              </button>
            ))}
          </div>
        )}

        <div className="flex items-start justify-between gap-2 flex-wrap">
          <AudioPlayer
            requestId={payload.request_id}
            answerText={payload.answer}
            language={payload.language}
            locale={ttsLocale}
            ttsSupported={ttsSupported}
            strings={strings}
          />
          <FeedbackButtons requestId={payload.request_id} strings={strings} />
        </div>
      </div>
    </article>
  );
}
