import { diaryApi, watchlistApi } from './index';
import { useAppStore } from '@/store/useAppStore';

export interface GuestMergeResult {
  watchlistImported: number;
  watchlistFailed: number;
  diaryImported: number;
  diaryPreserved: number;
}

export async function mergeGuestData(
  { importDiary = false }: { importDiary?: boolean } = {}
): Promise<GuestMergeResult> {
  const state = useAppStore.getState();
  const watchlistResults = await Promise.allSettled(
    state.watchlist.map((movie) => watchlistApi.add(movie))
  );
  const failedWatchlist = state.watchlist.filter((_, index) => watchlistResults[index].status === 'rejected');
  state.setGuestWatchlist(failedWatchlist);

  let failedDiary = state.diaryEntries;
  if (importDiary) {
    const diaryResults = await Promise.allSettled(
      state.diaryEntries.map((entry) => diaryApi.create(entry))
    );
    failedDiary = state.diaryEntries.filter((_, index) => diaryResults[index].status === 'rejected');
    state.setGuestDiary(failedDiary);
  }

  return {
    watchlistImported: watchlistResults.length - failedWatchlist.length,
    watchlistFailed: failedWatchlist.length,
    diaryImported: importDiary ? state.diaryEntries.length - failedDiary.length : 0,
    diaryPreserved: failedDiary.length,
  };
}
