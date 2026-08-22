import { create } from 'zustand';
import { authApi } from '@/lib/api';
import { refreshAccessToken } from '@/lib/api/client';

const readLocal = (key, fallback) => {
  if (typeof window === 'undefined') return fallback;
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback;
  } catch {
    return fallback;
  }
};

const saveLocal = (key, value) => {
  if (typeof window === 'undefined') return;
  if (value.length === 0) localStorage.removeItem(key);
  else localStorage.setItem(key, JSON.stringify(value));
};

export const useAppStore = create((set, get) => ({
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
  watchlist: readLocal('nebula_watchlist', []),
  diaryEntries: readLocal('nebula_logs', []),
  userRatings: readLocal('nebula_ratings', {}),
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
