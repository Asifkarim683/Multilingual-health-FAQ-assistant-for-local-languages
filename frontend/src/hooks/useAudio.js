import { createContext, createElement, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  doesSpeechTextMatchLanguage,
  findBrowserSpeechVoice,
  getAnswerAudioUrl,
  stripMarkdownForSpeech,
} from '../lib/voiceSupport';

export const SPEED_STEPS = [0.85, 1, 1.25];

const AudioPlaybackContext = createContext(null);

export function AudioPlaybackProvider({ activeLanguageCode = null, children }) {
  const [activeId, setActiveId] = useState(null);
  const [status, setStatus] = useState('idle'); // idle | loading | playing | paused | unavailable
  const [speed, setSpeed] = useState(1);
  const [progress, setProgress] = useState(0);

  const audioRef = useRef(null);
  const objectUrlRef = useRef(null);
  const utteranceRef = useRef(null);
  const abortControllerRef = useRef(null);
  const playbackSeqRef = useRef(0);
  const inFlightIdRef = useRef(null);
  const activeIdRef = useRef(null);
  const statusRef = useRef('idle');
  const modeRef = useRef(null);
  const speedRef = useRef(1);
  const prevLanguageRef = useRef(activeLanguageCode);

  const setPlaybackState = useCallback(({ id, nextStatus, nextMode, nextProgress }) => {
    if (id !== undefined) {
      activeIdRef.current = id;
      setActiveId(id);
    }
    if (nextStatus !== undefined) {
      statusRef.current = nextStatus;
      setStatus(nextStatus);
    }
    if (nextMode !== undefined) {
      modeRef.current = nextMode;
    }
    if (nextProgress !== undefined) {
      setProgress(nextProgress);
    }
  }, []);

  const detachAndStopMedia = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (audioRef.current) {
      const prevAudio = audioRef.current;
      audioRef.current = null;
      // Detach handlers before clearing src so browsers do not fire an async onerror fallback.
      prevAudio.ontimeupdate = null;
      prevAudio.onended = null;
      prevAudio.onerror = null;
      prevAudio.pause();
      prevAudio.src = '';
    }
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
    if (utteranceRef.current) {
      utteranceRef.current.onend = null;
      utteranceRef.current.onerror = null;
      utteranceRef.current = null;
    }
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
  }, []);

  const cleanupCurrent = useCallback(() => {
    playbackSeqRef.current += 1;
    inFlightIdRef.current = null;
    detachAndStopMedia();
  }, [detachAndStopMedia]);

  useEffect(() => cleanupCurrent, [cleanupCurrent]);

  const stop = useCallback(() => {
    cleanupCurrent();
    setPlaybackState({
      id: null,
      nextStatus: 'idle',
      nextMode: null,
      nextProgress: 0,
    });
  }, [cleanupCurrent, setPlaybackState]);

  useEffect(() => {
    if (prevLanguageRef.current !== activeLanguageCode) {
      prevLanguageRef.current = activeLanguageCode;
      stop();
    }
  }, [activeLanguageCode, stop]);

  const playWithSpeechFallback = useCallback(
    (seq, requestId, answerText, language, locale, playbackSpeed) => {
      if (seq !== playbackSeqRef.current) return;

      detachAndStopMedia();
      inFlightIdRef.current = null;

      const speakable = stripMarkdownForSpeech(answerText);
      const scriptMatches = doesSpeechTextMatchLanguage(speakable, language);
      const voice = locale && scriptMatches ? findBrowserSpeechVoice(locale) : null;

      if (!voice || !speakable || typeof window === 'undefined' || !window.SpeechSynthesisUtterance) {
        setPlaybackState({
          id: requestId,
          nextStatus: 'unavailable',
          nextMode: null,
          nextProgress: 0,
        });
        return;
      }

      const utterance = new window.SpeechSynthesisUtterance(speakable);
      utterance.voice = voice;
      utterance.lang = voice.lang || locale;
      utterance.rate = playbackSpeed;
      utterance.onend = () => {
        if (seq !== playbackSeqRef.current || utteranceRef.current !== utterance) return;
        utteranceRef.current = null;
        setPlaybackState({
          id: null,
          nextStatus: 'idle',
          nextMode: null,
          nextProgress: 0,
        });
      };
      utterance.onerror = () => {
        if (seq !== playbackSeqRef.current || utteranceRef.current !== utterance) return;
        utteranceRef.current = null;
        setPlaybackState({
          id: requestId,
          nextStatus: 'unavailable',
          nextMode: null,
          nextProgress: 0,
        });
      };

      utteranceRef.current = utterance;
      setPlaybackState({
        id: requestId,
        nextStatus: 'playing',
        nextMode: 'speech',
        nextProgress: 50,
      });
      window.speechSynthesis.speak(utterance);
    },
    [detachAndStopMedia, setPlaybackState]
  );

  const play = useCallback(
    async ({ requestId, answerText, language, locale, ttsSupported = true }) => {
      if (!ttsSupported || !language || !locale || !doesSpeechTextMatchLanguage(answerText, language)) {
        cleanupCurrent();
        setPlaybackState({
          id: requestId,
          nextStatus: 'unavailable',
          nextMode: null,
          nextProgress: 0,
        });
        return;
      }

      if (activeIdRef.current === requestId && statusRef.current === 'paused') {
        if (modeRef.current === 'mp3' && audioRef.current) {
          audioRef.current.playbackRate = speedRef.current;
          await audioRef.current.play();
          setPlaybackState({ nextStatus: 'playing' });
          return;
        }
        if (modeRef.current === 'speech' && typeof window !== 'undefined' && window.speechSynthesis) {
          window.speechSynthesis.resume();
          setPlaybackState({ nextStatus: 'playing' });
          return;
        }
      }

      if (inFlightIdRef.current === requestId && statusRef.current === 'loading') {
        return;
      }

      cleanupCurrent();
      const seq = playbackSeqRef.current;
      inFlightIdRef.current = requestId;
      setPlaybackState({
        id: requestId,
        nextStatus: 'loading',
        nextMode: null,
        nextProgress: 0,
      });

      const controller = new AbortController();
      abortControllerRef.current = controller;
      let fallbackTriggered = false;

      const triggerFallbackOnce = () => {
        if (fallbackTriggered || seq !== playbackSeqRef.current) return;
        fallbackTriggered = true;
        playWithSpeechFallback(seq, requestId, answerText, language, locale, speedRef.current);
      };

      try {
        const resp = await fetch(getAnswerAudioUrl(requestId), { signal: controller.signal });
        if (controller.signal.aborted || seq !== playbackSeqRef.current) return;
        if (!resp.ok) {
          throw new Error(`HTTP ${resp.status}`);
        }
        const blob = await resp.blob();
        if (controller.signal.aborted || seq !== playbackSeqRef.current) return;

        const objectUrl = URL.createObjectURL(blob);
        objectUrlRef.current = objectUrl;
        const audio = new window.Audio(objectUrl);
        audio.playbackRate = speedRef.current;

        audio.ontimeupdate = () => {
          if (seq !== playbackSeqRef.current || audioRef.current !== audio) return;
          if (audio.duration > 0) {
            setPlaybackState({
              nextProgress: Math.min(100, Math.round((audio.currentTime / audio.duration) * 100)),
            });
          }
        };
        audio.onended = () => {
          if (seq !== playbackSeqRef.current || audioRef.current !== audio) return;
          cleanupCurrent();
          setPlaybackState({
            id: null,
            nextStatus: 'idle',
            nextMode: null,
            nextProgress: 0,
          });
        };
        audio.onerror = () => {
          if (seq !== playbackSeqRef.current || audioRef.current !== audio) return;
          triggerFallbackOnce();
        };

        audioRef.current = audio;
        inFlightIdRef.current = null;
        setPlaybackState({
          nextMode: 'mp3',
          nextStatus: 'playing',
        });
        await audio.play();
      } catch (err) {
        if (inFlightIdRef.current === requestId) {
          inFlightIdRef.current = null;
        }
        if (err?.name === 'AbortError' || seq !== playbackSeqRef.current) return;
        triggerFallbackOnce();
      }
    },
    [cleanupCurrent, playWithSpeechFallback, setPlaybackState]
  );

  const pause = useCallback(() => {
    if (modeRef.current === 'mp3' && audioRef.current) {
      audioRef.current.pause();
      setPlaybackState({ nextStatus: 'paused' });
    } else if (modeRef.current === 'speech' && typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.pause();
      setPlaybackState({ nextStatus: 'paused' });
    }
  }, [setPlaybackState]);

  const cycleSpeed = useCallback(() => {
    const idx = SPEED_STEPS.indexOf(speedRef.current);
    const next = SPEED_STEPS[(idx + 1) % SPEED_STEPS.length];
    speedRef.current = next;
    setSpeed(next);
    if (audioRef.current) {
      audioRef.current.playbackRate = next;
    }
  }, []);

  return createElement(
    AudioPlaybackContext.Provider,
    {
      value: {
        activeId,
        status,
        speed,
        progress,
        play,
        pause,
        stop,
        cycleSpeed,
      },
    },
    children
  );
}

export function useAudioPlayer(requestId) {
  const ctx = useContext(AudioPlaybackContext);
  if (!ctx) {
    return {
      isCurrent: false,
      status: 'idle',
      speed: 1,
      progress: 0,
      play: () => {},
      pause: () => {},
      stop: () => {},
      cycleSpeed: () => {},
    };
  }
  const isCurrent = ctx.activeId === requestId;
  return {
    isCurrent,
    status: isCurrent ? ctx.status : 'idle',
    speed: ctx.speed,
    progress: isCurrent ? ctx.progress : 0,
    play: ctx.play,
    pause: ctx.pause,
    stop: ctx.stop,
    cycleSpeed: ctx.cycleSpeed,
  };
}
