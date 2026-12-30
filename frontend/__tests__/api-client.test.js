import {
  __resetClientForTests,
  ApiError,
  userMessage,
  apiRequest,
  getAccessToken,
  refreshAccessToken,
  setAccessToken,
  setSessionLostHandler,
} from '@/lib/api/client';
import { authApi } from '@/lib/api';

const response = (status, data = null) => ({
  ok: status >= 200 && status < 300,
  status,
  headers: { get: () => data === null ? '' : 'application/json' },
  json: async () => data,
  text: async () => '',
});

beforeEach(() => {
  __resetClientForTests();
  global.fetch = jest.fn();
});

test('login stores the access token only in memory', async () => {
  fetch.mockResolvedValue(response(200, { access_token: 'memory-token', user: { id: '1' } }));

  const user = await authApi.login({ identifier: 'user@example.com', password: 'secret' });

  expect(user).toEqual({ id: '1' });
  expect(getAccessToken()).toBe('memory-token');
  expect(localStorage.getItem('access_token')).toBeNull();
  expect(fetch).toHaveBeenCalledWith(
    expect.stringContaining('/api/auth/login'),
    expect.objectContaining({ credentials: 'include' })
  );
});

test('refresh updates the in-memory token', async () => {
  fetch.mockResolvedValue(response(200, { access_token: 'refreshed' }));
  await refreshAccessToken();
  expect(getAccessToken()).toBe('refreshed');
});

test('simultaneous 401 responses coordinate one refresh and retry once', async () => {
  setAccessToken('expired');
  let protectedCalls = 0;
  let refreshCalls = 0;
  fetch.mockImplementation(async (url) => {
    if (url.endsWith('/api/auth/refresh')) {
      refreshCalls += 1;
      return response(200, { access_token: 'fresh' });
    }
    protectedCalls += 1;
    return protectedCalls <= 2 ? response(401, { detail: 'expired' }) : response(200, { ok: true });
  });

  const results = await Promise.all([
    apiRequest('/api/watchlist', { auth: true }),
    apiRequest('/api/diary', { auth: true }),
  ]);

  expect(results).toEqual([{ ok: true }, { ok: true }]);
  expect(refreshCalls).toBe(1);
  expect(protectedCalls).toBe(4);
});

test('failed refresh clears auth and does not recurse', async () => {
  const lost = jest.fn();
  setAccessToken('expired');
  setSessionLostHandler(lost);
  fetch.mockImplementation(async (url) =>
    url.endsWith('/api/auth/refresh')
      ? response(401, { detail: 'invalid refresh' })
      : response(401, { detail: 'expired' })
  );

  await expect(apiRequest('/api/watchlist', { auth: true })).rejects.toMatchObject({ status: 401 });

  expect(getAccessToken()).toBeNull();
  expect(lost).toHaveBeenCalledTimes(1);
  expect(fetch).toHaveBeenCalledTimes(2);
});

test('a failed retried request is not refreshed twice', async () => {
  setAccessToken('expired');
  let refreshCalls = 0;
  fetch.mockImplementation(async (url) => {
    if (url.endsWith('/api/auth/refresh')) {
      refreshCalls += 1;
      return response(200, { access_token: 'fresh' });
    }
    return response(401, { detail: 'still unauthorized' });
  });

  await expect(apiRequest('/api/watchlist', { auth: true })).rejects.toMatchObject({ status: 401 });
  expect(refreshCalls).toBe(1);
  expect(fetch).toHaveBeenCalledTimes(3);
});

test('a non-auth failure after successful refresh preserves the new session', async () => {
  const lost = jest.fn();
  setAccessToken('expired');
  setSessionLostHandler(lost);
  let protectedCalls = 0;
  fetch.mockImplementation(async (url) => {
    if (url.endsWith('/api/auth/refresh')) return response(200, { access_token: 'fresh' });
    protectedCalls += 1;
    return protectedCalls === 1
      ? response(401, { detail: 'expired' })
      : response(403, { detail: 'forbidden' });
  });
  await expect(apiRequest('/api/watchlist', { auth: true })).rejects.toMatchObject({ status: 403 });
  expect(getAccessToken()).toBe('fresh');
  expect(lost).not.toHaveBeenCalled();
});

test('reads the stable backend error envelope', async () => {
  fetch.mockResolvedValue(response(403, {
    error: { code: 'FORBIDDEN', message: 'You do not have permission', request_id: 'request-1' },
  }));

  await expect(apiRequest('/api/watchlist', { auth: false })).rejects.toMatchObject({
    status: 403,
    detail: 'You do not have permission',
  });
});
test('malformed refresh response is rejected before retrying an authenticated request', async () => {
  const lost = jest.fn();
  setAccessToken('expired');
  setSessionLostHandler(lost);
  fetch.mockImplementation(async (url) =>
    url.endsWith('/api/auth/refresh')
      ? response(200, { access_token: 123 })
      : response(401, { detail: 'expired' })
  );
  await expect(apiRequest('/api/watchlist', { auth: true })).rejects.toMatchObject({ status: 502 });
  expect(getAccessToken()).toBeNull();
  expect(lost).toHaveBeenCalledTimes(1);
  expect(fetch).toHaveBeenCalledTimes(2);
});

test('malformed login token cannot be installed in memory', async () => {
  fetch.mockResolvedValue(response(200, { user: { id: '1' } }));
  await expect(authApi.login({ identifier: 'user@example.com', password: 'secret' })).rejects.toMatchObject({ status: 502 });
  expect(getAccessToken()).toBeNull();
});

test('false JSON body is serialized instead of silently removed', async () => {
  fetch.mockResolvedValue(response(200, { ok: true }));
  await apiRequest('/example', { method: 'POST', body: false });
  expect(fetch.mock.calls[0][1].body).toBe('false');
  expect(fetch.mock.calls[0][1].headers.get('content-type')).toBe('application/json');
});

test('typed client preserves human-readable HTTP errors and safe server fallbacks', () => {
  expect(userMessage(new ApiError(401, 'Invalid authentication credentials'))).toBe('Invalid email/username or password.');
  expect(userMessage(new ApiError(403, 'forbidden'))).toBe('You do not have permission to do that.');
  expect(userMessage(new ApiError(404, 'missing'))).toBe('The requested item was not found.');
  expect(userMessage(new ApiError(429, 'limited'))).toBe('Too many requests. Please wait and try again.');
  expect(userMessage(new ApiError(503, 'sensitive internals'), 'Try again')).toBe('Try again');
  expect(userMessage(new ApiError(422, 'invalid movie'))).toBe('invalid movie');
  expect(userMessage(new Error('network'), 'Connection failed')).toBe('Connection failed');
});

test('no-content response is returned as null without reading the body', async () => {
  fetch.mockResolvedValue(response(204));
  expect(await apiRequest('/api/watchlist/1', { method: 'DELETE' })).toBeNull();
});
