import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { DEFAULT_LANGUAGE_LIST } from '../i18n/defaultStrings';

describe('Phase 10 Accessibility & Edge State Verification', () => {
  beforeEach(() => {
    window.localStorage.clear();
    window.HTMLElement.prototype.scrollIntoView = vi.fn();
  });

  it('traps modal focus, closes with Escape, and restores focus to About button', async () => {
    globalThis.fetch = vi.fn(async () => new Response(JSON.stringify(DEFAULT_LANGUAGE_LIST), { status: 200 }));

    render(<App />);
    const aboutBtn = await screen.findByLabelText('About this assistant');
    aboutBtn.focus();
    expect(document.activeElement).toBe(aboutBtn);

    fireEvent.click(aboutBtn);
    const dialog = screen.getByRole('dialog', { name: 'About this assistant' });
    expect(dialog).toBeInTheDocument();

    const closeBtn = screen.getByLabelText('Close modal');
    const sourcesBtn = screen.getByRole('button', { name: 'Verified sources' });

    // Wrap Tab forward from last focusable element -> first focusable element
    sourcesBtn.focus();
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: false });
    expect(document.activeElement).toBe(closeBtn);

    // Wrap Shift+Tab backward from first -> last focusable element
    closeBtn.focus();
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(sourcesBtn);

    // Escape closes and returns focus to trigger button
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(document.activeElement).toBe(aboutBtn);
  });

  it('validates composer length boundaries, Shift+Enter newline, and Clear refocus', async () => {
    globalThis.fetch = vi.fn(async (url) => {
      if (String(url).includes('/api/languages')) {
        return new Response(JSON.stringify(DEFAULT_LANGUAGE_LIST), { status: 200 });
      }
      return new Response(JSON.stringify({ error: { code: 'internal_error', message: 'boom', request_id: 'req-500-id' } }), {
        status: 500,
      });
    });

    render(<App />);
    const textarea = await screen.findByLabelText(/Ask a health question/i);
    const sendBtn = screen.getByLabelText('Send');

    // Under 2 chars -> Send disabled
    fireEvent.change(textarea, { target: { value: 'a' } });
    expect(sendBtn).toBeDisabled();

    // Shift+Enter inserts newline without submitting
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: true });
    expect(globalThis.fetch).toHaveBeenCalledTimes(1);

    // Over 900 chars displays counter; over 1000 disables Send
    fireEvent.change(textarea, { target: { value: 'a'.repeat(1001) } });
    expect(screen.getByText('1001/1000')).toBeInTheDocument();
    expect(sendBtn).toBeDisabled();

    // Clear empties input and refocuses textarea
    fireEvent.click(screen.getByLabelText('Clear input'));
    expect(textarea.value).toBe('');
    expect(document.activeElement).toBe(textarea);

    // HTTP 500 error card renders request_id and Retry button
    fireEvent.change(textarea, { target: { value: 'dengue fever' } });
    expect(sendBtn).not.toBeDisabled();
    fireEvent.click(sendBtn);

    await waitFor(() => expect(screen.getByText(/Request ID: req-500-id/)).toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('recovers from simulated offline network failure when Retry is clicked', async () => {
    let offline = true;
    globalThis.fetch = vi.fn(async (url) => {
      if (String(url).includes('/api/languages')) {
        return new Response(JSON.stringify(DEFAULT_LANGUAGE_LIST), { status: 200 });
      }
      if (offline) {
        throw new TypeError('Failed to fetch');
      }
      return new Response(
        JSON.stringify({
          request_id: '44444444-4444-4444-8444-444444444444',
          status: 'ok',
          generation_mode: 'llm',
          answer: 'Recovered answer from verified source [1].',
          language: 'en',
          citations: [
            {
              id: 1,
              title: 'Dengue Fact Sheet',
              authority: 'WHO',
              section: null,
              url: 'https://www.who.int',
            },
          ],
          disclaimer: 'Medical disclaimer.',
          is_experimental: false,
          kb_version: '2026-12-01.1',
        }),
        { status: 200 }
      );
    });

    render(<App />);
    const textarea = await screen.findByLabelText(/Ask a health question/i);
    fireEvent.change(textarea, { target: { value: 'dengue fever' } });
    fireEvent.click(screen.getByLabelText('Send'));

    await waitFor(() =>
      expect(
        screen.getByText(
          'Could not reach the server. Please check your connection and try again.'
        )
      ).toBeInTheDocument()
    );

    offline = false;
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() =>
      expect(screen.getByText(/Recovered answer from verified source/)).toBeInTheDocument()
    );
  });
});
