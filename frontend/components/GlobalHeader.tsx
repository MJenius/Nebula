'use client';
import { useState, useEffect } from 'react';
import { useRouter, usePathname } from 'next/navigation';
import { motion, AnimatePresence } from 'framer-motion';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useAppStore } from '@/store/useAppStore';
import { notificationsApi, socialApi } from '@/lib/api';
import { User as UserIcon, LogOut, Bookmark, Book, Compass, Search, UserCircle } from 'lucide-react';
import AuthModal from './AuthModal';
import DiaryPanel from './DiaryPanel';
import WatchlistPanel from './WatchlistPanel';
import ProfileSearch from './ProfileSearch';
import UserProfilePanel from './UserProfilePanel';
import type { FriendAction, FriendRequest, NotificationItem, PublicUser, User as AppUser } from '@/lib/api/types';

type Sidebar = 'search' | 'watchlist' | 'diary' | null;
type SelectedProfile = AppUser | PublicUser | null;
interface RequestTransition {
  requestId: string;
  action: FriendAction;
}

export default function GlobalHeader() {
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [activeSidebar, setActiveSidebar] = useState<Sidebar>(null);
  const [selectedProfile, setSelectedProfile] = useState<SelectedProfile>(null);
  const [scrolled, setScrolled] = useState(false);
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [handledRequests, setHandledRequests] = useState<Set<string>>(() => new Set());
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();

  const user = useAppStore(state => state.user);
  const profile = useAppStore(state => state.profile);
  const view = useAppStore(state => state.view);
  const setView = useAppStore(state => state.setView);
  const logout = useAppStore(state => state.logout);
  const selectedMovie = useAppStore(state => state.selectedMovie);
  const setSelectedMovie = useAppStore(state => state.setSelectedMovie);

  const openSidebar = (sidebar: Exclude<Sidebar, null>) => {
    setSelectedMovie(null);
    setSelectedProfile(null);
    setActiveSidebar(sidebar);
  };

  useEffect(() => {
    if (selectedMovie) {
      setActiveSidebar(null);
      setSelectedProfile(null);
    }
  }, [selectedMovie]);

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 20);
    window.addEventListener('scroll', handleScroll);
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  // Dropdown Click-away listener
  useEffect(() => {
    if (!isDropdownOpen) return;
    const handleClickOutside = (e: globalThis.MouseEvent) => {
      // If the click is on the toggle button itself, the toggle handler will handle it
      if (e.target instanceof Element && e.target.closest('.profile-toggle-btn')) return;
      setIsDropdownOpen(false);
    };
    window.addEventListener('click', handleClickOutside);
    return () => window.removeEventListener('click', handleClickOutside);
  }, [isDropdownOpen]);
  const notificationsQuery = useQuery({
    queryKey: ['notifications'],
    queryFn: notificationsApi.list,
    enabled: Boolean(user),
    refetchInterval: 45_000,
    staleTime: 15_000,
  });
  const unreadQuery = useQuery({
    queryKey: ['notifications', 'unread'],
    queryFn: notificationsApi.unreadCount,
    enabled: Boolean(user),
    refetchInterval: 45_000,
    staleTime: 15_000,
  });
  const notifications = notificationsQuery.data?.items || [];
  const unreadCount = unreadQuery.data?.unread_count || 0;
  const refreshNotifications = () => {
    queryClient.invalidateQueries({ queryKey: ['notifications'] });
  };
  const markAllRead = useMutation({
    mutationFn: notificationsApi.markAllRead,
    onSuccess: refreshNotifications,
  });
  const transitionRequest = useMutation<FriendRequest, Error, RequestTransition>({
    mutationFn: ({ requestId, action }) => socialApi.transitionRequest(requestId, action),
    onSuccess: (_, variables) => {
      setHandledRequests((current) => new Set(current).add(variables.requestId));
      refreshNotifications();
    },
  });

  const markNotificationsAsRead = () => {
    if (unreadCount && !markAllRead.isPending) markAllRead.mutate();
  };
  const handleLogout = async () => {
    await logout();
    queryClient.clear();
    setIsDropdownOpen(false);
  };
  const notificationText = (notification: NotificationItem) => notification.type === 'follow'
    ? 'followed you'
    : 'sent you a friend request';



  return (
    <>
      <header
        suppressHydrationWarning
        style={{
          position: 'fixed', top: 0, left: 0, width: '100%', zIndex: 10000,
          padding: scrolled ? '12px 40px' : '24px 40px',
          background: scrolled ? 'rgba(0,0,0,0.8)' : 'transparent',
          backdropFilter: scrolled ? 'blur(20px)' : 'none',
          display: 'flex', alignItems: 'center',
          transition: 'all 0.4s cubic-bezier(0.16, 1, 0.3, 1)',
          borderBottom: scrolled ? '1px solid rgba(249,115,22,0.1)' : '1px solid transparent',
          pointerEvents: 'none'
        }}
      >
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', gap: '16px', pointerEvents: 'auto' }}>
          {view === 'BROWSE' && (
            <>
              <div
                onClick={() => {
                  setView('LANDING');
                  router.push(pathname);
                }}
                style={{
                  fontSize: '24px',
                  fontWeight: 800,
                  background: 'linear-gradient(to right, rgb(249, 115, 22), rgb(251, 146, 60), rgb(250, 204, 21))',
                  WebkitBackgroundClip: 'text',
                  WebkitTextFillColor: 'transparent',
                  letterSpacing: '-1px',
                  cursor: 'pointer',
                  userSelect: 'none'
                }}
              >
                Nebula
              </div>
              <button
                onClick={() => {
                  setView('LANDING');
                  router.push(pathname);
                }}
                style={{
                  padding: '6px 12px',
                  background: 'rgba(255,255,255,0.05)',
                  border: '1px solid rgba(255,255,255,0.1)',
                  borderRadius: '6px',
                  color: '#94a3b8',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '6px',
                  transition: 'all 0.2s',
                  marginLeft: '8px'
                }}
                onMouseEnter={(e) => { e.currentTarget.style.background = 'rgba(255,255,255,0.1)'; e.currentTarget.style.color = '#fff'; }}
                onMouseLeave={(e) => { e.currentTarget.style.background = 'rgba(255,255,255,0.05)'; e.currentTarget.style.color = '#94a3b8'; }}
              >
                ← Home
              </button>
            </>
          )}
        </div>

        {/* Navigation */}
        <nav style={{ display: 'flex', alignItems: 'center', gap: '24px', pointerEvents: 'auto' }}>
          <button
            suppressHydrationWarning={true}
            onClick={() => openSidebar('search')}
            style={{ background: 'transparent', border: 'none', color: '#94a3b8', fontSize: '13px', fontWeight: 600, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px' }}
            onMouseEnter={(e) => e.currentTarget.style.color = '#fff'}
            onMouseLeave={(e) => e.currentTarget.style.color = '#94a3b8'}
          >
            <Search size={14} suppressHydrationWarning={true} /> Search
          </button>

          {view !== 'LANDING' && (
            <button
              suppressHydrationWarning={true}
              onClick={() => {
                setView('BROWSE');
                router.push(pathname);
              }}
              style={{ background: 'transparent', border: 'none', color: view === 'BROWSE' ? '#fff' : '#94a3b8', fontSize: '13px', fontWeight: 600, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px' }}
              onMouseEnter={(e) => e.currentTarget.style.color = '#fff'}
              onMouseLeave={(e) => e.currentTarget.style.color = view === 'BROWSE' ? '#fff' : '#94a3b8'}
            >
              <Compass size={14} suppressHydrationWarning={true} /> Browse
            </button>
          )}

          {user ? (
            <div style={{ display: 'flex', alignItems: 'center', gap: '16px', paddingLeft: '16px', borderLeft: '1px solid rgba(255,255,255,0.1)' }}>
              <button
                aria-label="Open watchlist"
                suppressHydrationWarning={true}
                onClick={() => openSidebar('watchlist')}
                style={{ background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer' }}
              >
                <Bookmark size={18} suppressHydrationWarning={true} />
              </button>
              <button
                aria-label="Open diary"
                suppressHydrationWarning={true}
                onClick={() => openSidebar('diary')}
                style={{ background: 'transparent', border: 'none', color: '#94a3b8', cursor: 'pointer' }}
              >
                <Book size={18} suppressHydrationWarning={true} />
              </button>

              <div style={{ position: 'relative' }}>
                <div
                  role="button"
                  aria-label="Open account menu"
                  className="profile-toggle-btn"
                  suppressHydrationWarning={true}
                  onClick={(e) => {
                    e.stopPropagation();
                    setIsDropdownOpen(!isDropdownOpen);
                  }}
                  style={{
                    width: '40px', height: '40px', borderRadius: '50%',
                    background: 'linear-gradient(135deg, #f9731611, #f9731644)',
                    border: '1px solid rgba(249,115,22,0.3)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    cursor: 'pointer', position: 'relative',
                    boxShadow: isDropdownOpen ? '0 0 20px rgba(249,115,22,0.3)' : 'none',
                    transition: 'all 0.3s ease'
                  }}
                >
                  <UserIcon size={20} color="#f97316" suppressHydrationWarning={true} />
                  {unreadCount > 0 && (
                    <div
                      suppressHydrationWarning={true}
                      style={{
                        position: 'absolute', top: '-4px', right: '-4px',
                        background: '#ef4444', color: '#fff', fontSize: '10px', fontWeight: 900,
                        width: '18px', height: '18px', borderRadius: '50%',
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        border: '2px solid #000', boxShadow: '0 2px 8px rgba(239, 68, 68, 0.4)'
                      }}
                    >
                      {unreadCount}
                    </div>
                  )}
                </div>

                <AnimatePresence>
                  {isDropdownOpen && (
                    <motion.div
                      initial={{ opacity: 0, scale: 0.95, y: 10 }}
                      animate={{ opacity: 1, scale: 1, y: 0 }}
                      exit={{ opacity: 0, scale: 0.95, y: 10 }}
                      style={{
                        position: 'absolute', top: '50px', right: 0, width: '280px',
                        background: 'rgba(10, 10, 10, 0.95)', backdropFilter: 'blur(20px)',
                        borderRadius: '20px', border: '1px solid rgba(249,115,22,0.2)',
                        boxShadow: '0 20px 40px rgba(0,0,0,0.6)', padding: '12px',
                        zIndex: 1001, overflow: 'hidden'
                      }}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div style={{ padding: '8px 12px 16px', borderBottom: '1px solid rgba(255,255,255,0.05)', marginBottom: '8px' }}>
                        <p style={{ fontSize: '14px', fontWeight: 800, color: '#fff', margin: 0 }}>{profile?.username || user.email.split('@')[0]}</p>
                        <p style={{ fontSize: '11px', color: '#64748b', margin: '2px 0 0' }}>{user.email}</p>
                      </div>

                      <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                        <button
                          suppressHydrationWarning={true}
                          onClick={() => { setSelectedMovie(null); setActiveSidebar(null); setSelectedProfile(user); setIsDropdownOpen(false); }}
                          style={{ width: '100%', padding: '10px 12px', borderRadius: '10px', background: 'transparent', border: 'none', color: '#fff', fontSize: '13px', fontWeight: 600, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '10px', textAlign: 'left' }}
                        >
                          <UserCircle size={16} color="#f97316" suppressHydrationWarning={true} /> View Profile
                        </button>

                        <div style={{ padding: '8px 12px 4px' }}>
                          <p style={{ fontSize: '10px', fontWeight: 800, color: '#64748b', textTransform: 'uppercase', letterSpacing: '1px' }}>Notifications</p>
                        </div>

                        <div style={{ maxHeight: '200px', overflowY: 'auto' }} className="hide-scrollbar" onMouseEnter={markNotificationsAsRead}>
                          {notifications.length === 0 ? (
                            <p style={{ padding: '12px', fontSize: '12px', color: '#475569', textAlign: 'center', fontStyle: 'italic' }}>No new alerts</p>
                          ) : notifications.map((n) => {
                            const friendRequestId = typeof n.payload?.friend_request_id === 'string'
                              ? n.payload.friend_request_id
                              : null;
                            return (
                            <div key={n.id} style={{ padding: '10px 12px', borderRadius: '10px', background: n.read_at ? 'transparent' : 'rgba(249,115,22,0.05)', display: 'flex', gap: '10px', alignItems: 'center', marginBottom: '4px' }}>
                              <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: n.read_at ? 'transparent' : '#f97316' }} />
                              <div style={{ flex: 1 }}>
                                <p style={{ fontSize: '12px', color: '#fff', margin: 0 }}>
                                  <span style={{ fontWeight: 800, color: '#f97316' }}>{n.actor_username || (typeof n.payload?.username_snapshot === 'string' ? n.payload.username_snapshot : null) || 'Somebody'}</span> {notificationText(n)}
                                </p>
                                <p style={{ fontSize: '9px', color: '#475569', margin: '2px 0 0' }}>{new Date(n.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</p>
                                {n.type === 'friend_request_received' && friendRequestId && !handledRequests.has(friendRequestId) && (
                                  <div style={{ display: 'flex', gap: '6px', marginTop: '6px' }}>
                                    <button
                                      disabled={transitionRequest.isPending}
                                      onClick={() => transitionRequest.mutate({ requestId: friendRequestId, action: 'accept' })}
                                      style={{ border: 0, borderRadius: '6px', padding: '4px 8px', cursor: 'pointer', background: '#f97316', color: '#000', fontSize: '10px', fontWeight: 800 }}
                                    >Accept</button>
                                    <button
                                      disabled={transitionRequest.isPending}
                                      onClick={() => transitionRequest.mutate({ requestId: friendRequestId, action: 'reject' })}
                                      style={{ border: '1px solid #475569', borderRadius: '6px', padding: '4px 8px', cursor: 'pointer', background: 'transparent', color: '#94a3b8', fontSize: '10px' }}
                                    >Reject</button>
                                  </div>
                                )}
                              </div>
                            </div>
                            );
                          })}
                        </div>

                        <div style={{ height: '1px', background: 'rgba(255,255,255,0.05)', margin: '8px 0' }} />

                        <button
                          suppressHydrationWarning={true}
                          onClick={handleLogout}
                          style={{ width: '100%', padding: '10px 12px', borderRadius: '10px', background: 'rgba(239, 68, 68, 0.05)', border: 'none', color: '#ef4444', fontSize: '13px', fontWeight: 700, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '10px', textAlign: 'left' }}
                        >
                          <LogOut size={16} suppressHydrationWarning={true} /> Sign Out
                        </button>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </div>
          ) : (
            <button
              suppressHydrationWarning={true}
              onClick={() => setIsAuthModalOpen(true)}
              style={{
                padding: '8px 20px', borderRadius: '10px', background: 'rgba(255,255,255,0.05)',
                border: '1px solid rgba(255,255,255,0.1)', color: '#fff', fontSize: '13px', fontWeight: 700,
                cursor: 'pointer', transition: 'all 0.3s ease'
              }}
              onMouseEnter={(e) => { e.currentTarget.style.background = '#fff'; e.currentTarget.style.color = '#000'; }}
              onMouseLeave={(e) => { e.currentTarget.style.background = 'rgba(255,255,255,0.05)'; e.currentTarget.style.color = '#fff'; }}
            >
              Sign In
            </button>
          )}
        </nav>
      </header>

      <AuthModal isOpen={isAuthModalOpen} onClose={() => setIsAuthModalOpen(false)} />
      <DiaryPanel isOpen={activeSidebar === 'diary'} onClose={() => setActiveSidebar(null)} onMovieClick={(movie) => {
        setSelectedMovie(movie);
        setActiveSidebar(null);
      }} />
      <WatchlistPanel isOpen={activeSidebar === 'watchlist'} onClose={() => setActiveSidebar(null)} onMovieClick={(movie) => {
        setSelectedMovie(movie);
        setActiveSidebar(null);
      }} />
      <ProfileSearch
        isOpen={activeSidebar === 'search'}
        onClose={() => setActiveSidebar(null)}
        onSelectUser={(selectedUser) => {
          setSelectedProfile(selectedUser);
          setActiveSidebar(null);
        }}
      />
      <UserProfilePanel
        selectedUser={selectedProfile}
        isOpen={!!selectedProfile}
        onClose={() => setSelectedProfile(null)}
        onMovieClick={(movie) => {
          setSelectedMovie(movie);
          setSelectedProfile(null);
        }}
      />
    </>
  );
}
