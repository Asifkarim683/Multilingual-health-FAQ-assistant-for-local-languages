import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { DEFAULT_LANGUAGE_LIST } from '../i18n/defaultStrings';

const MOCK_LANGUAGES = [
  DEFAULT_LANGUAGE_LIST[0],
  {
    ...DEFAULT_LANGUAGE_LIST[0],
    code: 'hi',
    name: 'Hindi',
    native_name: 'हिन्दी',
    script: 'Devanagari',
    status: 'experimental',
    example_questions: [
      'डेंगू बुखार के मुख्य लक्षण क्या हैं?',
      'ओआरएस घोल कैसे बनाएं?',
      'शिशु टीकाकरण कब होता है?',
      'हाई बीपी कैसे नियंत्रित करें?',
    ],
  },
];

function mockFetchHandlers(handlers) {
  globalThis.fetch = vi.fn(async (url, opts) => {
    const path = String(url);
    for (const [match, fn] of handlers) {
      if (path.includes(match)) {
        return fn(opts);
      }
    }
    return new Response(JSON.stringify({}), { status: 200 });
  });
}

describe('Multilingual Health FAQ Frontend', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.HTMLElement.prototype.scrollIntoView = vi.fn();
  });

  it('renders S1 home state and switches language while preserving thread and storing preference', async () => {
    mockFetchHandlers([
      ['/api/languages', () => new Response(JSON.stringify(MOCK_LANGUAGES), { status: 200 })],
      [
        '/api/ask',
        () =>
          new Response(
            JSON.stringify({
              request_id: '11111111-1111-4111-8111-111111111111',
              status: 'ok',
              generation_mode: 'extractive',
              answer:
                'Dengue causes **high fever** <script>alert(1)</script> [1].\n\n## Key Signs\n- Severe headache [1].',
              language: 'en',
              citations: [
                {
                  id: 1,
                  title: 'Dengue and severe dengue',
                  authority: 'WHO',
                  section: 'Symptoms',
                  url: 'https://www.who.int',
                },
              ],
              disclaimer: 'Informational guidance only.',
              is_experimental: false,
              corrected_query: 'What are symptoms of dengue?',
              kb_version: '2026-12-01.1',
            }),
            { status: 200 }
          ),
      ],
      ['/api/feedback', () => new Response(JSON.stringify({ status: 'stored' }), { status: 200 })],
    ]);

    render(<App />);
    await waitFor(() => {
      expect(screen.getByText('What are the early warning signs and symptoms of dengue?')).toBeInTheDocument();
    });

    // Click example question -> renders AnswerCard cleanly without executing <script>
    fireEvent.click(screen.getByText('What are the early warning signs and symptoms of dengue?'));
    await waitFor(() => {
      expect(screen.getByText(/This is a simplified answer/i)).toBeInTheDocument();
    });
    expect(document.querySelector('script')).toBeNull();
    expect(screen.getByText(/<script>alert\(1\)<\/script>/)).toBeInTheDocument();

    // Tap citation [1] -> highlights source row
    fireEvent.click(screen.getAllByLabelText('Jump to source 1')[0]);
    expect(screen.getByText('Dengue and severe dengue')).toBeInTheDocument();

    // Feedback thumbs up -> turns to Thank you & disabled
    fireEvent.click(screen.getByLabelText('Helpful'));
    await waitFor(() => {
      expect(screen.getByText('Thank you')).toBeInTheDocument();
    });

    // Switch language to Hindi -> sets html[lang="hi"], persists, keeps thread
    fireEvent.click(screen.getByLabelText(/Select language/i));
    fireEvent.click(screen.getByRole('option', { name: /हिन्दी/ }));
    expect(document.documentElement.lang).toBe('hi');
    expect(window.localStorage.getItem('health_faq_lang')).toBe('hi');
    expect(screen.getByText(/Dengue and severe dengue/)).toBeInTheDocument();
  });

  it('renders S4 emergency card, S5 refusal, S7 rate limit, and S8/S9 modals', async () => {
    let askCount = 0;
    mockFetchHandlers([
      ['/api/languages', () => new Response(JSON.stringify(MOCK_LANGUAGES), { status: 200 })],
      [
        '/api/sources',
        () =>
          new Response(
            JSON.stringify([
              {
                source_id: 'who-dengue-en-001',
                title: 'Dengue Fact Sheet',
                authority: 'WHO',
                language: 'en',
                url: 'https://www.who.int',
                retrieved_at: '2026-12-01',
                review_status: 'pending',
              },
            ]),
            { status: 200 }
          ),
      ],
      [
        '/api/ask',
        () => {
          askCount += 1;
          if (askCount === 1) {
            return new Response(
              JSON.stringify({
                request_id: '22222222-2222-4222-8222-222222222222',
                status: 'emergency',
                generation_mode: 'none',
                answer: 'Emergency chest pain alert.',
                language: 'en',
                citations: [],
                disclaimer: 'Call 112 or 108.',
                is_experimental: false,
                emergency_numbers: ['112', '108'],
                kb_version: '2026-12-01.1',
              }),
              { status: 200 }
            );
          }
          if (askCount === 2) {
            return new Response(
              JSON.stringify({
                request_id: '33333333-3333-4333-8333-333333333333',
                status: 'refused_dosage',
                generation_mode: 'none',
                answer: 'I cannot provide medication dosages.',
                language: 'en',
                citations: [],
                disclaimer: 'Consult a doctor.',
                is_experimental: false,
                kb_version: '2026-12-01.1',
              }),
              { status: 200 }
            );
          }
          return new Response(
            JSON.stringify({ error: { code: 'rate_limited', message: 'Slow down' } }),
            { status: 429, headers: { 'Retry-After': '15' } }
          );
        },
      ],
    ]);

    render(<App />);
    await waitFor(() => expect(screen.getByLabelText(/Ask a health question/i)).toBeInTheDocument());

    const input = screen.getByLabelText(/Ask a health question/i);
    fireEvent.change(input, { target: { value: 'severe chest pain' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() => expect(screen.getAllByRole('alert').length).toBeGreaterThanOrEqual(1));
    expect(screen.getAllByText('Call 112').length).toBeGreaterThanOrEqual(1);

    fireEvent.change(input, { target: { value: 'how many mg paracetamol' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() =>
      expect(screen.getByText('I cannot provide medication dosages.')).toBeInTheDocument()
    );

    fireEvent.change(input, { target: { value: 'dengue prevention' } });
    fireEvent.click(screen.getByLabelText('Send'));
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Retry \(\d+s\)/ })).toBeDisabled()
    );

    // Open About -> click Verified sources -> loads Sources modal -> Escape closes
    fireEvent.click(screen.getByLabelText('About this assistant'));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Verified sources' }));
    await waitFor(() => expect(screen.getByText('Dengue Fact Sheet')).toBeInTheDocument());
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
  });
});
