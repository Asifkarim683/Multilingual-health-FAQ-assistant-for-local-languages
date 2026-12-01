import { useEffect, useRef, useState } from 'react';
import { Send, X } from 'lucide-react';
import { useSpeechRecognition } from '../hooks/useSpeechRecognition';
import { MicButton } from './MicButton';
import { QuickTopicsBar } from './QuickTopicsBar';

export function Composer({
  strings,
  topics,
  speechLocale,
  isLoading,
  inlineError,
  onClearError,
  onSend,
}) {
  const [value, setValue] = useState('');
  const [isOverflowing, setIsOverflowing] = useState(false);
  const textareaRef = useRef(null);

  const {
    isSupported: micSupported,
    isListening,
    hint: micHint,
    clearHint: clearMicHint,
    toggleListening,
    stopListening,
  } = useSpeechRecognition({
    locale: speechLocale,
    strings,
    onTranscript: (spoken) => {
      setValue(spoken);
      if (inlineError) onClearError?.();
    },
  });

  const trimmedLength = value.trim().length;
  const canSend = !isLoading && trimmedLength >= 2 && value.length <= 1000;

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    const nextHeight = Math.min(el.scrollHeight, 112);
    el.style.height = `${Math.max(44, nextHeight)}px`;
    setIsOverflowing(el.scrollHeight > 112);
  }, [value]);

  const submitCurrent = async () => {
    if (!canSend) return;
    if (isListening) stopListening();
    clearMicHint();
    const textToSend = value;
    setValue('');
    const ok = await onSend(textToSend);
    if (!ok) {
      setValue(textToSend);
    } else if (typeof window !== 'undefined' && window.matchMedia?.('(pointer: fine)')?.matches) {
      textareaRef.current?.focus();
    }
  };

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      submitCurrent();
    }
  };

  const handleClear = () => {
    setValue('');
    clearMicHint();
    onClearError?.();
    textareaRef.current?.focus();
  };

  const footerNotice = inlineError || micHint;

  return (
    <div className="fixed bottom-0 inset-x-0 z-20 bg-surface border-t border-border shadow-composer">
      <div className="max-w-tablet lg:max-w-desktop mx-auto px-4 md:px-6 pt-3 pb-[max(12px,env(safe-area-inset-bottom))]">
        <QuickTopicsBar
          topics={topics}
          disabled={isLoading}
          onSelectTopic={(q) => onSend(q, { isExample: true })}
        />

        <div className="flex items-end gap-2">
          <div className="relative flex-1 flex items-center">
            <textarea
              ref={textareaRef}
              rows={1}
              value={value}
              disabled={isLoading}
              aria-label={strings.input_placeholder}
              placeholder={strings.input_placeholder}
              onChange={(e) => {
                setValue(e.target.value);
                if (inlineError) onClearError?.();
                if (micHint) clearMicHint();
              }}
              onKeyDown={handleKeyDown}
              className={`w-full min-h-[44px] max-h-[112px] py-2.5 pl-3 pr-11 rounded-[8px] border border-border bg-surface text-text placeholder:text-text-muted placeholder:truncate resize-none text-[16px] leading-[24px] disabled:bg-surface-muted ${
                isOverflowing ? 'overflow-y-auto' : 'overflow-hidden'
              }`}
            />
            {value.length > 0 && !isLoading && (
              <button
                type="button"
                onClick={handleClear}
                aria-label={strings.clear}
                className="absolute right-0 bottom-0 min-w-[44px] min-h-[44px] flex items-center justify-center rounded-[8px] text-text-muted hover:text-text transition-colors duration-150"
              >
                <X size={20} strokeWidth={1.75} />
              </button>
            )}
          </div>

          <MicButton
            isSupported={micSupported}
            isListening={isListening}
            disabled={isLoading}
            locale={speechLocale}
            strings={strings}
            onToggle={toggleListening}
          />

          <button
            type="button"
            disabled={!canSend}
            onClick={submitCurrent}
            aria-label={strings.send}
            className="min-w-[44px] min-h-[44px] px-3 rounded-[8px] bg-primary hover:bg-primary-hover disabled:opacity-45 text-white flex items-center justify-center shrink-0 transition-colors duration-150"
          >
            <Send size={20} strokeWidth={1.75} />
          </button>
        </div>

        {(footerNotice || value.length > 900) && (
          <div className="mt-1 flex items-center justify-between text-[13px] leading-[20px]">
            <span role="alert" className={inlineError ? 'text-emergency' : 'text-warning'}>
              {footerNotice}
            </span>
            {value.length > 900 && (
              <span className={value.length > 1000 ? 'text-emergency ml-auto' : 'text-text-muted ml-auto'}>
                {value.length}/1000
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
