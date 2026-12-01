import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { DEFAULT_LANGUAGE_LIST } from '../i18n/defaultStrings';

const VOICE_LANGUAGES = [
  DEFAULT_LANGUAGE_LIST[0],
  {
    ...DEFAULT_LANGUAGE_LIST[0],
    code: 'or',
    name: 'Odia',
    native_name: 'ଓଡ଼ିଆ',
    script: 'Odia',
    status: 'experimental',
    speech_recognition_locale: 'or-IN',
    tts_available: true,
    example_questions: ['ଡେଙ୍ଗୁ କଣ?', 'ଓଆରଏସ୍ କଣ?', 'ଟିକା କଣ?', 'ରକ୍ତଚାପ କଣ?'],
    ui_strings: {
      ...DEFAULT_LANGUAGE_LIST[0].ui_strings,
      listen: 'ଶୁଣନ୍ତୁ',
      pause: 'ଅଟକାନ୍ତୁ',
      stop: 'ବନ୍ଦ କରନ୍ତୁ',
    },
  },
];

describe('Phase 9 Voice & Audio Controls', () => {
  const originalSpeechRecognition = window.SpeechRecognition;
  const originalAudio = window.Audio;
  const originalSpeechSynthesis = window.speechSynthesis;
  const originalSpeechUtterance = window.SpeechSynthesisUtterance;
  const originalCreateObjectURL = URL.createObjectURL;
  const originalRevokeObjectURL = URL.revokeObjectURL;

  beforeEach(() => {
    window.localStorage.clear();
    window.HTMLElement.prototype.scrollIntoView = vi.fn();
    URL.createObjectURL = vi.fn(() => 'blob:mock-mp3');
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    window.SpeechRecognition = originalSpeechRecognition;
    window.Audio = originalAudio;
    window.speechSynthesis = originalSpeechSynthesis;
    window.SpeechSynthesisUtterance = originalSpeechUtterance;
    URL.createObjectURL = originalCreateObjectURL;
    URL.revokeObjectURL = originalRevokeObjectURL;
  });

  it('hides MicButton when SpeechRecognition is unsupported and handles supported mic states', async () => {
    delete window.SpeechRecognition;
    delete window.webkitSpeechRecognition;

    globalThis.fetch = vi.fn(async () => new Response(JSON.stringify(VOICE_LANGUAGES), { status: 200 }));

    const { unmount } = render(<App />);
    await waitFor(() => expect(screen.getByLabelText(/Ask a health question/i)).toBeInTheDocument());
    expect(screen.queryByLabelText('Speak question')).toBeNull();
    unmount();

    // Now test supported SpeechRecognition + not-allowed error
    let recInstance = null;
    class FakeSpeechRecognition {
      constructor() {
        recInstance = this;
        this.lang = '';
        this.interimResults = false;
      }
      start() {
        this.onstart?.();
      }
      stop() {
        this.onend?.();
      }
      abort() {}
    }
    window.SpeechRecognition = FakeSpeechRecognition;

    render(<App />);
    await waitFor(() => expect(screen.getByLabelText('Speak question')).toBeInTheDocument());

    fireEvent.click(screen.getByLabelText('Speak question'));
    expect(recInstance.lang).toBe('en-IN');

    act(() => {
      recInstance.onresult({
        results: [[{ transcript: 'dengue fever symptoms' }]],
      });
    });
    expect(screen.getByLabelText(/Ask a health question/i).value).toBe('dengue fever symptoms');

    act(() => {
      recInstance.onerror({ error: 'not-allowed' });
    });
    expect(
      screen.getByText('Microphone access is blocked. Please type your question.')
    ).toBeInTheDocument();
  });

  it('plays server audio for English and Odia with speed cycling, and falls back when 503', async () => {
    let askIdx = 0;
    const audioInstances = [];
    class FakeAudio {
      constructor(src) {
        this.src = src;
        this.playbackRate = 1;
        this.currentTime = 1;
        this.duration = 2;
        this.pause = vi.fn();
        this.play = vi.fn(async () => {});
        audioInstances.push(this);
      }
    }
    window.Audio = FakeAudio;

    let return503 = false;
    globalThis.fetch = vi.fn(async (url) => {
      const path = String(url);
      if (path.includes('/api/languages')) {
        return new Response(JSON.stringify(VOICE_LANGUAGES), { status: 200 });
      }
      if (path.includes('/api/ask')) {
        askIdx += 1;
        if (askIdx === 1) {
          return new Response(
            JSON.stringify({
              request_id: '11111111-1111-4111-8111-111111111111',
              status: 'ok',
              generation_mode: 'llm',
              answer: 'First answer [1].',
              language: 'en',
              citations: [{ id: 1, title: 'Doc 1', authority: 'WHO', section: null, url: 'https://www.who.int' }],
              disclaimer: 'Medical disclaimer.',
              is_experimental: false,
              kb_version: '2026-12-01.1',
            }),
            { status: 200 }
          );
        }
        if (askIdx === 2) {
          return new Response(
            JSON.stringify({
              request_id: '22222222-2222-4222-8222-222222222222',
              status: 'ok',
              generation_mode: 'llm',
              answer: 'ଓଡ଼ିଆ ଉତ୍ତର [1]।',
              language: 'or',
              citations: [{ id: 1, title: 'Doc 2', authority: 'WHO', section: null, url: 'https://www.who.int' }],
              disclaimer: 'Disclaimer',
              is_experimental: true,
              kb_version: '2026-12-01.1',
            }),
            { status: 200 }
          );
        }
        return new Response(
          JSON.stringify({
            request_id: '33333333-3333-4333-8333-333333333333',
            status: 'ok',
            generation_mode: 'llm',
            answer: 'Third answer [1].',
            language: 'en',
            citations: [{ id: 1, title: 'Doc 3', authority: 'WHO', section: null, url: 'https://www.who.int' }],
            disclaimer: 'Disclaimer',
            is_experimental: false,
            kb_version: '2026-12-01.1',
          }),
          { status: 200 }
        );
      }
      if (path.includes('/audio')) {
        if (return503) {
          return new Response(JSON.stringify({ error: { code: 'provider_unavailable', message: 'down' } }), {
            status: 503,
          });
        }
        return new Response('FAKE_MP3', {
          status: 200,
          headers: { 'Content-Type': 'audio/mpeg' },
        });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(<App />);
    await waitFor(() => expect(screen.getByLabelText(/Ask a health question/i)).toBeInTheDocument());

    // 1. English answer -> Listen shown -> plays MP3 and cycles speed 1x -> 1.25x
    const input = screen.getByLabelText(/Ask a health question/i);
    fireEvent.change(input, { target: { value: 'dengue symptoms' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() => expect(screen.getByLabelText('Listen')).toBeInTheDocument());

    fireEvent.click(screen.getByLabelText('Listen'));
    await waitFor(() => expect(screen.getByLabelText('Pause')).toBeInTheDocument());
    expect(screen.getByLabelText('Playback speed 1x')).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('Playback speed 1x'));
    expect(screen.getByLabelText('Playback speed 1.25x')).toBeInTheDocument();
    expect(audioInstances[0].playbackRate).toBe(1.25);

    // 2. Odia answer -> Listen button is now visible and plays Odia audio independently
    fireEvent.change(input, { target: { value: 'ଡେଙ୍ଗୁ ଲକ୍ଷଣ' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() => expect(screen.getByText(/ଓଡ଼ିଆ ଉତ୍ତର/)).toBeInTheDocument());
    expect(screen.getByLabelText('Listen')).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('Listen'));
    await waitFor(() => expect(screen.getAllByLabelText('Pause')).toHaveLength(1));
    expect(audioInstances[0].pause).toHaveBeenCalled();

    // 3. Third English answer with 503 backend -> falls back cleanly to Audio unavailable when no browser voice
    window.speechSynthesis = { getVoices: () => [], cancel: vi.fn() };
    return503 = true;
    fireEvent.change(input, { target: { value: 'ors hydration' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() => expect(screen.getAllByLabelText('Listen')).toHaveLength(2));

    const listenButtons = screen.getAllByLabelText('Listen');
    fireEvent.click(listenButtons[listenButtons.length - 1]);
    await waitFor(() => expect(screen.getByText('Audio unavailable')).toBeInTheDocument());
    expect(audioInstances[1].pause).toHaveBeenCalled();
  });

  it('isolates TTS strictly by language, prevents double speech fallback, and stops on language switch', async () => {
    const {
      doesSpeechTextMatchLanguage,
      findBrowserSpeechVoice,
      getTtsLocale,
    } = await import('../lib/voiceSupport');

    // Voice isolation checks: never fall back to English for other languages or missing locales
    window.speechSynthesis = {
      getVoices: () => [{ lang: 'en-IN', name: 'English India' }],
      cancel: vi.fn(),
      speak: vi.fn(),
    };
    expect(findBrowserSpeechVoice(null)).toBeNull();
    expect(findBrowserSpeechVoice('hi-IN')).toBeNull();
    expect(findBrowserSpeechVoice('or-IN')).toBeNull();
    expect(findBrowserSpeechVoice('en-IN')?.lang).toBe('en-IN');

    expect(doesSpeechTextMatchLanguage('Dengue fever signs [1].', 'en')).toBe(true);
    expect(doesSpeechTextMatchLanguage('Dengue fever signs [1].', 'hi')).toBe(false);
    expect(doesSpeechTextMatchLanguage('डेंगू बुखार के लक्षण [1]।', 'hi')).toBe(true);

    const langsWithHindi = [
      ...VOICE_LANGUAGES,
      {
        ...DEFAULT_LANGUAGE_LIST[0],
        code: 'hi',
        name: 'Hindi',
        native_name: 'हिन्दी',
        script: 'Devanagari',
        status: 'experimental',
        speech_recognition_locale: 'hi-IN',
        tts_available: true,
        ui_strings: {
          ...DEFAULT_LANGUAGE_LIST[0].ui_strings,
          listen: 'सुनें',
          pause: 'रोकें',
          stop: 'बंद करें',
        },
      },
    ];
    expect(getTtsLocale('or', langsWithHindi)).toBe('or-IN');
    expect(getTtsLocale('hi', langsWithHindi)).toBe('hi-IN');
    expect(
      getTtsLocale('ta', [{ code: 'ta', tts_available: false, speech_recognition_locale: 'ta-IN' }])
    ).toBeNull();

    // Simulate switching from playing EN MP3 to HI MP3 where clearing src fires onerror synchronously
    const speakCalls = [];
    window.speechSynthesis = {
      getVoices: () => [
        { lang: 'en-IN', name: 'English India' },
        { lang: 'hi-IN', name: 'Hindi India' },
      ],
      cancel: vi.fn(),
      speak: vi.fn((utt) => speakCalls.push(utt)),
    };
    window.SpeechSynthesisUtterance = class FakeUtterance {
      constructor(text) {
        this.text = text;
        this.lang = '';
        this.voice = null;
        this.rate = 1;
      }
    };

    const audioInstances = [];
    window.Audio = class MockAudio {
      constructor(src) {
        this._src = src;
        this.playbackRate = 1;
        this.currentTime = 0;
        this.duration = 2;
        this.pause = vi.fn();
        this.play = vi.fn(async () => {});
        audioInstances.push(this);
      }
      set src(val) {
        this._src = val;
        if (val === '' && typeof this.onerror === 'function') {
          this.onerror();
        }
      }
      get src() {
        return this._src;
      }
    };

    let askIdx = 0;
    let audioFetchCount = 0;
    let resolveSlowAudio = null;
    globalThis.fetch = vi.fn(async (url) => {
      const path = String(url);
      if (path.includes('/api/languages')) {
        return new Response(JSON.stringify(langsWithHindi), { status: 200 });
      }
      if (path.includes('/api/ask')) {
        askIdx += 1;
        if (askIdx === 1) {
          return new Response(
            JSON.stringify({
              request_id: 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
              status: 'ok',
              generation_mode: 'llm',
              answer: 'Dengue warning signs include fever [1].',
              language: 'en',
              citations: [{ id: 1, title: 'Doc 1', authority: 'WHO', section: null, url: 'https://www.who.int' }],
              disclaimer: 'Disclaimer',
              is_experimental: false,
              kb_version: '2026-12-01.1',
            }),
            { status: 200 }
          );
        }
        if (askIdx === 2) {
          return new Response(
            JSON.stringify({
              request_id: 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
              status: 'ok',
              generation_mode: 'llm',
              answer: 'डेंगू बुखार के लक्षण तेज बुखार हैं [1]।',
              language: 'hi',
              citations: [{ id: 1, title: 'Doc 2', authority: 'WHO', section: null, url: 'https://www.who.int' }],
              disclaimer: 'Disclaimer',
              is_experimental: true,
              kb_version: '2026-12-01.1',
            }),
            { status: 200 }
          );
        }
        // Card 3: Hindi tagged answer whose body fell back to English -> Listen must be hidden
        return new Response(
          JSON.stringify({
            request_id: 'cccccccc-cccc-4ccc-8ccc-cccccccccccc',
            status: 'ok',
            generation_mode: 'extractive',
            answer: 'Untranslated English fallback text [1].',
            language: 'hi',
            citations: [{ id: 1, title: 'Doc 3', authority: 'WHO', section: null, url: 'https://www.who.int' }],
            disclaimer: 'Disclaimer',
            is_experimental: true,
            kb_version: '2026-12-01.1',
          }),
          { status: 200 }
        );
      }
      if (path.includes('/audio')) {
        audioFetchCount += 1;
        if (path.includes('bbbbbbbb')) {
          return new Promise((resolve) => {
            resolveSlowAudio = () =>
              resolve(new Response('HI_MP3', { status: 200, headers: { 'Content-Type': 'audio/mpeg' } }));
          });
        }
        return new Response('EN_MP3', { status: 200, headers: { 'Content-Type': 'audio/mpeg' } });
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    render(<App />);
    await waitFor(() => expect(screen.getByLabelText(/Ask a health question/i)).toBeInTheDocument());

    const input = screen.getByLabelText(/Ask a health question/i);
    fireEvent.change(input, { target: { value: 'dengue symptoms' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() => expect(screen.getByLabelText('Listen')).toBeInTheDocument());

    fireEvent.click(screen.getByLabelText('Listen'));
    await waitFor(() => expect(screen.getByLabelText('Pause')).toBeInTheDocument());

    // Ask Hindi card and click Listen; card 1's detached onerror must NOT trigger English speech fallback
    fireEvent.change(input, { target: { value: 'डेंगू बुखार' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() => expect(screen.getAllByLabelText('Listen').length).toBe(1));

    const hiListenBtn = screen.getByLabelText('Listen');
    fireEvent.click(hiListenBtn);
    fireEvent.click(hiListenBtn); // Rapid double-click must not issue a duplicate /audio fetch
    expect(audioFetchCount).toBe(2);
    expect(speakCalls).toHaveLength(0);

    await act(async () => {
      resolveSlowAudio?.();
    });
    await waitFor(() => expect(audioInstances.length).toBe(2));
    expect(speakCalls).toHaveLength(0);

    // Switching language to Odia stops active audio cleanly
    fireEvent.click(screen.getByLabelText('Select language (English)'));
    fireEvent.click(screen.getByRole('option', { name: /ଓଡ଼ିଆ/ }));
    expect(audioInstances[1].pause).toHaveBeenCalled();
    expect(window.speechSynthesis.cancel).toHaveBeenCalled();

    // Ask untranslated English fallback card under Hindi -> Listen hidden due to script mismatch
    fireEvent.change(input, { target: { value: 'dengue fallback' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() =>
      expect(screen.getByText(/Untranslated English fallback text/)).toBeInTheDocument()
    );
    expect(screen.queryByLabelText('सुनें')).toBeNull();
  });
});
