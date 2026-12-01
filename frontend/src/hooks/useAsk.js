import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, askQuestion } from '../lib/api';

const SCRIPT_RANGES = [
  [0x0900, 0x097f, 'hi'],
  [0x0980, 0x09ff, 'bn'],
  [0x0b00, 0x0b7f, 'or'],
  [0x0b80, 0x0bff, 'ta'],
  [0x0c00, 0x0c7f, 'te'],
];

export function detectClientScript(text) {
  const counts = {};
  let latinCount = 0;
  for (const ch of text || '') {
    const cp = ch.codePointAt(0);
    let matched = false;
    for (const [start, end, code] of SCRIPT_RANGES) {
      if (cp >= start && cp <= end) {
        counts[code] = (counts[code] || 0) + 1;
        matched = true;
        break;
      }
    }
    if (!matched && ((cp >= 65 && cp <= 90) || (cp >= 97 && cp <= 122))) {
      latinCount += 1;
    }
  }
  const entries = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  if (entries.length > 0 && entries[0][1] >= 2) {
    return entries[0][0];
  }
  if (latinCount >= 4 && entries.length === 0) {
    return 'en';
  }
  return null;
}

function makeMessageId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `msg-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`;
}

export function useAsk({ activeLanguage, strings }) {
  const [messages, setMessages] = useState([]);
  const [pinnedEmergency, setPinnedEmergency] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isLongWait, setIsLongWait] = useState(false);
  const [inlineError, setInlineError] = useState('');

  const exampleCacheRef = useRef(new Map());
  const timerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const dismissEmergency = useCallback(() => {
    setPinnedEmergency(null);
  }, []);

  const sendQuestion = useCallback(
    async (rawText, { targetLanguage = activeLanguage.code, isExample = false } = {}) => {
      const trimmed = String(rawText || '').trim();
      if (trimmed.length < 2) {
        setInlineError('Please enter at least 2 characters.');
        return false;
      }
      if (trimmed.length > 1000) {
        setInlineError('Question cannot exceed 1000 characters.');
        return false;
      }

      setInlineError('');
      const userMsgId = makeMessageId();
      setMessages((prev) => [
        ...prev,
        { id: userMsgId, role: 'user', text: trimmed, language: targetLanguage },
      ]);

      const detectedScript = detectClientScript(trimmed);
      const suggestedLanguage =
        detectedScript && detectedScript !== targetLanguage ? detectedScript : null;

      const cacheKey = `${targetLanguage}::${trimmed.toLowerCase()}`;
      if (isExample && exampleCacheRef.current.has(cacheKey)) {
        const cachedPayload = exampleCacheRef.current.get(cacheKey);
        setMessages((prev) => [
          ...prev,
          {
            id: makeMessageId(),
            role: 'assistant',
            payload: cachedPayload,
            questionText: trimmed,
            suggestedLanguage,
          },
        ]);
        return true;
      }

      setIsLoading(true);
      setIsLongWait(false);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => setIsLongWait(true), 8000);

      try {
        const payload = await askQuestion(trimmed, targetLanguage);
        if (payload.status === 'emergency') {
          setPinnedEmergency(payload);
        }
        if (isExample && payload.status === 'ok') {
          exampleCacheRef.current.set(cacheKey, payload);
        }
        setMessages((prev) => [
          ...prev,
          {
            id: makeMessageId(),
            role: 'assistant',
            payload,
            questionText: trimmed,
            suggestedLanguage,
          },
        ]);
        return true;
      } catch (err) {
        if (err instanceof ApiError && err.status === 422) {
          setInlineError(err.message);
          return false;
        }
        const errorType =
          err instanceof ApiError && err.status === 429
            ? 'rate_limit'
            : err instanceof ApiError && err.status >= 500
              ? 'server'
              : 'network';
        const fallbackMsg =
          errorType === 'rate_limit'
            ? strings.error_rate_limit
            : errorType === 'server'
              ? strings.error_server
              : strings.error_network;

        setMessages((prev) => [
          ...prev,
          {
            id: makeMessageId(),
            role: 'error',
            errorType,
            message: fallbackMsg,
            requestId: err instanceof ApiError ? err.requestId : null,
            retryAfterSeconds: err instanceof ApiError ? err.retryAfterSeconds : 0,
            originalQuestion: trimmed,
            targetLanguage,
          },
        ]);
        return false;
      } finally {
        if (timerRef.current) {
          clearTimeout(timerRef.current);
          timerRef.current = null;
        }
        setIsLoading(false);
        setIsLongWait(false);
      }
    },
    [activeLanguage.code, strings]
  );

  return {
    messages,
    pinnedEmergency,
    isLoading,
    isLongWait,
    inlineError,
    setInlineError,
    dismissEmergency,
    sendQuestion,
  };
}
