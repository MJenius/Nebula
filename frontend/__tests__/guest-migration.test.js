const addWatchlist = jest.fn();
const createDiary = jest.fn();

jest.mock('@/lib/api', () => ({
  watchlistApi: { add: (...args) => addWatchlist(...args) },
  diaryApi: { create: (...args) => createDiary(...args) },
}));

import { mergeGuestData } from '@/lib/api/guest';
import { useAppStore } from '@/store/useAppStore';

beforeEach(() => {
  localStorage.clear();
  addWatchlist.mockReset();
  createDiary.mockReset();
  useAppStore.getState().setGuestWatchlist([]);
  useAppStore.getState().setGuestDiary([]);
});

test('guest watchlist merges by idempotent server adds and clears successful items', async () => {
  const movies = [{ id: '1', title: 'One' }, { id: '2', title: 'Two' }];
  useAppStore.getState().setGuestWatchlist(movies);
  addWatchlist.mockResolvedValue({});

  const result = await mergeGuestData();

  expect(addWatchlist).toHaveBeenCalledTimes(2);
  expect(result.watchlistImported).toBe(2);
  expect(useAppStore.getState().watchlist).toEqual([]);
});

test('guest diary is preserved until the user explicitly imports it', async () => {
  const entries = [{ id: '1', date: '2026-08-12', loggedAt: 1 }];
  useAppStore.getState().setGuestDiary(entries);
  addWatchlist.mockResolvedValue({});

  const result = await mergeGuestData({ importDiary: false });

  expect(createDiary).not.toHaveBeenCalled();
  expect(result.diaryPreserved).toBe(1);
  expect(useAppStore.getState().diaryEntries).toEqual(entries);
});

test('failed guest imports remain local while successful entries are removed', async () => {
  const entries = [
    { id: '1', date: '2026-08-12', loggedAt: 1 },
    { id: '2', date: '2026-08-13', loggedAt: 2 },
  ];
  useAppStore.getState().setGuestDiary(entries);
  addWatchlist.mockResolvedValue({});
  createDiary.mockResolvedValueOnce({}).mockRejectedValueOnce(new Error('offline'));

  const result = await mergeGuestData({ importDiary: true });

  expect(result.diaryImported).toBe(1);
  expect(result.diaryPreserved).toBe(1);
  expect(useAppStore.getState().diaryEntries).toEqual([entries[1]]);
});
