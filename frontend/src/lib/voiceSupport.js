const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

const SCRIPT_RANGES = [
  [0x0900, 0x097f, 'hi'],
  [0x0980, 0x09ff, 'bn'],
  [0x0b00, 0x0b7f, 'or'],
  [0x0b80, 0x0bff, 'ta'],
  [0x0c00, 0x0c7f, 'te'],
];

function normalizeBcp47(value) {
  return String(value || '')
    .trim()
    .replace(/_/g, '-')
    .toLowerCase();
}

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

export function getTtsLocale(languageCode, languages) {
  const entry = (languages || []).find((item) => item.code === languageCode);
  if (!entry || !entry.tts_available) {
    return null;
  }
  return entry.speech_recognition_locale || null;
}

export function stripMarkdownForSpeech(markdown) {
  return String(markdown || '')
    .replace(/\s*\[\d+\]/g, '')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/^#+\s*/gm, '')
    .replace(/^\s*[-*]\s+/gm, '')
    .replace(/[*_`~]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

export function doesSpeechTextMatchLanguage(text, languageCode) {
  if (!languageCode) return false;
  const clean = stripMarkdownForSpeech(text);
  if (!clean) return false;

  const counts = {};
  let latinCount = 0;
  for (const ch of clean) {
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
  if (languageCode === 'en') {
    return latinCount > 0 && (entries.length === 0 || entries[0][1] < 2);
  }
  return (counts[languageCode] || 0) >= 2 && entries[0]?.[0] === languageCode;
}

export function findBrowserSpeechVoice(locale) {
  if (typeof window === 'undefined' || !window.speechSynthesis) {
    return null;
  }
  const targetLower = normalizeBcp47(locale);
  if (!targetLower) return null;

  const voices = window.speechSynthesis.getVoices?.() || [];
  if (voices.length === 0) return null;

  const baseLang = targetLower.split('-')[0];
  if (!baseLang) return null;

  return (
    voices.find((v) => normalizeBcp47(v.lang) === targetLower) ||
    voices.find((v) => normalizeBcp47(v.lang).startsWith(`${baseLang}-`)) ||
    voices.find((v) => normalizeBcp47(v.lang) === baseLang) ||
    null
  );
}
