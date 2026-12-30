import { create } from 'zustand';
import { authApi } from '@/lib/api';
import { refreshAccessToken } from '@/lib/api/client';
import type {
  DiaryChanges,
  DiaryInput,
  LoginCredentials,
  MovieId,
  MovieView,
  SearchMovie,
  SimilarResponse,
  User,
} from '@/lib/api/types';

export type AppView = 'LANDING' | 'GRAPH' | 'BROWSE';
export type EngineStage = 'search' | 'building' | 'graph';
export type EngineEntrySource = 'direct' | 'browse';

export interface GuestDiaryEntry extends MovieView {
  date: string;
  review: string | null;
  rewatch: boolean;
  personalRating: number | null;
  loggedAt: string | number;
  dbId?: string | number;
}

export interface GraphData {
  nodes: SearchMovie[];
  links: SimilarResponse['links'];
}

export interface AppState {
  view: AppView;
  setView: (view: AppView) => void;
  engineEntrySource: EngineEntrySource;
  setEngineEntrySource: (source: EngineEntrySource) => void;
  graphData: GraphData;
  setGraphData: (graphData: GraphData) => void;
  filteredData: SearchMovie[] | null;
  setFilteredData: (filteredData: SearchMovie[] | null) => void;
  selectedMovie: MovieView | null;
  setSelectedMovie: (movie: MovieView | null) => void;
  searchQuery: string;
  setSearchQuery: (query: string) => void;
  isSearchView: boolean;
  setIsSearchView: (isSearchView: boolean) => void;
  error: string | null;
  setError: (error: string | null) => void;
  searchLoading: boolean;
  setSearchLoading: (loading: boolean) => void;
  engineQuery: string;
  setEngineQuery: (query: string) => void;
  engineResults: SearchMovie[];
  setEngineResults: (results: SearchMovie[]) => void;
  selectedEngineMovie: MovieView | null;
  setSelectedEngineMovie: (movie: MovieView | null) => void;
  engineStage: EngineStage;
  setEngineStage: (stage: EngineStage) => void;
  hasSeenLoadingAnimation: boolean;
  setHasSeenLoadingAnimation: (seen: boolean) => void;
  browseSearchQuery: string;
  setBrowseSearchQuery: (query: string) => void;
  browseSortBy: string;
  setBrowseSortBy: (sort: string) => void;
  browseRuntime: string;
  setBrowseRuntime: (runtime: string) => void;
  authStatus: 'unknown' | 'bootstrapping' | 'authenticated' | 'guest';
  user: User | null;
  profile: User | null;
  clearAuth: () => void;
  bootstrapAuth: () => Promise<void>;
  login: (credentials: LoginCredentials) => Promise<User>;
  register: (credentials: { username: string; email: string; password: string }) => Promise<User>;
  logout: () => Promise<void>;
  watchlist: MovieView[];
  diaryEntries: GuestDiaryEntry[];
  userRatings: Record<string, number | null>;
  setGuestWatchlist: (watchlist: MovieView[]) => void;
  setGuestDiary: (entries: GuestDiaryEntry[]) => void;
  toggleGuestWatchlist: (movie: MovieView) => void;
  addGuestLog: (entry: GuestDiaryEntry) => void;
  removeGuestLog: (id: string | number) => void;
  updateGuestLog: (id: string | number, changes: Partial<DiaryChanges>) => void;
  setUserRating: (movieId: MovieId, rating: number | null) => void;
}

function readLocal<T>(key: string, fallback: T): T {
  if (typeof window === 'undefined') return fallback;
  try {
    return JSON.parse(localStorage.getItem(key) || 'null') ?? fallback;
  } catch {
    return fallback;
  }
}

function saveLocal(key: string, value: readonly unknown[]): void {
  if (typeof window === 'undefined') return;
  if (value.length === 0) localStorage.removeItem(key);
  else localStorage.setItem(key, JSON.stringify(value));
}

