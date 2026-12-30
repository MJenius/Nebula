/** Domain contracts based on backend/schemas and backend/services/search.py. */
export interface User {
  id: string;
  email: string;
  username: string;
  is_active: boolean;
  created_at: string;
}
export interface PrivateUser extends User { updated_at: string; }
export interface PublicUser {
  id: string;
  username: string;
  created_at: string;
  diary_count: number;
  average_rating: number | null;
  follower_count: number;
  following_count: number;
}
export interface LoginCredentials { identifier: string; password: string; }
export interface RegisterCredentials { username: string; email: string; password: string; }
export interface TokenResponse { access_token: string; token_type: string; expires_in: number; }
export interface LoginResponse extends TokenResponse { user: User; }
export interface MessageResponse { message: string; }
export type MovieId = string | number;
interface MovieFields {
  title?: string | null;
  poster?: string | null;
  poster_path?: string | null;
  release_date?: string | null;
  release_year?: number | null;
}
export type MovieSource = MovieFields & (
  | { id: MovieId; movie_id?: MovieId }
  | { movie_id: MovieId; id?: MovieId }
);
export interface MovieSnapshot {
  movie_id: string;
  title: string | null;
  poster_path: string | null;
  release_year: number | null;
}
export interface MovieView {
  id: MovieId;
  title?: string | null;
  poster?: string | null;
  poster_path?: string | null;
  release_date?: string | null;
  release_year?: number | null;
  rating?: number | null;
  personalRating?: number | null;
  overview?: string;
  genres?: string;
  popularity?: number;
  runtime?: number;
  review?: string | null;
  date?: string;
  rewatch?: boolean;
  dbId?: string | number;
  loggedAt?: string | number;
}
export interface DiaryLog extends MovieView {
  id: string;
  review: string | null;
  date: string;
  rewatch: boolean;
  dbId: string;
  loggedAt: string | number;
  personalRating: number | null;
}
export interface WatchlistItem extends MovieSnapshot { id: string; created_at: string; }
export interface DiaryItem extends MovieSnapshot {
  id: string;
  rating: number | null;
  review: string | null;
  watched_at: string;
  rewatch: boolean;
  created_at: string;
  updated_at: string;
}
export interface DiaryChanges {
  rating?: number | null;
  personalRating?: number | null;
  review?: string | null;
  date?: string;
  watched_at?: string;
  rewatch?: boolean;
}
export type DiaryInput = MovieSource & DiaryChanges;
export interface DiaryPayload extends MovieSnapshot {
  rating: number | null;
  review: string | null;
  watched_at?: string;
  rewatch: boolean;
}
export interface DiaryUpdatePayload {
  rating?: number | null;
  review?: string | null;
  watched_at?: string;
  rewatch?: boolean;
}
export interface Page<T> { items: T[]; page: number; limit: number; total: number; }
export interface FollowState {
  target_user_id: string;
  is_following: boolean;
  follower_count: number;
  following_count: number;
}
export type FriendStatus = 'pending' | 'accepted' | 'rejected' | 'cancelled';
export type FriendAction = 'accept' | 'reject' | 'cancel';
export interface RelationshipState extends FollowState {
  friend_request_id: string | null;
  direction: 'incoming' | 'outgoing' | null;
  status: FriendStatus | null;
}
export interface FriendRequest {
  id: string;
  sender_id: string;
  receiver_id: string;
  status: FriendStatus;
  created_at: string;
  updated_at: string;
}
export interface NotificationItem {
  id: string;
  actor_id: string | null;
  actor_username: string | null;
  type: 'follow' | 'friend_request_received';
  payload: Record<string, unknown> | null;
  read_at: string | null;
  created_at: string;
}
export interface BrowseParams {
  q?: string;
  genre?: string;
  decade?: string;
  rating?: string | number;
  minYear?: string | number;
  page?: number;
  limit?: number;
}
export interface SearchMovie extends MovieView {
  id: string;
  title: string;
  poster: string | null;
  overview: string;
  rating: number;
  genres: string;
  release_date: string;
  popularity?: number;
  language?: string;
  vote_count?: number;
  score?: number;
  relevanceRank?: number;
  isSearchResult?: boolean;
  isCentralNode?: boolean;
  val?: number;
}
export interface BrowseResponse {
  movies: SearchMovie[];
  total: number;
  page: number;
  limit: number;
  hasMore: boolean;
}
export interface EngineResponse { results: SearchMovie[]; query: string; }
export interface SimilarResponse {
  nodes: SearchMovie[];
  links: { source: string; target: string; value: number; similarity: number; isCentralLink?: boolean }[];
  centralNodeId: string;
}
