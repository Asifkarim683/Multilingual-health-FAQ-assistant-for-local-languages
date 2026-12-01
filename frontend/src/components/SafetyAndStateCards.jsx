import { useEffect, useState } from 'react';
import { Info, Phone, RotateCcw, ShieldAlert, X } from 'lucide-react';
import { QuickTopicsBar } from './QuickTopicsBar';

export function EmergencyCard({ payload, strings, onDismiss }) {
  const numbers = payload.emergency_numbers || ['112', '108'];

  return (
    <section
      role="alert"
      aria-live="assertive"
      className="rounded-[12px] bg-emergency-bg border-2 border-emergency-border p-4 space-y-3"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5">
          <ShieldAlert size={22} strokeWidth={1.75} className="text-emergency shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="text-[17px] leading-[26px] font-semibold text-emergency">
              {payload.answer}
            </p>
            <p className="text-[14px] leading-[20px] text-text">
              Go to the nearest hospital emergency department immediately.
            </p>
          </div>
        </div>
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss emergency alert"
            className="min-w-[44px] min-h-[44px] -mt-1 -mr-1 flex items-center justify-center rounded-[8px] text-emergency hover:bg-emergency-border/40 transition-colors duration-150 shrink-0"
          >
            <X size={20} strokeWidth={1.75} />
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {numbers.map((num) => (
          <a
            key={num}
            href={`tel:${num}`}
            className="min-h-[48px] px-4 rounded-[8px] bg-emergency hover:opacity-90 text-white font-medium text-[15px] leading-[20px] flex items-center justify-center gap-2 transition-opacity duration-150"
          >
            <Phone size={20} strokeWidth={1.75} />
            <span>{num === '112' ? strings.call_112 : num === '108' ? strings.call_108 : `Call ${num}`}</span>
          </a>
        ))}
      </div>
    </section>
  );
}

export function RefusalCard({ payload, activeLanguage, onSelectQuestion }) {
  const safeExamples = (activeLanguage?.example_questions || []).slice(0, 2);

  return (
    <article className="rounded-[12px] bg-warning-bg border border-warning-border p-4 space-y-3">
      <div className="flex items-start gap-2.5 text-warning">
        <Info size={20} strokeWidth={1.75} className="shrink-0 mt-0.5" />
        <p className="font-medium text-warning break-words">{payload.answer}</p>
      </div>

      {safeExamples.length > 0 && (
        <div className="space-y-2 pt-1">
          {safeExamples.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => onSelectQuestion(q, { isExample: true })}
              className="w-full min-h-[44px] px-3 py-2 text-left rounded-[8px] bg-surface border border-warning-border hover:bg-primary-soft hover:border-primary-border text-[14px] leading-[20px] text-text transition-colors duration-150"
            >
              {q}
            </button>
          ))}
        </div>
      )}

      <p className="text-[13px] leading-[20px] text-text-muted pt-2 border-t border-warning-border">
        {payload.disclaimer}
      </p>
    </article>
  );
}

export function OutOfScopeCard({ payload, activeLanguage, onSelectTopic }) {
  return (
    <article className="rounded-[12px] bg-surface border border-border p-4 space-y-3">
      <div className="flex items-start gap-2.5 text-text">
        <Info size={20} strokeWidth={1.75} className="text-text-muted shrink-0 mt-0.5" />
        <p className="break-words">{payload.answer}</p>
      </div>

      <QuickTopicsBar
        topics={activeLanguage?.quick_topics || []}
        disabled={false}
        wrap
        onSelectTopic={(q) => onSelectTopic(q, { isExample: true })}
      />

      <p className="text-[13px] leading-[20px] text-text-muted pt-2 border-t border-border">
        {payload.disclaimer}
      </p>
    </article>
  );
}

export function ErrorCard({ errorItem, strings, onRetry }) {
  const [countdown, setCountdown] = useState(
    errorItem.errorType === 'rate_limit' ? Math.max(0, errorItem.retryAfterSeconds || 0) : 0
  );

  useEffect(() => {
    if (countdown <= 0) return undefined;
    const timer = setInterval(() => {
      setCountdown((prev) => (prev > 1 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [countdown]);

  return (
    <article
      role="status"
      className="rounded-[12px] bg-surface border border-border p-4 space-y-3"
    >
      <div className="flex items-start gap-2.5">
        <Info size={20} strokeWidth={1.75} className="text-text-muted shrink-0 mt-0.5" />
        <div className="space-y-1">
          <p className="text-text">{errorItem.message}</p>
          {errorItem.errorType === 'server' && errorItem.requestId && (
            <p className="text-[13px] leading-[20px] text-text-muted">
              Request ID: {errorItem.requestId}
            </p>
          )}
        </div>
      </div>

      <button
        type="button"
        disabled={countdown > 0}
        onClick={() => onRetry(errorItem.originalQuestion, errorItem.targetLanguage)}
        className="inline-flex items-center gap-2 min-h-[44px] px-4 rounded-[8px] border border-primary text-primary hover:bg-primary-soft disabled:opacity-45 text-[15px] leading-[20px] font-medium transition-colors duration-150"
      >
        <RotateCcw size={18} strokeWidth={1.75} />
        <span>
          {countdown > 0 ? `${strings.retry} (${countdown}s)` : strings.retry}
        </span>
      </button>
    </article>
  );
}

export function LoadingSkeleton({ strings, isLongWait }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-[12px] bg-surface border border-border p-4 space-y-3"
    >
      <div className="space-y-2 animate-pulse">
        <div className="h-4 w-3/4 rounded bg-surface-muted" />
        <div className="h-4 w-full rounded bg-surface-muted" />
        <div className="h-4 w-5/6 rounded bg-surface-muted" />
      </div>
      <p className="text-[13px] leading-[20px] text-text-muted">
        {strings.loading} {isLongWait ? strings.loading_long : ''}
      </p>
    </div>
  );
}
