import { createContext, createElement, useCallback, useContext, useEffect, useRef, useState } from 'react';
import {
  findBrowserSpeechVoice,
  getAnswerAudioUrl,
  stripMarkdownForSpeech,
} from '../lib/voiceSupport';

export const SPEED_STEPS = [0.85, 1, 1.25];

const AudioPlaybackContext = createContext(null);

export function AudioPlaybackProvider({ children }) {
  const [activeId, setActiveId] = useState(null);
  const [status, setStatus] = useState('idle'); // idle | loading | playing | paused | unavailable
  const [speed, setSpeed] = useState(1);
  const [progress, setProgress] = useState(0);
  const [mode, setMode] = useState(null); // mp3 | speech

  const audioRef = useRef(null);
  const objectUrlRef = useRef(null);
  const utteranceRef = useRef(null);
  const abortControllerRef = useRef(null);

  const cleanupCurrent = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.src = '';
      audioRef.current = null;
    }
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    utteranceRef.current = null;
  }, []);

  useEffect(() => cleanupCurrent, [cleanupCurrent]);

  const stop = useCallback(() => {
    cleanupCurrent();
    setActiveId(null);
    setStatus('idle');
    setMode(null);
    setProgress(0);
  }, [cleanupCurrent]);

  const playWithSpeechFallback = useCallback(
    (requestId, answerText, locale, playbackSpeed) => {
      const voice = findBrowserSpeechVoice(locale);
      const speakable = stripMarkdownForSpeech(answerText);
      if (!voice || !speakable || typeof window === 'undefined' || !window.SpeechSynthesisUtterance) {
        setActiveId(requestId);
        setStatus('unavailable');
        setMode(null);
        setProgress(0);
        return;
      }

      const utterance = new window.SpeechSynthesisUtterance(speakable);
      utterance.voice = voice;
      utterance.lang = voice.lang || locale;
      utterance.rate = playbackSpeed;
      utterance.onend = () => {
        setActiveId(null);
        setStatus('idle');
        setMode(null);
        setProgress(0);
      };
      utterance.onerror = () => {
        setActiveId(requestId);
        setStatus('unavailable');
        setMode(null);
        setProgress(0);
      };

      utteranceRef.current = utterance;
      setActiveId(requestId);
      setMode('speech');
      setStatus('playing');
      setProgress(50);
      window.speechSynthesis.speak(utterance);
    },
    []
  );

  const play = useCallback(
    async ({ requestId, answerText, locale }) => {
      if (activeId === requestId && status === 'paused') {
        if (mode === 'mp3' && audioRef.current) {
          audioRef.current.playbackRate = speed;
          await audioRef.current.play();
          setStatus('playing');
          return;
        }
        if (mode === 'speech' && typeof window !== 'undefined' && window.speechSynthesis) {
          window.speechSynthesis.resume();
          setStatus('playing');
          return;
        }
      }

      cleanupCurrent();
      setActiveId(requestId);
      setStatus('loading');
      setProgress(0);
      setMode(null);

      const controller = new AbortController();
      abortControllerRef.current = controller;

      try {
        const resp = await fetch(getAnswerAudioUrl(requestId), { signal: controller.signal });
        if (!resp.ok) {
          throw new Error(`HTTP ${resp.status}`);
        }
        const blob = await resp.blob();
        if (controller.signal.aborted) return;

        const objectUrl = URL.createObjectURL(blob);
        objectUrlRef.current = objectUrl;
        const audio = new window.Audio(objectUrl);
        audio.playbackRate = speed;

        audio.ontimeupdate = () => {
          if (audio.duration > 0) {
            setProgress(Math.min(100, Math.round((audio.currentTime / audio.duration) * 100)));
          }
        };
        audio.onended = () => {
          cleanupCurrent();
          setActiveId(null);
          setStatus('idle');
          setMode(null);
          setProgress(0);
        };
        audio.onerror = () => {
          cleanupCurrent();
          playWithSpeechFallback(requestId, answerText, locale, speed);
        };

        audioRef.current = audio;
        setMode('mp3');
        setStatus('playing');
        await audio.play();
      } catch (err) {
        if (err?.name === 'AbortError') return;
        playWithSpeechFallback(requestId, answerText, locale, speed);
      }
    },
    [activeId, cleanupCurrent, mode, playWithSpeechFallback, speed, status]
  );

  const pause = useCallback(() => {
    if (mode === 'mp3' && audioRef.current) {
      audioRef.current.pause();
      setStatus('paused');
    } else if (mode === 'speech' && typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.pause();
      setStatus('paused');
    }
  }, [mode]);

  const cycleSpeed = useCallback(() => {
    const idx = SPEED_STEPS.indexOf(speed);
    const next = SPEED_STEPS[(idx + 1) % SPEED_STEPS.length];
    setSpeed(next);
    if (audioRef.current) {
      audioRef.current.playbackRate = next;
    }
  }, [speed]);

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
