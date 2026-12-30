'use client';

import { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { X, UserCheck, UserPlus, Users } from 'lucide-react';
import { diaryItemToLog, socialApi, usersApi } from '@/lib/api';
import { userMessage } from '@/lib/api/client';
import { useAppStore } from '@/store/useAppStore';
import StarRating from './StarRating';
import type { ButtonHTMLAttributes, ReactNode } from 'react';
import type { DiaryItem, FriendAction, MovieView, PublicUser, RelationshipState, User } from '@/lib/api/types';

interface UserProfilePanelProps {
  selectedUser: Pick<User, 'id' | 'username'> | null;
  isOpen: boolean;
  onClose: () => void;
  onMovieClick: (movie: MovieView) => void;
}

interface StatProps {
  value: ReactNode;
  label: string;
}

interface ActionButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  primary?: boolean;
}

export default function UserProfilePanel({ selectedUser, isOpen, onClose, onMovieClick }: UserProfilePanelProps) {
  const currentUser = useAppStore((state) => state.user);
  const [profile, setProfile] = useState<PublicUser | null>(null);
  const [logs, setLogs] = useState<DiaryItem[]>([]);
  const [relationship, setRelationship] = useState<RelationshipState | null>(null);
  const [loading, setLoading] = useState(false);
  const [mutating, setMutating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isSelf = currentUser?.id === selectedUser?.id;

  const load = useCallback(async () => {
    if (!selectedUser?.username) return;
    setLoading(true);
    setError(null);
    try {
      const [profileData, diaryData, relationshipData] = await Promise.all([
        usersApi.profile(selectedUser.username),
        usersApi.diary(selectedUser.username),
        currentUser && !isSelf ? socialApi.relationship(selectedUser.id) : null,
      ]);
      setProfile(profileData);
      setLogs(diaryData.items);
      setRelationship(relationshipData);
    } catch (err) {
      setError(userMessage(err, 'Unable to load this profile.'));
    } finally {
      setLoading(false);
    }
  }, [currentUser, isSelf, selectedUser?.id, selectedUser?.username]);

  useEffect(() => {
    if (isOpen) load();
  }, [isOpen, load]);

  const mutate = async (action: () => Promise<unknown>) => {
    setMutating(true);
    setError(null);
    try {
      await action();
      await load();
    } catch (err) {
      setError(userMessage(err, 'Unable to update this relationship.'));
    } finally {
      setMutating(false);
    }
  };

  const follow = () => {
    if (!selectedUser) return;
    return mutate(() => relationship?.is_following
      ? socialApi.unfollow(selectedUser.id)
      : socialApi.follow(selectedUser.id));
  };
  const sendRequest = () => selectedUser
    ? mutate(() => socialApi.sendRequest(selectedUser.id))
    : undefined;
  const transition = (action: FriendAction) => {
    const requestId = relationship?.friend_request_id;
    if (!requestId) return;
    return mutate(() => socialApi.transitionRequest(requestId, action));
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={onClose}
            style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(8px)', zIndex: 20000 }}
          />
          <motion.aside
            initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }}
            style={{ position: 'fixed', top: 0, right: 0, width: '480px', maxWidth: '100vw', height: '100vh', background: '#0a0a0a', borderLeft: '1px solid rgba(249,115,22,0.2)', zIndex: 20001, color: '#fff', overflowY: 'auto' }}
          >
            <button aria-label="Close profile" onClick={onClose} style={{ position: 'absolute', top: 24, right: 24, background: '#ffffff0d', border: 0, color: '#94a3b8', padding: 8, borderRadius: '50%', cursor: 'pointer' }}>
              <X size={20} />
            </button>

            {loading ? (
              <div role="status" style={{ padding: 80, textAlign: 'center', color: '#f97316' }}>Loading profile?</div>
            ) : profile ? (
              <>
                <section style={{ padding: '42px 32px 28px', borderBottom: '1px solid #ffffff0d' }}>
                  <div style={{ width: 72, height: 72, borderRadius: 22, background: 'linear-gradient(135deg,#f97316,#f59e0b)', display: 'grid', placeItems: 'center', color: '#000' }}>
                    <UserPlus size={34} />
                  </div>
                  <h2 style={{ margin: '18px 0 4px', fontSize: '1.8rem' }}>{profile.username}</h2>
                  <p style={{ color: '#64748b', margin: 0 }}>Member since {new Date(profile.created_at).getFullYear()}</p>
                  <div style={{ display: 'flex', gap: 28, marginTop: 22 }}>
                    <Stat value={profile.diary_count} label="Films" />
                    <Stat value={profile.average_rating?.toFixed(1) || '0.0'} label="Avg rating" />
                    <Stat value={profile.follower_count} label="Followers" />
                    <Stat value={profile.following_count} label="Following" />
                  </div>

                  {currentUser && !isSelf && relationship && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 24 }}>
                      <ActionButton onClick={follow} disabled={mutating} primary={!relationship.is_following}>
                        {relationship.is_following ? <UserCheck size={17} /> : <UserPlus size={17} />}
                        {relationship.is_following ? 'Following' : 'Follow'}
                      </ActionButton>
                      {!relationship.status || ['rejected', 'cancelled'].includes(relationship.status) ? (
                        <ActionButton onClick={sendRequest} disabled={mutating}><Users size={17} /> Add Friend</ActionButton>
                      ) : relationship.status === 'accepted' ? (
                        <ActionButton disabled><Users size={17} /> Friends</ActionButton>
                      ) : relationship.direction === 'outgoing' ? (
                        <ActionButton onClick={() => transition('cancel')} disabled={mutating}>Cancel Request</ActionButton>
                      ) : (
                        <>
                          <ActionButton onClick={() => transition('accept')} disabled={mutating} primary>Accept</ActionButton>
                          <ActionButton onClick={() => transition('reject')} disabled={mutating}>Reject</ActionButton>
                        </>
                      )}
                    </div>
                  )}
                  {error && <p role="alert" style={{ color: '#fca5a5', fontSize: 13 }}>{error}</p>}
                </section>

                <section style={{ padding: 32 }}>
                  <h3 style={{ color: '#f97316', fontSize: 11, textTransform: 'uppercase', letterSpacing: 2 }}>Recent Activity</h3>
                  <div style={{ display: 'grid', gap: 14, marginTop: 18 }}>
                    {logs.map((log) => {
                      const movie = diaryItemToLog(log);
                      return (
                        <button key={log.id} onClick={() => onMovieClick(movie)} style={{ textAlign: 'left', color: '#fff', background: '#ffffff08', border: '1px solid #ffffff0d', borderRadius: 14, padding: 14, cursor: 'pointer' }}>
                          <strong>{log.title || `Movie ${log.movie_id}`}</strong>
                          <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginTop: 6 }}>
                            <StarRating rating={log.rating || 0} size={11} interactive={false} />
                            <span style={{ color: '#64748b', fontSize: 11 }}>{new Date(log.watched_at).toLocaleDateString()}</span>
                          </div>
                          {log.review && <p style={{ color: '#94a3b8', fontStyle: 'italic', marginBottom: 0 }}>?{log.review}?</p>}
                        </button>
                      );
                    })}
                    {!logs.length && <p style={{ color: '#64748b' }}>No films logged yet.</p>}
                  </div>
                </section>
              </>
            ) : <p role="alert" style={{ padding: 60, color: '#fca5a5' }}>{error || 'Profile not found.'}</p>}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}

function Stat({ value, label }: StatProps) {
  return <div><strong>{value}</strong><div style={{ color: '#64748b', fontSize: 10, textTransform: 'uppercase' }}>{label}</div></div>;
}

function ActionButton({ children, primary = false, ...props }: ActionButtonProps) {
  return (
    <button {...props} style={{ display: 'flex', gap: 7, alignItems: 'center', padding: '10px 14px', borderRadius: 10, border: primary ? 0 : '1px solid #ffffff1a', background: primary ? '#fff' : '#ffffff0d', color: primary ? '#000' : '#fff', fontWeight: 700, cursor: props.disabled ? 'not-allowed' : 'pointer' }}>
      {children}
    </button>
  );
}
