declare const process: { env: { NEXT_PUBLIC_API_URL?: string } };
const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export type ApiRequestOptions = Omit<RequestInit, 'body'> & {
  body?: unknown;
  auth?: boolean;
  retry?: boolean;
};
type RawRequestOptions = Omit<ApiRequestOptions, 'auth' | 'retry'>;
type SessionLostHandler = () => void;

let accessToken: string | null = null;
let refreshPromise: Promise<string> | null = null;
let sessionLostHandler: SessionLostHandler = () => {};

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : 'Request failed');
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

function record(value: unknown): Record<string, unknown> | undefined {
  return typeof value === 'object' && value !== null
    ? value as Record<string, unknown> : undefined;
}

/** Runtime validation at the authentication trust boundary, not just a type assertion. */
export function readAccessToken(result: unknown): string {
  const token = record(result)?.access_token;
  if (typeof token !== 'string' || !token.trim()) {
    throw new ApiError(502, 'Invalid access token response');
  }
  return token;
}

export function setAccessToken(token: string | null): void {
  accessToken = token || null;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function setSessionLostHandler(handler?: SessionLostHandler | null): void {
  sessionLostHandler = handler || (() => {});
}

async function parseResponse(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  const type = response.headers.get('content-type') || '';
  return type.includes('application/json') ? response.json() : response.text();
}

async function rawRequest(path: string, options: RawRequestOptions = {}): Promise<unknown> {
  const { body, ...requestOptions } = options;
  const headers = new Headers(requestOptions.headers);
  const isFormData = body instanceof FormData;
  const hasBody = body !== undefined && body !== null;
  if (hasBody && !isFormData) headers.set('Content-Type', 'application/json');
  const response = await fetch(`${API_BASE}${path}`, {
    ...requestOptions,
    headers,
    credentials: 'include',
    body: isFormData ? body : hasBody ? JSON.stringify(body) : undefined,
  });
  const data = await parseResponse(response);
  if (!response.ok) {
    const envelope = record(data);
    throw new ApiError(response.status, record(envelope?.error)?.message || envelope?.detail || data || 'Request failed');
  }
  return data;
}

export function refreshAccessToken(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = rawRequest('/api/auth/refresh', { method: 'POST' })
      .then((result) => {
        const token = readAccessToken(result);
        setAccessToken(token);
        return token;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

/** T describes the backend contract; non-auth payloads are not runtime-decoded here. */
export async function apiRequest<T = unknown>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const { auth = false, retry = true, ...requestOptions } = options;
  const headers = new Headers(requestOptions.headers);
  if (auth && accessToken) headers.set('Authorization', `Bearer ${accessToken}`);

  try {
    return await rawRequest(path, { ...requestOptions, headers }) as T;
  } catch (error) {
    if (auth && retry && error instanceof ApiError && error.status === 401) {
      let token: string;
      try {
        token = await refreshAccessToken();
      } catch (refreshError) {
        setAccessToken(null);
        sessionLostHandler();
        throw refreshError;
      }
      headers.set('Authorization', `Bearer ${token}`);
      try {
        return await rawRequest(path, { ...requestOptions, headers }) as T;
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

export function userMessage(error: unknown, fallback = 'Something went wrong. Please try again.'): string {
  if (!(error instanceof ApiError)) return fallback;
  if (error.status === 401 && error.detail === 'Invalid authentication credentials') return 'Invalid email/username or password.';
  if (error.status === 401) return 'Your session expired. Please sign in again.';
  if (error.status === 403) return 'You do not have permission to do that.';
  if (error.status === 404) return 'The requested item was not found.';
  if (error.status === 429) return 'Too many requests. Please wait and try again.';
  if (error.status >= 500) return fallback;
  return typeof error.detail === 'string' ? error.detail : fallback;
}

export function __resetClientForTests(): void {
  accessToken = null;
  refreshPromise = null;
  sessionLostHandler = () => {};
}
