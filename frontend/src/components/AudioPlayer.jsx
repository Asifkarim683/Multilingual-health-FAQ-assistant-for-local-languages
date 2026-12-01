import { Pause, Square, Volume2 } from 'lucide-react';
import { useAudioPlayer } from '../hooks/useAudio';

export function AudioPlayer({ requestId, answerText, language, locale, ttsSupported, strings }) {
  const {
    status,
    speed,
    progress,
    play,
    pause,
    stop,
    cycleSpeed,
  } = useAudioPlayer(requestId);

  if (!ttsSupported || !locale) return null;

  if (status === 'unavailable') {
    return (
      <span className="inline-flex items-center min-h-[44px] px-2 text-[13px] leading-[20px] text-text-muted">
        Audio unavailable
      </span>
    );
  }

  if (status === 'idle' || status === 'loading') {
    const loading = status === 'loading';
    return (
      <button
        type="button"
        disabled={loading}
        onClick={() => play({ requestId, answerText, language, locale, ttsSupported })}
        aria-label={strings.listen}
        className="inline-flex items-center gap-1.5 min-h-[44px] px-3 rounded-[8px] border border-border bg-surface hover:bg-surface-muted text-text-muted hover:text-text disabled:opacity-60 text-[14px] leading-[20px] font-medium transition-colors duration-150"
      >
        {loading ? (
          <span
            aria-hidden="true"
            className="w-4 h-4 rounded-full border-2 border-primary border-t-transparent animate-spin"
          />
        ) : (
          <Volume2 size={18} strokeWidth={1.75} />
        )}
        <span>{strings.listen}</span>
      </button>
    );
  }

  return (
    <div
      className="inline-flex items-center gap-1.5 rounded-[8px] border border-primary-border bg-primary-soft px-2 py-1"
      role="group"
      aria-label="Audio playback controls"
    >
      <button
        type="button"
        onClick={() =>
          status === 'playing'
            ? pause()
            : play({ requestId, answerText, language, locale, ttsSupported })
        }
        aria-label={status === 'playing' ? strings.pause : strings.listen}
        className="min-w-[44px] min-h-[36px] flex items-center justify-center rounded-[8px] text-primary hover:bg-surface transition-colors duration-150"
      >
        {status === 'playing' ? (
          <Pause size={18} strokeWidth={1.75} />
        ) : (
          <Volume2 size={18} strokeWidth={1.75} />
        )}
      </button>

      <button
        type="button"
        onClick={stop}
        aria-label={strings.stop}
        className="min-w-[44px] min-h-[36px] flex items-center justify-center rounded-[8px] text-text-muted hover:bg-surface hover:text-text transition-colors duration-150"
      >
        <Square size={16} strokeWidth={1.75} />
      </button>

      <button
        type="button"
        onClick={cycleSpeed}
        aria-label={`Playback speed ${speed}x`}
        className="min-w-[44px] min-h-[36px] px-2 rounded-[8px] text-[13px] leading-[18px] font-medium text-primary hover:bg-surface transition-colors duration-150"
      >
        {speed}x
      </button>

      <div
        className="w-16 h-1.5 rounded-full bg-surface overflow-hidden"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress}
      >
        <div
          className="h-full bg-primary transition-all duration-150"
          style={{ width: `${progress}%` }}
        />
      </div>
    </div>
  );
}
