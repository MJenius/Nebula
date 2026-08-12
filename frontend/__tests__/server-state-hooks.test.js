import React from 'react';
import { act, renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useDiary, useWatchlist } from '@/lib/api/hooks';
import { diaryApi, watchlistApi } from '@/lib/api';

jest.mock('@/store/useAppStore', () => ({
  useAppStore: (selector) => selector({
    user: { id: 'user-1' }, watchlist: [], diaryEntries: [],
    toggleGuestWatchlist: jest.fn(), setGuestWatchlist: jest.fn(),
    addGuestLog: jest.fn(), removeGuestLog: jest.fn(), updateGuestLog: jest.fn(),
  }),
}));
jest.mock('@/lib/api', () => ({
  watchlistApi: { list: jest.fn(), add: jest.fn(), remove: jest.fn() },
  diaryApi: { list: jest.fn(), create: jest.fn(), update: jest.fn(), remove: jest.fn() },
  watchlistItemToMovie: (item) => ({ id: item.movie_id, title: item.title }),
  diaryItemToLog: (item) => ({ id: item.movie_id, title: item.title, dbId: item.id, loggedAt: item.id }),
}));

const Wrapper = ({ children }) => {
  const [client] = React.useState(() => new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } }));
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
};

beforeEach(() => jest.clearAllMocks());

test('failed authenticated watchlist mutation leaves confirmed server state intact', async () => {
  watchlistApi.list.mockResolvedValue({ items: [{ movie_id: '7', title: 'Primer' }] });
  watchlistApi.remove.mockRejectedValue(new Error('network'));
  const { result } = renderHook(() => useWatchlist(), { wrapper: Wrapper });
  await waitFor(() => expect(result.current.items).toHaveLength(1));
  await expect(act(() => result.current.toggle(result.current.items[0]))).rejects.toThrow('network');
  expect(result.current.items).toEqual([{ id: '7', title: 'Primer' }]);
});

test('diary preserves multiple rewatches and mutates by server-created entry id', async () => {
  diaryApi.list.mockResolvedValue({ items: [
    { id: 'entry-1', movie_id: '7', title: 'Primer' },
    { id: 'entry-2', movie_id: '7', title: 'Primer' },
  ] });
  diaryApi.remove.mockResolvedValue(null);
  const { result } = renderHook(() => useDiary(), { wrapper: Wrapper });
  await waitFor(() => expect(result.current.items).toHaveLength(2));
  await act(() => result.current.remove('entry-2'));
  expect(diaryApi.remove.mock.calls[0][0]).toBe('entry-2');
});
