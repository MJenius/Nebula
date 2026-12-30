'use client';

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { diaryApi, diaryItemToLog, watchlistApi, watchlistItemToMovie } from './index';
import { useAppStore } from '@/store/useAppStore';
import type { DiaryChanges, DiaryItem, DiaryLog, MovieView, WatchlistItem } from './types';
import type { GuestDiaryEntry } from '@/store/useAppStore';

export function useWatchlist() {
  const user = useAppStore((state) => state.user);
  const guestItems = useAppStore((state) => state.watchlist);
  const toggleGuest = useAppStore((state) => state.toggleGuestWatchlist);
  const setGuest = useAppStore((state) => state.setGuestWatchlist);
  const queryClient = useQueryClient();
  const query = useQuery<MovieView[]>({
    queryKey: ['watchlist'],
    queryFn: async () => (await watchlistApi.list()).items.map(watchlistItemToMovie),
    enabled: Boolean(user),
  });
  const mutation = useMutation<WatchlistItem | null, Error, MovieView>({
    mutationFn: async (movie) => {
      const items = query.data || [];
      const saved = items.some((item) => String(item.id) === String(movie.id));
      return saved ? watchlistApi.remove(movie.id) : watchlistApi.add(movie);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['watchlist'] }),
  });
  const items = user ? query.data || [] : guestItems;
  return {
    items,
    isLoading: Boolean(user) && query.isLoading,
    isPending: mutation.isPending,
    error: query.error || mutation.error,
    toggle: (movie: MovieView) => user ? mutation.mutateAsync(movie) : Promise.resolve(toggleGuest(movie)),
    clear: async () => {
      if (!user) return setGuest([]);
      await Promise.all(items.map((movie) => watchlistApi.remove(movie.id)));
      await queryClient.invalidateQueries({ queryKey: ['watchlist'] });
    },
  };
}

export function useDiary() {
  const user = useAppStore((state) => state.user);
  const guestItems = useAppStore((state) => state.diaryEntries);
  const addGuest = useAppStore((state) => state.addGuestLog);
  const removeGuest = useAppStore((state) => state.removeGuestLog);
  const updateGuest = useAppStore((state) => state.updateGuestLog);
  const queryClient = useQueryClient();
  const query = useQuery<DiaryLog[]>({
    queryKey: ['diary'],
    queryFn: async () => (await diaryApi.list()).items.map(diaryItemToLog),
    enabled: Boolean(user),
  });
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['diary'] });
  const createMutation = useMutation<DiaryItem, Error, GuestDiaryEntry>({ mutationFn: diaryApi.create, onSuccess: invalidate });
  const updateMutation = useMutation<DiaryItem, Error, { id: string; changes: DiaryChanges }>({
    mutationFn: ({ id, changes }) => diaryApi.update(id, changes),
    onSuccess: invalidate,
  });
  const deleteMutation = useMutation<null, Error, string>({ mutationFn: diaryApi.remove, onSuccess: invalidate });
  return {
    items: user ? query.data || [] : guestItems,
    isLoading: Boolean(user) && query.isLoading,
    isPending: createMutation.isPending || updateMutation.isPending || deleteMutation.isPending,
    error: query.error || createMutation.error || updateMutation.error || deleteMutation.error,
    add: (entry: GuestDiaryEntry) => user ? createMutation.mutateAsync(entry) : Promise.resolve(addGuest(entry)),
    update: (id: string | number, changes: DiaryChanges) => user
      ? updateMutation.mutateAsync({ id: String(id), changes })
      : Promise.resolve(updateGuest(id, changes)),
    remove: (id: string | number) => user ? deleteMutation.mutateAsync(String(id)) : Promise.resolve(removeGuest(id)),
  };
}
