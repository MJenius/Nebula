import { apiRequest, readAccessToken, setAccessToken } from './client';
import type {
  BrowseParams, BrowseResponse, DiaryChanges, DiaryInput, DiaryItem, DiaryLog, DiaryPayload, DiaryUpdatePayload,
  EngineResponse, FollowState, FriendAction, FriendRequest, LoginCredentials, LoginResponse,
  MessageResponse, MovieId, MovieSnapshot, MovieSource, MovieView, NotificationItem, Page, PrivateUser,
  PublicUser, RegisterCredentials, RelationshipState, SimilarResponse, User, WatchlistItem,
} from './types';

export const authApi = {
  register: (credentials: RegisterCredentials) => apiRequest<User>('/api/auth/register', { method: 'POST', body: credentials }),
  login: async (credentials: LoginCredentials) => {
    const result = await apiRequest<LoginResponse>('/api/auth/login', { method: 'POST', body: credentials });
    setAccessToken(readAccessToken(result));
    return result.user;
  },
  me: () => apiRequest<User>('/api/auth/me', { auth: true }),
  logout: async () => {
    try {
      return await apiRequest<MessageResponse>('/api/auth/logout', { method: 'POST' });
    } finally {
      setAccessToken(null);
    }
  },
  logoutAll: () => apiRequest<MessageResponse>('/api/auth/logout-all', { method: 'POST', auth: true }),
};

export const usersApi = {
  me: () => apiRequest<PrivateUser>('/api/users/me', { auth: true }),
  update: (changes: { username: string }) => apiRequest<PrivateUser>('/api/users/me', { method: 'PATCH', auth: true, body: changes }),
  search: (query: string, limit = 10) => apiRequest<{ items: PublicUser[] }>(`/api/users/search?q=${encodeURIComponent(query)}&limit=${limit}`),
  profile: (username: string) => apiRequest<PublicUser>(`/api/users/${encodeURIComponent(username)}`),
  diary: (username: string, limit = 20) => apiRequest<Page<DiaryItem>>(`/api/users/${encodeURIComponent(username)}/diary?limit=${limit}`),
};

export const watchlistApi = {
  list: () => apiRequest<Page<WatchlistItem>>('/api/watchlist?limit=100', { auth: true }),
  add: (movie: MovieSource) => apiRequest<WatchlistItem>('/api/watchlist', { method: 'POST', auth: true, body: movieSnapshot(movie) }),
  remove: (movieId: MovieId) => apiRequest<null>(`/api/watchlist/${encodeURIComponent(movieId)}`, { method: 'DELETE', auth: true }),
};

export const diaryApi = {
  list: () => apiRequest<Page<DiaryItem>>('/api/diary?limit=100', { auth: true }),
  create: (entry: DiaryInput) => apiRequest<DiaryItem>('/api/diary', { method: 'POST', auth: true, body: diaryPayload(entry) }),
  update: (id: string, changes: DiaryChanges) => apiRequest<DiaryItem>(`/api/diary/${id}`, { method: 'PATCH', auth: true, body: diaryChanges(changes) }),
  remove: (id: string) => apiRequest<null>(`/api/diary/${id}`, { method: 'DELETE', auth: true }),
};

export const socialApi = {
  relationship: (userId: string) => apiRequest<RelationshipState>(`/api/users/${userId}/relationship`, { auth: true }),
  follow: (userId: string) => apiRequest<FollowState>(`/api/users/${userId}/follow`, { method: 'POST', auth: true }),
  unfollow: (userId: string) => apiRequest<FollowState>(`/api/users/${userId}/follow`, { method: 'DELETE', auth: true }),
  sendRequest: (userId: string) => apiRequest<FriendRequest>(`/api/users/${userId}/friend-requests`, { method: 'POST', auth: true }),
  transitionRequest: (requestId: string, action: FriendAction) => apiRequest<FriendRequest>(`/api/friend-requests/${requestId}/${action}`, { method: 'POST', auth: true }),
};

export const notificationsApi = {
  list: () => apiRequest<Page<NotificationItem>>('/api/notifications?limit=10', { auth: true }),
  unreadCount: () => apiRequest<{ unread_count: number }>('/api/notifications/unread-count', { auth: true }),
  markRead: (id: string) => apiRequest<NotificationItem>(`/api/notifications/${id}/read`, { method: 'PATCH', auth: true }),
  markAllRead: () => apiRequest<MessageResponse>('/api/notifications/read-all', { method: 'POST', auth: true }),
  remove: (id: string) => apiRequest<null>(`/api/notifications/${id}`, { method: 'DELETE', auth: true }),
};

export function movieSnapshot(movie: MovieSource): MovieSnapshot {
  const releaseYear = movie.release_year || Number(String(movie.release_date || '').slice(0, 4)) || null;
  return {
    movie_id: String(movie.movie_id || movie.id),
    title: movie.title || null,
    poster_path: movie.poster_path || movie.poster || null,
    release_year: releaseYear,
  };
}

export function diaryPayload(entry: DiaryInput): DiaryPayload {
  return {
    ...movieSnapshot(entry),
    rating: (entry.personalRating ?? entry.rating) || null,
    review: entry.review ?? null,
    watched_at: entry.watched_at || entry.date,
    rewatch: entry.rewatch ?? false,
  };
}

function diaryChanges(changes: DiaryChanges): DiaryUpdatePayload {
  const payload: DiaryUpdatePayload = {};
  if ('rating' in changes || 'personalRating' in changes) payload.rating = (changes.rating ?? changes.personalRating) || null;
  if ('review' in changes) payload.review = changes.review;
  if ('watched_at' in changes || 'date' in changes) payload.watched_at = changes.watched_at || changes.date;
  if ('rewatch' in changes) payload.rewatch = changes.rewatch;
  return payload;
}

export function watchlistItemToMovie(item: WatchlistItem): MovieView {
  return {
    id: item.movie_id,
    title: item.title,
    poster: item.poster_path,
    release_date: item.release_year ? `${item.release_year}-01-01` : null,
  };
}

export function diaryItemToLog(item: DiaryItem): DiaryLog {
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

export async function fetchMovies({ q = '', genre, decade, rating, minYear, page = 1, limit = 20 }: BrowseParams = {}) {
  const params = new URLSearchParams({ page: String(page), limit: String(limit) });
  if (q) params.set('q', q);
  if (genre) params.set('genre', genre);
  if (decade) params.set('decade', decade);
  if (rating) params.set('rating', String(rating));
  if (minYear) params.set('min_year', String(minYear));
  return apiRequest<BrowseResponse>(`/api/search?${params}`);
}

export const engineApi = {
  search: (query: string) => apiRequest<EngineResponse>('/engine/search', { method: 'POST', body: { query } }),
  similar: (movieId: MovieId) => apiRequest<SimilarResponse>(`/engine/similar/${encodeURIComponent(movieId)}`),
};
