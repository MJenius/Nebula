const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

let accessToken = null;
let refreshPromise = null;
let sessionLostHandler = () => {};

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : 'Request failed');
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export function setAccessToken(token) {
  accessToken = token || null;
}

export function getAccessToken() {
  return accessToken;
}

export function setSessionLostHandler(handler) {
  sessionLostHandler = handler || (() => {});
}

async function parseResponse(response) {
  if (response.status === 204) return null;
  const type = response.headers.get('content-type') || '';
  return type.includes('application/json') ? response.json() : response.text();
}

async function rawRequest(path, options = {}) {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
    body: options.body && !(options.body instanceof FormData)
      ? JSON.stringify(options.body)
      : options.body,
  });
  const data = await parseResponse(response);
  if (!response.ok) {
    throw new ApiError(response.status, data?.error?.message || data?.detail || data || 'Request failed');
  }
  return data;
}

export function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = rawRequest('/api/auth/refresh', { method: 'POST' })
      .then((result) => {
        setAccessToken(result.access_token);
        return result.access_token;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

export async function apiRequest(path, options = {}) {
  const { auth = false, retry = true, ...requestOptions } = options;
  const headers = new Headers(requestOptions.headers);
  if (auth && accessToken) headers.set('Authorization', `Bearer ${accessToken}`);

  try {
    return await rawRequest(path, { ...requestOptions, headers });
  } catch (error) {
    if (auth && retry && error instanceof ApiError && error.status === 401) {
      let token;
      try {
        token = await refreshAccessToken();
      } catch (refreshError) {
        setAccessToken(null);
        sessionLostHandler();
        throw refreshError;
      }
      headers.set('Authorization', `Bearer ${token}`);
      try {
        return await rawRequest(path, { ...requestOptions, headers });
      } catch (retryError) {
        if (retryError instanceof ApiError && retryError.status === 401) {
          setAccessToken(null);
          sessionLostHandler();
        }
        throw retryError;
      }
    }
    throw error;
  }
}

export function userMessage(error, fallback = 'Something went wrong. Please try again.') {
  if (!(error instanceof ApiError)) return fallback;
  if (error.status === 401 && error.detail === 'Invalid authentication credentials') return 'Invalid email/username or password.';
  if (error.status === 401) return 'Your session expired. Please sign in again.';
  if (error.status === 403) return 'You do not have permission to do that.';
  if (error.status === 404) return 'The requested item was not found.';
  if (error.status === 429) return 'Too many requests. Please wait and try again.';
  if (error.status >= 500) return fallback;
  return typeof error.detail === 'string' ? error.detail : fallback;
}

export function __resetClientForTests() {
  accessToken = null;
  refreshPromise = null;
  sessionLostHandler = () => {};
}
