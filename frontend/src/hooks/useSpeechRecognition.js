import { useCallback, useEffect, useRef, useState } from 'react';

function getSpeechRecognitionCtor() {
  if (typeof window === 'undefined') return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

export function useSpeechRecognition({ locale, strings, onTranscript }) {
  const Ctor = getSpeechRecognitionCtor();
  const isSupported = Boolean(Ctor);

  const [isListening, setIsListening] = useState(false);
  const [hint, setHint] = useState('');
  const recognitionRef = useRef(null);
  const onTranscriptRef = useRef(onTranscript);

  useEffect(() => {
    onTranscriptRef.current = onTranscript;
  }, [onTranscript]);

  const stopListening = useCallback(() => {
    const instance = recognitionRef.current;
    recognitionRef.current = null;
    setIsListening(false);
    if (instance) {
      try {
        instance.stop();
      } catch {
        // Ignore already-stopped SpeechRecognition instances
      }
    }
  }, []);

  useEffect(() => {
    return () => {
      const instance = recognitionRef.current;
      recognitionRef.current = null;
      if (instance) {
        try {
          instance.abort();
        } catch {
          // Ignore teardown errors
        }
      }
    };
  }, [locale]);

  const clearHint = useCallback(() => setHint(''), []);

  const startListening = useCallback(() => {
    const Recognition = getSpeechRecognitionCtor();
    if (!Recognition) return;

    if (recognitionRef.current) {
      stopListening();
      return;
    }

    setHint('');
    const rec = new Recognition();
    rec.lang = locale || 'en-IN';
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;

    rec.onstart = () => {
      setIsListening(true);
    };

    rec.onresult = (event) => {
      let combined = '';
      for (let i = 0; i < event.results.length; i += 1) {
        combined += event.results[i][0]?.transcript || '';
      }
      if (combined.trim()) {
        onTranscriptRef.current?.(combined.trim());
      }
    };

    rec.onerror = (event) => {
      const errCode = event?.error || 'unknown';
      if (errCode === 'not-allowed' || errCode === 'service-not-allowed') {
        setHint(strings.mic_blocked || 'Microphone access is blocked. Please type your question.');
      } else if (errCode === 'no-speech') {
        setHint('No speech detected. Try again or type your question.');
      } else if (errCode === 'language-not-supported' || errCode === 'network') {
        setHint('Voice recognition is unavailable for this language. Please type your question.');
      }
      recognitionRef.current = null;
      setIsListening(false);
    };

    rec.onend = () => {
      recognitionRef.current = null;
      setIsListening(false);
    };

    recognitionRef.current = rec;
    try {
      rec.start();
    } catch {
      recognitionRef.current = null;
      setIsListening(false);
      setHint('Could not start microphone. Please type your question.');
    }
  }, [locale, stopListening, strings.mic_blocked]);

  return {
    isSupported,
    isListening,
    hint,
    clearHint,
    toggleListening: isListening ? stopListening : startListening,
    stopListening,
  };
}
