import { expect, test } from '@playwright/test';

test.setTimeout(60_000);

const movie = { id: '101', title: 'Arrival', poster: '/arrival.jpg', genres: 'Drama, Science Fiction', rating: 8.0, release_date: '2016-11-11', overview: 'A linguist meets visitors.' };
const secondMovie = { id: '102', title: 'Solaris', poster: '/solaris.jpg', genres: 'Drama, Science Fiction', rating: 7.9, release_date: '1972-03-20', overview: 'A psychologist visits a space station.' };
const now = '2026-08-12T12:00:00Z';
const user = { id: '11111111-1111-4111-8111-111111111111', email: 'alice@example.com', username: 'alice', is_active: true, created_at: now };
const bob = { id: '22222222-2222-4222-8222-222222222222', username: 'bob', created_at: now, diary_count: 0, average_rating: null, follower_count: 0, following_count: 0 };

async function mockBackend(page) {
  const state = { authenticated: false, registered: false, watchlist: [], diary: [], followed: false, pollCount: 0, meCalls: 0, refreshCalls: 0, expireNextProtected: false, requestPending: false };
  await page.route('http://localhost:8000/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();
    const json = (status, body) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
    const empty = (status = 204) => route.fulfill({ status, body: '' });

    if (path === '/api/auth/register' && method === 'POST') { state.registered = true; return json(201, user); }
    if (path === '/api/auth/login' && method === 'POST') { state.authenticated = true; return json(200, { access_token: 'access', token_type: 'bearer', expires_in: 900, user }); }
    if (path === '/api/auth/refresh' && method === 'POST') { state.refreshCalls += 1; return state.authenticated ? json(200, { access_token: 'refreshed', token_type: 'bearer', expires_in: 900 }) : json(401, { detail: 'Missing refresh token' }); }
    if (path === '/api/auth/me') { state.meCalls += 1; return json(200, user); }
    if (path === '/api/auth/logout' && method === 'POST') { state.authenticated = false; return json(200, { message: 'Logged out' }); }

    if (path === '/api/search') return json(200, { movies: [movie, secondMovie], total: 2, page: 1, pages: 1 });
    if (path === '/engine/search' && method === 'POST') return json(200, { results: [movie] });
    if (path === '/engine/similar/101') return json(200, { nodes: [movie], links: [], centralNodeId: '101' });

    if (path.startsWith('/api/watchlist') && state.expireNextProtected) { state.expireNextProtected = false; return json(401, { detail: 'expired' }); }
    if (path === '/api/watchlist' && method === 'GET') return json(200, { items: state.watchlist, page: 1, limit: 100, total: state.watchlist.length });
    if (path === '/api/watchlist' && method === 'POST') { const body = request.postDataJSON(); const item = { id: `watch-${state.watchlist.length + 1}`, ...body, created_at: now }; state.watchlist.unshift(item); return json(201, item); }
    if (path.startsWith('/api/watchlist/') && method === 'DELETE') { state.watchlist = []; return empty(); }

    if (path === '/api/diary' && method === 'GET') return json(200, { items: state.diary, page: 1, limit: 100, total: state.diary.length });
    if (path === '/api/diary' && method === 'POST') { const body = request.postDataJSON(); const entry = { id: `entry-${state.diary.length + 1}`, ...body, created_at: now, updated_at: now }; state.diary.unshift(entry); return json(201, entry); }
    if (path.startsWith('/api/diary/') && method === 'PATCH') { Object.assign(state.diary.find((entry) => path.endsWith(entry.id)), request.postDataJSON(), { updated_at: now }); return json(200, state.diary[0]); }
    if (path.startsWith('/api/diary/') && method === 'DELETE') { state.diary = state.diary.filter((entry) => !path.endsWith(entry.id)); return empty(); }

    if (path === '/api/users/search') return json(200, { items: [bob] });
    if (path === '/api/users/bob') return json(200, { ...bob, follower_count: state.followed ? 1 : 0 });
    if (path === '/api/users/bob/diary') return json(200, { items: [], page: 1, limit: 20, total: 0 });
    if (path === `/api/users/${bob.id}/relationship`) return json(200, { is_following: state.followed, follows_viewer: false, status: state.requestPending ? 'pending' : null, direction: state.requestPending ? 'outgoing' : null, friend_request_id: state.requestPending ? 'request-1' : null });
    if (path === `/api/users/${bob.id}/follow` && method === 'POST') { state.followed = true; return json(201, { follower_id: user.id, followed_id: bob.id, created_at: now }); }
    if (path === `/api/users/${bob.id}/friend-requests` && method === 'POST') { state.requestPending = true; return json(201, { id: 'request-1', sender_id: user.id, receiver_id: bob.id, status: 'pending', created_at: now, updated_at: now }); }

    if (path === '/api/notifications' && method === 'GET') { state.pollCount += 1; const items = state.pollCount > 1 ? [{ id: 'notice-1', type: 'follow', actor_id: bob.id, actor_username: 'bob', payload: {}, read_at: null, created_at: now }] : []; return json(200, { items, page: 1, limit: 10, total: items.length }); }
    if (path === '/api/notifications/unread-count') return json(200, { unread_count: state.pollCount > 1 ? 1 : 0 });
    if (path === '/api/notifications/read-all' && method === 'POST') return json(200, { updated: 1 });

    return json(404, { detail: `Unhandled test route: ${method} ${path}` });
  });
  return state;
}

