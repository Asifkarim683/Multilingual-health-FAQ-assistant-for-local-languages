const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

export function getAnswerAudioUrl(requestId) {
  return `${API_BASE}/api/answers/${encodeURIComponent(requestId)}/audio`;
}

export function isTtsSupportedForLanguage(languageCode, languages) {
  const entry = (languages || []).find((item) => item.code === languageCode);
  return Boolean(entry && entry.tts_available);
}

export function getRecognitionLocale(languageCode, languages) {
  const entry = (languages || []).find((item) => item.code === languageCode);
  return entry?.speech_recognition_locale || 'en-IN';
}

export function stripMarkdownForSpeech(markdown) {
  return String(markdown || '')
    .replace(/\s*\[\d+\]/g, '')
    .replace(/^#+\s*/gm, '')
    .replace(/[*_`~]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

export function findBrowserSpeechVoice(locale) {
  if (typeof window === 'undefined' || !window.speechSynthesis) {
    return null;
  }
  const voices = window.speechSynthesis.getVoices?.() || [];
  if (voices.length === 0) return null;

  const targetLower = String(locale || 'en-IN').toLowerCase();
  const baseLang = targetLower.split('-')[0];
  return (
    voices.find((v) => v.lang?.toLowerCase() === targetLower) ||
    voices.find((v) => v.lang?.toLowerCase().startsWith(`${baseLang}-`)) ||
    voices.find((v) => v.lang?.toLowerCase() === baseLang) ||
    null
  );
}
