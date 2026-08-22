import {
  diaryApi,
  notificationsApi,
  socialApi,
  watchlistApi,
} from '@/lib/api';
import { __resetClientForTests, setAccessToken } from '@/lib/api/client';

const response = (status, data = null) => ({
  ok: status >= 200 && status < 300,
  status,
  headers: { get: () => data === null ? '' : 'application/json' },
  json: async () => data,
  text: async () => '',
});

beforeEach(() => {
  __resetClientForTests();
  setAccessToken('token');
  global.fetch = jest.fn().mockResolvedValue(response(200, {}));
});

test('watchlist fetch, add, and remove use authenticated backend routes', async () => {
  await watchlistApi.list();
  await watchlistApi.add({ id: 42, title: 'Arrival', poster: '/arrival.jpg', release_date: '2016-11-11' });
  fetch.mockResolvedValueOnce(response(204));
  await watchlistApi.remove('42');

  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    expect.stringContaining('/api/watchlist?limit=100'),
    expect.stringContaining('/api/watchlist'),
    expect.stringContaining('/api/watchlist/42'),
  ]);
  expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({
    movie_id: '42', title: 'Arrival', poster_path: '/arrival.jpg', release_year: 2016,
  });
});

test('diary create, update, and delete preserve rewatch fields and server ids', async () => {
  await diaryApi.create({ id: '7', title: 'Primer', date: '2026-08-12', personalRating: 4.5, review: 'Dense', rewatch: true });
  await diaryApi.update('server-id', { personalRating: 5, date: '2026-08-13', rewatch: false });
  fetch.mockResolvedValueOnce(response(204));
  await diaryApi.remove('server-id');

  expect(JSON.parse(fetch.mock.calls[0][1].body)).toMatchObject({ movie_id: '7', rating: 4.5, rewatch: true });
  expect(fetch.mock.calls[1][0]).toContain('/api/diary/server-id');
  expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({ rating: 5, watched_at: '2026-08-13', rewatch: false });
  expect(fetch.mock.calls[2][0]).toContain('/api/diary/server-id');
});

test('diary review without a rating sends null instead of invalid zero', async () => {
  await diaryApi.create({ id: '7', title: 'Primer', date: '2026-08-12', rating: 5.193, personalRating: 0, review: 'Dense' });
  await diaryApi.update('server-id', { personalRating: 0 });

  expect(JSON.parse(fetch.mock.calls[0][1].body).rating).toBeNull();
  expect(JSON.parse(fetch.mock.calls[1][1].body).rating).toBeNull();
});

test('social actions and notification operations use state-machine endpoints', async () => {
  await socialApi.follow('user-b');
  await socialApi.unfollow('user-b');
  await socialApi.sendRequest('user-b');
  await socialApi.transitionRequest('request-1', 'accept');
  await socialApi.transitionRequest('request-2', 'reject');
  await socialApi.transitionRequest('request-3', 'cancel');
  await notificationsApi.list();
  await notificationsApi.unreadCount();
  await notificationsApi.markRead('notice-1');
  await notificationsApi.markAllRead();
  fetch.mockResolvedValueOnce(response(204));
  await notificationsApi.remove('notice-2');

  expect(fetch.mock.calls.map(([url]) => url)).toEqual(expect.arrayContaining([
    expect.stringContaining('/api/users/user-b/follow'),
    expect.stringContaining('/api/users/user-b/friend-requests'),
    expect.stringContaining('/api/friend-requests/request-1/accept'),
    expect.stringContaining('/api/friend-requests/request-2/reject'),
    expect.stringContaining('/api/friend-requests/request-3/cancel'),
    expect.stringContaining('/api/notifications/unread-count'),
    expect.stringContaining('/api/notifications/notice-1/read'),
    expect.stringContaining('/api/notifications/read-all'),
    expect.stringContaining('/api/notifications/notice-2'),
  ]));
});
