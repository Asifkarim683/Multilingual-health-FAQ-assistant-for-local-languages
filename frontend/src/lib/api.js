const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

export class ApiError extends Error {
  constructor({ status, code, message, requestId, retryAfterSeconds }) {
    super(message || 'Request failed');
    this.status = status;
    this.code = code || 'internal_error';
    this.requestId = requestId || null;
    this.retryAfterSeconds = retryAfterSeconds || 0;
  }
}

async function requestJson(path, options = {}, timeoutMs = 25000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      signal: options.signal || controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(options.headers || {}),
      },
    });
  } catch {
    clearTimeout(timer);
    throw new ApiError({ status: 0, code: 'network_error', message: 'Network unavailable' });
  }
  clearTimeout(timer);

  if (!response.ok) {
    let payload = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    const err = payload?.error || {};
    const retryAfter = Number(response.headers.get('Retry-After') || 0);
    throw new ApiError({
      status: response.status,
      code: err.code || 'internal_error',
      message: err.message || `HTTP ${response.status}`,
      requestId: err.request_id || response.headers.get('X-Request-ID'),
      retryAfterSeconds: Number.isFinite(retryAfter) ? retryAfter : 0,
    });
  }

  return response.json();
}

export function fetchLanguages(timeoutMs = 3000) {
  return requestJson('/api/languages', { method: 'GET' }, timeoutMs);
}

export function askQuestion(question, language = 'auto') {
  return requestJson('/api/ask', {
    method: 'POST',
    body: JSON.stringify({ question, language }),
  });
}

export function submitFeedback(requestId, rating, reason = null) {
  return requestJson('/api/feedback', {
    method: 'POST',
    body: JSON.stringify({ request_id: requestId, rating, reason }),
  });
}

export function fetchSources(language = '') {
  const qs = language ? `?language=${encodeURIComponent(language)}` : '';
  return requestJson(`/api/sources${qs}`, { method: 'GET' }, 10000);
}
