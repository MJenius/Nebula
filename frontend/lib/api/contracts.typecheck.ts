import { authApi, diaryApi, socialApi, watchlistApi } from './index';
import type { Page, WatchlistItem } from './types';

// Compile-only contract assertions: errors MUST remain errors as the API is migrated.
async function checkContracts() {
  const list: Page<WatchlistItem> = await watchlistApi.list();
  const movieId: string | undefined = list.items[0]?.movie_id;
  void movieId;
  // @ts-expect-error - missing required login password
  await authApi.login({ identifier: 'alice' });
  // @ts-expect-error - only accept, reject, or cancel are supported transitions
  await socialApi.transitionRequest('request-1', 'approve');
  // @ts-expect-error - movie snapshot requires at least one identifier
  await watchlistApi.add({ title: 'no id' });
  // @ts-expect-error - diary rating accepts a number or null, not a string
  await diaryApi.update('entry-1', { rating: '5' });
}
void checkContracts;
