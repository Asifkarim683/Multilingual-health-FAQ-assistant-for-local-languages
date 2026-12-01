export const SUPPORTED_LANGUAGES = ['en', 'hi', 'or', 'bn', 'te', 'ta'];

export const DEFAULT_LANGUAGE_LIST = [
  {
    code: 'en',
    name: 'English',
    native_name: 'English',
    script: 'Latin',
    font: 'Inter, system-ui, sans-serif',
    status: 'stable',
    speech_recognition_locale: 'en-IN',
    tts_available: true,
    disclaimer:
      'This assistant provides general public health information from verified sources only. It does not diagnose, prescribe, or give medication dosages. Always consult a doctor or healthcare worker for medical advice. In an emergency, call 112 or 108.',
    example_questions: [
      'What are the early warning signs and symptoms of dengue?',
      'How should Oral Rehydration Solution (ORS) be prepared for diarrhea?',
      'What is the recommended immunization schedule for an infant in the first 6 months?',
      'What dietary and lifestyle habits help control high blood pressure?',
    ],
    quick_topics: [
      { label: 'Dengue signs', question: 'What are the early warning signs and symptoms of dengue?' },
      { label: 'ORS for diarrhoea', question: 'How should Oral Rehydration Solution (ORS) be prepared for diarrhea?' },
      { label: 'Child vaccines', question: 'What is the recommended immunization schedule for an infant in the first 6 months?' },
      { label: 'Blood pressure', question: 'What dietary and lifestyle habits help control high blood pressure?' },
      { label: 'Diabetes care', question: 'What lifestyle steps help prevent and manage type 2 diabetes?' },
    ],
    ui_strings: {
      app_title: 'Multilingual Health FAQ Assistant',
      input_placeholder: 'Ask a health question (for example dengue, ORS, vaccines)...',
      send: 'Send',
      clear: 'Clear input',
      mic_start: 'Speak question',
      mic_stop: 'Stop listening',
      mic_blocked: 'Microphone access is blocked. Please type your question.',
      listen: 'Listen',
      pause: 'Pause',
      stop: 'Stop',
      thumbs_up: 'Helpful',
      thumbs_down: 'Not helpful',
      feedback_thanks: 'Thank you',
      loading: 'Searching verified guidance...',
      loading_long: 'Still working...',
      retry: 'Retry',
      error_network: 'Could not reach the server. Please check your connection and try again.',
      error_rate_limit: 'Too many requests. Please try again in a moment.',
      error_server: 'Something went wrong on the server. Please try again.',
      about_title: 'About this assistant',
      about_body:
        'This assistant answers everyday public health questions using curated documents from WHO, MoHFW, ICMR, and state health portals. It does not diagnose, prescribe, or provide medication dosages. Question text is sent to a third-party AI provider only to generate grounded answers, and no personal data or raw questions are stored.',
      sources_title: 'Verified sources',
      experimental_notice: 'This language is experimental. Please verify with a health worker.',
      simplified_notice: 'This is a simplified answer from our sources.',
      interpreted_as: 'Interpreted as',
      read_in: 'Read in',
      call_112: 'Call 112',
      call_108: 'Call 108',
    },
  },
];

export const FEEDBACK_REASONS = [
  { id: 'wrong', label: 'Wrong information' },
  { id: 'unclear', label: 'Unclear' },
  { id: 'unsafe', label: 'Unsafe' },
  { id: 'wrong_language', label: 'Wrong language' },
  { id: 'other', label: 'Other' },
];
