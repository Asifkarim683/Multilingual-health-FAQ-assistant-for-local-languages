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
    tts_available: false,
    example_questions: ['ଡେଙ୍ଗୁ କଣ?', 'ଓଆରଏସ୍ କଣ?', 'ଟିକା କଣ?', 'ରକ୍ତଚାପ କଣ?'],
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

  it('hides Listen for Odia, plays server MP3 with speed cycling, and falls back when 503', async () => {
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

    // 2. Odia answer -> Listen hidden (still only 0 Listen buttons on card 2, Pause only on card 1)
    fireEvent.change(input, { target: { value: 'ଡେଙ୍ଗୁ ଲକ୍ଷଣ' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() => expect(screen.getByText(/ଓଡ଼ିଆ ଉତ୍ତର/)).toBeInTheDocument());
    expect(screen.queryByLabelText('Listen')).toBeNull();

    // 3. Third English answer with 503 backend -> falls back cleanly to Audio unavailable when no browser voice
    window.speechSynthesis = { getVoices: () => [], cancel: vi.fn() };
    return503 = true;
    fireEvent.change(input, { target: { value: 'ors hydration' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() => expect(screen.getByLabelText('Listen')).toBeInTheDocument());

    fireEvent.click(screen.getByLabelText('Listen'));
    await waitFor(() => expect(screen.getByText('Audio unavailable')).toBeInTheDocument());
    expect(audioInstances[0].pause).toHaveBeenCalled();
  });
});
