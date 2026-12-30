import { expect, test } from '@playwright/test';

const api = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

test('real FastAPI and PostgreSQL: register, login, persist watchlist, restore and logout', async ({ page }) => {
  test.skip(process.env.NEBULA_LIVE_E2E !== '1', 'Needs isolated PostgreSQL-backed API; never use production');
  const username = `smoke_${Date.now()}`;
  const email = `${username}@example.com`;
  const password = 'ci-test-password-only';
  const title = `Live fixture ${username}`;
  const movieId = `smoke:${username}`;

  // No page.route mocks: the browser talks to the real local API.
  await page.goto('/');
  await page.getByRole('button', { name: 'Sign In' }).first().click();
  await page.getByRole('button', { name: 'Join now' }).click();
  await page.getByPlaceholder('Username').fill(username);
  await page.getByPlaceholder('Email Address').fill(email);
  await page.getByPlaceholder('Password').fill(password);
  const [registered] = await Promise.all([
    page.waitForResponse(response => response.url() === `${api}/api/auth/register` && response.request().method() === 'POST'),
    page.getByRole('button', { name: 'Create Account' }).click(),
  ]);
  expect(registered.status()).toBe(201);
  await expect(page.getByText('Account created. Sign in with your new credentials.')).toBeVisible();
  await page.getByPlaceholder('Email Address').fill(email);
  await page.getByPlaceholder('Password').fill(password);
  const [loggedIn] = await Promise.all([
    page.waitForResponse(response => response.url() === `${api}/api/auth/login` && response.request().method() === 'POST'),
    page.getByRole('button', { name: 'Sign In' }).last().click(),
  ]);
  expect(loggedIn.ok()).toBeTruthy();
  const { access_token: token } = await loggedIn.json();
  expect(typeof token).toBe('string');
  await expect(page.getByRole('button', { name: 'Open account menu' })).toBeVisible();

  // Insert a single isolated fixture through the real protected endpoint, without Pinecone.
  const created = await page.request.post(`${api}/api/watchlist`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { movie_id: movieId, title, poster_path: null, release_year: 2020 },
  });
  expect(created.ok()).toBeTruthy();
  await page.reload();
  await expect(page.getByRole('button', { name: 'Open account menu' })).toBeVisible();
  await page.getByRole('button', { name: 'Open watchlist' }).click();
  await expect(page.getByText(title, { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Close watchlist' }).click();
  await page.getByRole('button', { name: 'Open account menu' }).click();
  await page.getByRole('button', { name: 'Sign Out' }).click();
  await expect(page.getByRole('button', { name: 'Sign In' }).first()).toBeVisible();
  const invalidated = await page.request.post(`${api}/api/auth/refresh`);
  expect(invalidated.status()).toBe(401);
});
