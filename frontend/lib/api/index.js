import { apiRequest, setAccessToken } from './client';

export const authApi = {
  register: (credentials) => apiRequest('/api/auth/register', { method: 'POST', body: credentials }),
  login: async (credentials) => {
    const result = await apiRequest('/api/auth/login', { method: 'POST', body: credentials });
    setAccessToken(result.access_token);
    return result.user;
  },
  me: () => apiRequest('/api/auth/me', { auth: true }),
  logout: async () => {
    try {
      return await apiRequest('/api/auth/logout', { method: 'POST' });
    } finally {
      setAccessToken(null);
    }
  },
  logoutAll: () => apiRequest('/api/auth/logout-all', { method: 'POST', auth: true }),
};

export const usersApi = {
  me: () => apiRequest('/api/users/me', { auth: true }),
  update: (changes) => apiRequest('/api/users/me', { method: 'PATCH', auth: true, body: changes }),
  search: (query, limit = 10) => apiRequest(`/api/users/search?q=${encodeURIComponent(query)}&limit=${limit}`),
  profile: (username) => apiRequest(`/api/users/${encodeURIComponent(username)}`),
  diary: (username, limit = 20) => apiRequest(`/api/users/${encodeURIComponent(username)}/diary?limit=${limit}`),
};

export const watchlistApi = {
  list: () => apiRequest('/api/watchlist?limit=100', { auth: true }),
  add: (movie) => apiRequest('/api/watchlist', { method: 'POST', auth: true, body: movieSnapshot(movie) }),
  remove: (movieId) => apiRequest(`/api/watchlist/${encodeURIComponent(movieId)}`, { method: 'DELETE', auth: true }),
};

export const diaryApi = {
  list: () => apiRequest('/api/diary?limit=100', { auth: true }),
  create: (entry) => apiRequest('/api/diary', { method: 'POST', auth: true, body: diaryPayload(entry) }),
  update: (id, changes) => apiRequest(`/api/diary/${id}`, { method: 'PATCH', auth: true, body: diaryChanges(changes) }),
  remove: (id) => apiRequest(`/api/diary/${id}`, { method: 'DELETE', auth: true }),
};

export const socialApi = {
  relationship: (userId) => apiRequest(`/api/users/${userId}/relationship`, { auth: true }),
  follow: (userId) => apiRequest(`/api/users/${userId}/follow`, { method: 'POST', auth: true }),
  unfollow: (userId) => apiRequest(`/api/users/${userId}/follow`, { method: 'DELETE', auth: true }),
  sendRequest: (userId) => apiRequest(`/api/users/${userId}/friend-requests`, { method: 'POST', auth: true }),
  transitionRequest: (requestId, action) => apiRequest(`/api/friend-requests/${requestId}/${action}`, { method: 'POST', auth: true }),
};

export const notificationsApi = {
  list: () => apiRequest('/api/notifications?limit=10', { auth: true }),
  unreadCount: () => apiRequest('/api/notifications/unread-count', { auth: true }),
  markRead: (id) => apiRequest(`/api/notifications/${id}/read`, { method: 'PATCH', auth: true }),
  markAllRead: () => apiRequest('/api/notifications/read-all', { method: 'POST', auth: true }),
  remove: (id) => apiRequest(`/api/notifications/${id}`, { method: 'DELETE', auth: true }),
};

export function movieSnapshot(movie) {
  const releaseYear = movie.release_year || Number(String(movie.release_date || '').slice(0, 4)) || null;
  return {
    movie_id: String(movie.movie_id || movie.id),
    title: movie.title || null,
    poster_path: movie.poster_path || movie.poster || null,
    release_year: releaseYear,
  };
}

export function diaryPayload(entry) {
  return {
    ...movieSnapshot(entry),
    rating: (entry.personalRating ?? entry.rating) || null,
    review: entry.review ?? null,
    watched_at: entry.watched_at || entry.date,
    rewatch: entry.rewatch ?? false,
  };
}

function diaryChanges(changes) {
  const payload = {};
  if ('rating' in changes || 'personalRating' in changes) payload.rating = (changes.rating ?? changes.personalRating) || null;
  if ('review' in changes) payload.review = changes.review;
  if ('watched_at' in changes || 'date' in changes) payload.watched_at = changes.watched_at || changes.date;
  if ('rewatch' in changes) payload.rewatch = changes.rewatch;
  return payload;
}

export function watchlistItemToMovie(item) {
  return {
    id: item.movie_id,
    title: item.title,
    poster: item.poster_path,
    release_date: item.release_year ? `${item.release_year}-01-01` : null,
  };
}

export function diaryItemToLog(item) {
  return {
    id: item.movie_id,
    title: item.title,
    poster: item.poster_path,
    release_date: item.release_year ? `${item.release_year}-01-01` : null,
    personalRating: item.rating,
    review: item.review,
    date: item.watched_at,
    rewatch: item.rewatch,
    dbId: item.id,
    loggedAt: item.id,
  };
}

export async function fetchMovies({ q = '', genre, decade, rating, minYear, page = 1, limit = 20 } = {}) {
  const params = new URLSearchParams({ page: String(page), limit: String(limit) });
  if (q) params.set('q', q);
  if (genre) params.set('genre', genre);
  if (decade) params.set('decade', decade);
  if (rating) params.set('rating', String(rating));
  if (minYear) params.set('min_year', String(minYear));
  return apiRequest(`/api/search?${params}`);
}

export const engineApi = {
  search: (query) => apiRequest('/engine/search', { method: 'POST', body: { query } }),
  similar: (movieId) => apiRequest(`/engine/similar/${encodeURIComponent(movieId)}`),
};
