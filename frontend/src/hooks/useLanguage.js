import { useCallback, useEffect, useMemo, useState } from 'react';
import { DEFAULT_LANGUAGE_LIST, SUPPORTED_LANGUAGES } from '../i18n/defaultStrings';
import { fetchLanguages } from '../lib/api';
import { applyActiveLanguageFont } from '../lib/languageFonts';

const STORAGE_KEY = 'health_faq_lang';

function resolveInitialLanguage() {
  if (typeof window !== 'undefined') {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored && SUPPORTED_LANGUAGES.includes(stored)) {
      return stored;
    }
    const queryLang = new URLSearchParams(window.location.search).get('lang');
    if (queryLang && SUPPORTED_LANGUAGES.includes(queryLang)) {
      return queryLang;
    }
    const navLang = (window.navigator?.language || '').split('-')[0].toLowerCase();
    if (navLang && SUPPORTED_LANGUAGES.includes(navLang)) {
      return navLang;
    }
  }
  return 'en';
}

export function useLanguage() {
  const [languages, setLanguages] = useState(DEFAULT_LANGUAGE_LIST);
  const [activeCode, setActiveCode] = useState(resolveInitialLanguage);
  const [isReady, setIsReady] = useState(false);

  useEffect(() => {
    let active = true;
    fetchLanguages(3000)
      .then((list) => {
        if (active && Array.isArray(list) && list.length > 0) {
          setLanguages(list);
        }
      })
      .catch(() => {
        // Fall back to built-in English strings per APP_FLOW section 5.2
      })
      .finally(() => {
        if (active) setIsReady(true);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    applyActiveLanguageFont(activeCode);
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(STORAGE_KEY, activeCode);
    }
  }, [activeCode]);

  const selectLanguage = useCallback((code) => {
    if (SUPPORTED_LANGUAGES.includes(code)) {
      setActiveCode(code);
    }
  }, []);

  const activeLanguage = useMemo(() => {
    return languages.find((item) => item.code === activeCode) || languages[0] || DEFAULT_LANGUAGE_LIST[0];
  }, [languages, activeCode]);

  const strings = useMemo(() => {
    return {
      ...DEFAULT_LANGUAGE_LIST[0].ui_strings,
      ...(activeLanguage?.ui_strings || {}),
    };
  }, [activeLanguage]);

  return {
    languages,
    activeCode,
    activeLanguage,
    strings,
    isReady,
    selectLanguage,
  };
}
