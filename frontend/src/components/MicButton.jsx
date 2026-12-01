import { Mic, MicOff } from 'lucide-react';

export function MicButton({
  isSupported,
  isListening,
  disabled,
  locale,
  strings,
  onToggle,
}) {
  if (!isSupported) return null;

  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onToggle}
      aria-label={isListening ? strings.mic_stop : strings.mic_start}
      aria-pressed={isListening}
      title={isListening ? strings.mic_stop : `${strings.mic_start} (${locale})`}
      className={`min-w-[44px] min-h-[44px] rounded-[8px] border flex items-center justify-center shrink-0 transition-colors duration-150 disabled:opacity-45 ${
        isListening
          ? 'bg-primary-soft border-primary-border text-primary'
          : 'border-border bg-surface text-text-muted hover:bg-surface-muted hover:text-text'
      }`}
    >
      {isListening ? (
        <MicOff size={20} strokeWidth={1.75} />
      ) : (
        <Mic size={20} strokeWidth={1.75} />
      )}
    </button>
  );
}