async function login(page) {
  await page.goto('/');
  await page.getByRole('button', { name: 'Sign In' }).first().click();
  await page.getByPlaceholder('Email Address').fill(user.email);
  await page.getByPlaceholder('Password').fill('correct horse battery staple');
  await page.getByRole('button', { name: 'Sign In' }).last().click();
  await expect(page.getByRole('button', { name: 'Open account menu' })).toBeVisible();
}

async function openMovie(page) {
  await page.keyboard.press('Control+k');
  await page.getByPlaceholder('Search movies by title or vibe...').fill('Arrival');
  await expect(page.getByText('Arrival').first()).toBeVisible();
  await page.getByText('Arrival').first().click();
  await expect(page.getByRole('heading', { name: 'Arrival' }).first()).toBeVisible();
}

test('register, login, restore through me, and logout', async ({ page }) => {
  const state = await mockBackend(page);
  await page.goto('/');
  await page.getByRole('button', { name: 'Sign In' }).first().click();
  await page.getByRole('button', { name: 'Join now' }).click();
  await page.getByPlaceholder('Username').fill('alice');
  await page.getByPlaceholder('Email Address').fill(user.email);
  await page.getByPlaceholder('Password').fill('correct horse battery staple');
  await page.getByRole('button', { name: 'Create Account' }).click();
  await expect(page.getByText('Account created. Sign in with your new credentials.')).toBeVisible();
  await page.getByPlaceholder('Email Address').fill(user.email);
  await page.getByPlaceholder('Password').fill('correct horse battery staple');
  await page.getByRole('button', { name: 'Sign In' }).last().click();
  await page.reload();
  await expect.poll(() => state.meCalls).toBeGreaterThan(0);
  await page.getByRole('button', { name: 'Open account menu' }).click();
  await page.getByRole('button', { name: 'Sign Out' }).click();
  await expect(page.getByRole('button', { name: 'Sign In' }).first()).toBeVisible();
});

test('guest semantic discovery remains public', async ({ page }) => {
  await mockBackend(page);
  await page.goto('/');
  await page.getByRole('button', { name: 'Launch Engine' }).click();
  await page.getByPlaceholder(/intense car chase/).fill('quiet first contact');
  await page.getByPlaceholder(/intense car chase/).press('Enter');
  await expect(page.getByRole('heading', { name: 'Arrival' }).first()).toBeVisible();
});

test('authenticated watchlist persists after reload', async ({ page }) => {
  const state = await mockBackend(page); await login(page);
  await page.getByRole('button', { name: 'Browse Movies' }).click();
  const watchlistButton = page.getByRole('button', { name: 'Add Arrival to watchlist' }).first();
  await expect(watchlistButton).toBeVisible();
  await watchlistButton.click({ force: true });
  await expect.poll(() => state.watchlist.length).toBe(1);
  await page.reload();
  await page.getByRole('button', { name: 'Open watchlist' }).click();
  await expect(page.getByText('Arrival')).toBeVisible();
  const closeCenters = await page.getByRole('button', { name: 'Close watchlist' }).evaluate((button) => {
    const box = button.getBoundingClientRect();
    const icon = button.querySelector('svg').getBoundingClientRect();
    return { x: Math.abs((box.left + box.right - icon.left - icon.right) / 2), y: Math.abs((box.top + box.bottom - icon.top - icon.bottom) / 2) };
  });
  expect(closeCenters.x).toBeLessThan(1);
  expect(closeCenters.y).toBeLessThan(1);
  await page.getByRole('button', { name: 'Open diary' }).click();
  await expect(page.getByRole('heading', { name: 'Your Diary' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'My Watchlist' })).toBeHidden();
});

