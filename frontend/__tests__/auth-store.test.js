import { authApi } from '@/lib/api';
import { refreshAccessToken } from '@/lib/api/client';
import { useAppStore } from '@/store/useAppStore';

jest.mock('@/lib/api', () => ({
  authApi: {
    login: jest.fn(),
    logout: jest.fn(),
    me: jest.fn(),
    register: jest.fn(),
  },
}));

jest.mock('@/lib/api/client', () => ({
  refreshAccessToken: jest.fn(),
}));

beforeEach(() => {
  jest.clearAllMocks();
  useAppStore.setState({ authStatus: 'unknown', user: null, profile: null });
});

test('bootstrap restores a valid refresh session', async () => {
  const user = { id: 'user-1', username: 'alice' };
  refreshAccessToken.mockResolvedValue('access');
  authApi.me.mockResolvedValue(user);

  const pending = useAppStore.getState().bootstrapAuth();
  expect(useAppStore.getState().authStatus).toBe('bootstrapping');
  await pending;

  expect(useAppStore.getState()).toMatchObject({ authStatus: 'authenticated', user, profile: user });
});

test('failed bootstrap becomes a guest session', async () => {
  refreshAccessToken.mockRejectedValue(new Error('expired'));
  await useAppStore.getState().bootstrapAuth();
  expect(authApi.me).not.toHaveBeenCalled();
  expect(useAppStore.getState()).toMatchObject({ authStatus: 'guest', user: null, profile: null });
});

test('login and logout update auth state even when logout fails', async () => {
  const user = { id: 'user-1', username: 'alice' };
  authApi.login.mockResolvedValue(user);
  authApi.logout.mockRejectedValue(new Error('offline'));
  await useAppStore.getState().login({ identifier: 'alice', password: 'secret' });
  expect(useAppStore.getState().authStatus).toBe('authenticated');
  await expect(useAppStore.getState().logout()).rejects.toThrow('offline');
  expect(useAppStore.getState()).toMatchObject({ authStatus: 'guest', user: null });
});