export const useAppStore = create<AppState>((set, get) => ({
  view: 'LANDING',
  setView: (view) => set({ view }),
  engineEntrySource: 'direct',
  setEngineEntrySource: (engineEntrySource) => set({ engineEntrySource }),
  graphData: { nodes: [], links: [] },
  setGraphData: (graphData) => set({ graphData }),
  filteredData: null,
  setFilteredData: (filteredData) => set({ filteredData }),
  selectedMovie: null,
  setSelectedMovie: (selectedMovie) => set({ selectedMovie }),
  searchQuery: '',
  setSearchQuery: (searchQuery) => set({ searchQuery }),
  isSearchView: false,
  setIsSearchView: (isSearchView) => set({ isSearchView }),
  error: null,
  setError: (error) => set({ error }),
  searchLoading: false,
  setSearchLoading: (searchLoading) => set({ searchLoading }),
  engineQuery: '',
  setEngineQuery: (engineQuery) => set({ engineQuery }),
  engineResults: [],
  setEngineResults: (engineResults) => set({ engineResults }),
  selectedEngineMovie: null,
  setSelectedEngineMovie: (selectedEngineMovie) => set({ selectedEngineMovie }),
  engineStage: 'search',
  setEngineStage: (engineStage) => set({ engineStage }),
  hasSeenLoadingAnimation: false,
  setHasSeenLoadingAnimation: (hasSeenLoadingAnimation) => set({ hasSeenLoadingAnimation }),
  browseSearchQuery: '',
  setBrowseSearchQuery: (browseSearchQuery) => set({ browseSearchQuery }),
  browseSortBy: 'popularity',
  setBrowseSortBy: (browseSortBy) => set({ browseSortBy }),
  browseRuntime: '',
  setBrowseRuntime: (browseRuntime) => set({ browseRuntime }),

  authStatus: 'unknown',
  user: null,
  profile: null,
  clearAuth: () => set({ authStatus: 'guest', user: null, profile: null }),
  bootstrapAuth: async () => {
    if (get().authStatus !== 'unknown') return;
    set({ authStatus: 'bootstrapping' });
    try {
      await refreshAccessToken();
      const user = await authApi.me();
      set({ authStatus: 'authenticated', user, profile: user });
    } catch {
      get().clearAuth();
    }
  },
  login: async (credentials) => {
    const user = await authApi.login(credentials);
    set({ authStatus: 'authenticated', user, profile: user });
    return user;
  },
  register: (credentials) => authApi.register(credentials),
  logout: async () => {
    try {
      await authApi.logout();
    } finally {
      get().clearAuth();
    }
  },

  // Guest-only persistence. Authenticated server state lives in TanStack Query.
  watchlist: readLocal<MovieView[]>('nebula_watchlist', []),
  diaryEntries: readLocal<GuestDiaryEntry[]>('nebula_logs', []),
  userRatings: readLocal<Record<string, number | null>>('nebula_ratings', {}),
  setGuestWatchlist: (watchlist) => {
    set({ watchlist });
    saveLocal('nebula_watchlist', watchlist);
  },
  setGuestDiary: (diaryEntries) => {
    set({ diaryEntries });
    saveLocal('nebula_logs', diaryEntries);
  },
  toggleGuestWatchlist: (movie) => {
    const watchlist = get().watchlist;
    const saved = watchlist.some((item) => String(item.id) === String(movie.id));
    get().setGuestWatchlist(saved
      ? watchlist.filter((item) => String(item.id) !== String(movie.id))
      : [...watchlist, movie]);
  },
  addGuestLog: (entry) => get().setGuestDiary([entry, ...get().diaryEntries]),
  removeGuestLog: (id) => get().setGuestDiary(
    get().diaryEntries.filter((entry) => entry.loggedAt !== id && entry.dbId !== id)
  ),
  updateGuestLog: (id, changes) => get().setGuestDiary(
    get().diaryEntries.map((entry) =>
      entry.loggedAt === id || entry.dbId === id ? { ...entry, ...changes } : entry
    )
  ),
  setUserRating: (movieId, rating) => {
    const userRatings = { ...get().userRatings, [movieId]: rating };
    set({ userRatings });
    if (typeof window !== 'undefined') {
      localStorage.setItem('nebula_ratings', JSON.stringify(userRatings));
    }
  },
}));