test('authenticated diary entry can be created, edited, and deleted', async ({ page }) => {
  const state = await mockBackend(page); await login(page);
  await page.getByRole('button', { name: 'Browse Movies' }).click();
  await page.getByText('Arrival').first().click({ force: true });
  await page.getByRole('button', { name: 'Log or Review' }).first().evaluate((button) => button.click());
  await page.getByPlaceholder('Write your thoughts...').fill('Beautifully patient');
  await page.getByRole('button', { name: 'Save Entry' }).click({ force: true });
  await page.getByRole('button', { name: 'Open diary' }).click();
  const closeCenters = await page.getByRole('button', { name: 'Close diary' }).evaluate((button) => {
    const box = button.getBoundingClientRect();
    const icon = button.querySelector('svg').getBoundingClientRect();
    return { x: Math.abs((box.left + box.right - icon.left - icon.right) / 2), y: Math.abs((box.top + box.bottom - icon.top - icon.bottom) / 2) };
  });
  expect(closeCenters.x).toBeLessThan(1);
  expect(closeCenters.y).toBeLessThan(1);
  await expect(page.getByRole('button', { name: 'Edit diary entry' })).toBeVisible();
  await page.getByRole('button', { name: 'Edit diary entry' }).evaluate((button) => button.click());
  await page.getByRole('textbox', { name: 'Review' }).fill('Still beautifully patient');
  await page.getByRole('button', { name: 'Save changes' }).evaluate((button) => button.click());
  await expect(page.getByText('Still beautifully patient').first()).toBeVisible();
  const deleteButton = page.getByRole('button', { name: 'Delete diary entry' });
  await expect(deleteButton).toBeEnabled();
  await deleteButton.evaluate((button) => button.click());
  await expect.poll(() => state.diary.length).toBe(0);
  await expect(page.getByText('No movies logged yet.')).toBeVisible();
});

test('user can follow and send a friend request', async ({ page }) => {
  const state = await mockBackend(page); await login(page);
  await page.getByRole('button', { name: 'Search' }).click();
  await page.getByPlaceholder('Search Nebula users...').fill('bob');
  await page.getByText('bob').click();
  await page.getByRole('button', { name: 'Follow' }).click();
  await expect.poll(() => state.followed).toBe(true);
  await page.getByRole('button', { name: 'Add Friend' }).click();
  await expect(page.getByRole('button', { name: 'Cancel Request' })).toBeVisible();
});

test('notification appears after periodic refetch', async ({ page }) => {
  await page.clock.install();
  await mockBackend(page); await login(page);
  await page.clock.fastForward(46_000);
  await page.getByRole('button', { name: 'Open account menu' }).click();
  await expect(page.getByText('followed you')).toBeVisible();
});

test('expired access token refreshes once and retries the request', async ({ page }) => {
  const state = await mockBackend(page);
  await login(page);
  state.expireNextProtected = true;
  await page.getByRole('button', { name: 'Browse Movies' }).click();
  await expect.poll(() => state.refreshCalls).toBe(1);
  await expect(page.getByText('Arrival').first()).toBeVisible();
});

test('closing one movie before opening another never stacks detail panels', async ({ page }) => {
  await mockBackend(page); await login(page);
  await page.getByRole('button', { name: 'Browse Movies' }).click();
  await page.getByText('Arrival').first().click({ force: true });
  await page.getByTestId('movie-detail-backdrop').click({ position: { x: 20, y: 200 } });
  await page.getByText('Solaris').first().click({ force: true });

  const detail = page.getByTestId('movie-detail-panel');
  await expect(detail).toHaveCount(1);
  await expect(detail.getByRole('heading', { name: 'Solaris' })).toBeVisible();
  await expect(detail.getByRole('heading', { name: 'Arrival' })).toHaveCount(0);
});

test('opening another movie closes the previous review panel', async ({ page }) => {
  const state = await mockBackend(page); await login(page);
  await page.getByRole('button', { name: 'Browse Movies' }).click();
  await page.getByRole('button', { name: 'Add Arrival to watchlist' }).first().click({ force: true });
  await page.getByRole('button', { name: 'Add Solaris to watchlist' }).first().click({ force: true });
  await expect.poll(() => state.watchlist.length).toBe(2);
  await page.getByText('Arrival').first().click({ force: true });
  await page.getByRole('button', { name: 'Log or Review' }).click();
  await expect(page.getByRole('heading', { name: 'Log Movie' })).toBeVisible();
  await page.getByRole('button', { name: 'Open watchlist' }).click();
  await expect(page.getByRole('heading', { name: 'Log Movie' })).toHaveCount(0);
  await page.getByTestId('watchlist-panel').getByText('Solaris').click();

  await expect(page.getByTestId('movie-detail-panel').getByRole('heading', { name: 'Solaris' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Log Movie' })).toHaveCount(0);
});
