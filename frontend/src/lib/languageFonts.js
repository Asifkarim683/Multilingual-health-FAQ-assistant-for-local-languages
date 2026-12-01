const INDIC_FONT_URLS = {
  hi: 'https://fonts.googleapis.com/css2?family=Noto+Sans+Devanagari:wght@400;500;600&display=swap',
  or: 'https://fonts.googleapis.com/css2?family=Noto+Sans+Oriya:wght@400;500;600&display=swap',
  bn: 'https://fonts.googleapis.com/css2?family=Noto+Sans+Bengali:wght@400;500;600&display=swap',
  te: 'https://fonts.googleapis.com/css2?family=Noto+Sans+Telugu:wght@400;500;600&display=swap',
  ta: 'https://fonts.googleapis.com/css2?family=Noto+Sans+Tamil:wght@400;500;600&display=swap',
};

export function applyActiveLanguageFont(langCode) {
  if (typeof document === 'undefined') return;
  document.documentElement.lang = langCode || 'en';

  const url = INDIC_FONT_URLS[langCode];
  if (!url) return;

  const linkId = `font-stylesheet-${langCode}`;
  if (document.getElementById(linkId)) return;

  const link = document.createElement('link');
  link.id = linkId;
  link.rel = 'stylesheet';
  link.href = url;
  document.head.appendChild(link);
}
