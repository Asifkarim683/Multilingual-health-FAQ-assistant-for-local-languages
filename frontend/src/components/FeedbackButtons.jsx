import { useState } from 'react';
import { ThumbsDown, ThumbsUp } from 'lucide-react';
import { FEEDBACK_REASONS } from '../i18n/defaultStrings';
import { submitFeedback } from '../lib/api';

export function FeedbackButtons({ requestId, strings }) {
  const [selected, setSelected] = useState(null);
  const [showReasons, setShowReasons] = useState(false);
  const [pending, setPending] = useState(false);

  const sendRating = async (rating, reason = null) => {
    setPending(true);
    try {
      await submitFeedback(requestId, rating, reason);
    } catch {
      // Non-blocking feedback errors resolve cleanly without breaking reading flow
    } finally {
      setSelected(rating);
      setShowReasons(false);
      setPending(false);
    }
  };

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2 flex-wrap">
        <button
          type="button"
          disabled={selected !== null || pending}
          onClick={() => sendRating('up')}
          aria-label={strings.thumbs_up}
          className={`inline-flex items-center gap-1.5 min-h-[44px] px-3 rounded-[8px] border text-[14px] leading-[20px] font-medium transition-colors duration-150 ${
            selected === 'up'
              ? 'bg-primary-soft border-primary-border text-success'
              : 'border-border bg-surface text-text-muted hover:bg-surface-muted hover:text-text disabled:opacity-50'
          }`}
        >
          <ThumbsUp size={18} strokeWidth={1.75} />
          <span>{selected === 'up' ? strings.feedback_thanks : strings.thumbs_up}</span>
        </button>

        <button
          type="button"
          disabled={selected !== null || pending}
          onClick={() => setShowReasons(true)}
          aria-label={strings.thumbs_down}
          className={`inline-flex items-center gap-1.5 min-h-[44px] px-3 rounded-[8px] border text-[14px] leading-[20px] font-medium transition-colors duration-150 ${
            selected === 'down'
              ? 'bg-surface-muted border-border text-success'
              : 'border-border bg-surface text-text-muted hover:bg-surface-muted hover:text-text disabled:opacity-50'
          }`}
        >
          <ThumbsDown size={18} strokeWidth={1.75} />
          <span>{selected === 'down' ? strings.feedback_thanks : strings.thumbs_down}</span>
        </button>
      </div>

      {showReasons && selected === null && (
        <div className="flex items-center gap-2 flex-wrap pt-1" role="group" aria-label="Feedback reason">
          {FEEDBACK_REASONS.map((reason) => (
            <button
              key={reason.id}
              type="button"
              disabled={pending}
              onClick={() => sendRating('down', reason.id)}
              className="h-9 px-3 rounded-full bg-surface-muted hover:bg-primary-soft border border-border hover:border-primary-border text-[13px] leading-[18px] text-text transition-colors duration-150"
            >
              {reason.label}
            </button>
          ))}
          <button
            type="button"
            disabled={pending}
            onClick={() => sendRating('down', null)}
            className="h-9 px-3 rounded-full text-[13px] leading-[18px] text-text-muted hover:text-text"
          >
            Dismiss
          </button>
        </div>
      )}
    </div>
  );
}
