'use client';

import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Calendar, Pencil, Repeat, Trash2, X } from 'lucide-react';
import { useDiary } from '@/lib/api/hooks';
import { userMessage } from '@/lib/api/client';
import StarRating from './StarRating';
import type { DiaryChanges, MovieView } from '@/lib/api/types';
import type { GuestDiaryEntry } from '@/store/useAppStore';

interface DiaryPanelProps {
  isOpen: boolean;
  onClose: () => void;
  onMovieClick: (movie: MovieView) => void;
}

interface DiaryEditState extends DiaryChanges {
  id: string | number;
  date: string;
  review: string;
  rewatch: boolean;
  personalRating: number | null;
}

export default function DiaryPanel({ isOpen, onClose, onMovieClick }: DiaryPanelProps) {
  const { items, remove, update, isPending, error } = useDiary();
  const [editing, setEditing] = useState<DiaryEditState | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const beginEdit = (entry: GuestDiaryEntry) => setEditing({
    id: entry.dbId || entry.loggedAt,
    date: entry.date,
    review: entry.review || '',
    rewatch: Boolean(entry.rewatch),
    personalRating: entry.personalRating || null,
  });

  const saveEdit = async () => {
    if (!editing) return;
    setActionError(null);
    try {
      await update(editing.id, editing);
      setEditing(null);
    } catch (err) {
      setActionError(userMessage(err, 'Unable to update this diary entry.'));
    }
  };

  const removeEntry = async (id: string | number) => {
    setActionError(null);
    try {
      await remove(id);
    } catch (err) {
      setActionError(userMessage(err, 'Unable to delete this diary entry.'));
    }
  };

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} style={{ position: 'fixed', inset: 0, background: '#0008', backdropFilter: 'blur(4px)', zIndex: 8999 }} />
          <motion.aside initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }} style={{ position: 'fixed', top: 80, right: 0, width: 450, maxWidth: '100vw', height: 'calc(100vh - 80px)', background: '#0a0a0a', borderLeft: '1px solid #f9731633', zIndex: 9000, color: '#fff', display: 'flex', flexDirection: 'column' }}>
            <header style={{ padding: 24, borderBottom: '1px solid #ffffff0d', display: 'flex', justifyContent: 'space-between' }}>
              <div><h2 style={{ margin: 0, color: '#f97316' }}>Your Diary</h2><p style={{ color: '#64748b', fontSize: 13 }}>{items.length} films logged</p></div>
              <button aria-label="Close diary" onClick={onClose} style={{ background: '#ffffff0d', border: 0, color: '#94a3b8', padding: 0, borderRadius: '50%', width: 36, minWidth: 36, height: 36, flex: '0 0 36px', lineHeight: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}><X size={20} style={{ display: 'block' }} /></button>
            </header>
            {(actionError || error) && <p role="alert" style={{ color: '#fca5a5', padding: '0 24px' }}>{actionError || userMessage(error)}</p>}
            <div style={{ overflowY: 'auto', padding: 16, display: 'grid', gap: 14 }}>
              {!items.length && <p style={{ color: '#64748b', textAlign: 'center', marginTop: 80 }}>No movies logged yet.</p>}
              {items.map((entry) => {
                const id = entry.dbId || entry.loggedAt;
                return (
                  <article key={id} style={{ padding: 18, background: '#ffffff08', border: '1px solid #ffffff0d', borderRadius: 14 }}>
                    <div style={{ display: 'flex', gap: 14 }}>
                      {entry.poster && <img src={`https://image.tmdb.org/t/p/w92${entry.poster}`} alt="" onClick={() => onMovieClick(entry)} style={{ width: 50, height: 75, objectFit: 'cover', borderRadius: 6, cursor: 'pointer' }} />}
                      <div style={{ flex: 1 }}>
                        <strong>{entry.title}</strong>
                        <div style={{ color: '#64748b', fontSize: 11, display: 'flex', gap: 7, alignItems: 'center', marginTop: 6 }}><Calendar size={12} /> {new Date(entry.date).toLocaleDateString()} {entry.rewatch && <><Repeat size={12} /> Rewatch</>}</div>
                        <StarRating rating={entry.personalRating || 0} size={14} interactive={false} />
                      </div>
                      <button aria-label="Edit diary entry" onClick={() => beginEdit(entry)} disabled={isPending} style={iconButton}><Pencil size={15} /></button>
                      <button aria-label="Delete diary entry" onClick={() => removeEntry(id)} disabled={isPending} style={{ ...iconButton, color: '#ef4444' }}><Trash2 size={15} /></button>
                    </div>
                    {entry.review && <p style={{ color: '#94a3b8', fontStyle: 'italic', marginBottom: 0 }}>?{entry.review}?</p>}
                  </article>
                );
              })}
            </div>

            {editing && (
              <div role="dialog" aria-label="Edit diary entry" style={{ position: 'absolute', inset: 20, padding: 24, borderRadius: 18, background: '#111', border: '1px solid #f973164d', zIndex: 2, display: 'flex', flexDirection: 'column', gap: 16 }}>
                <h3>Edit diary entry</h3>
                <StarRating rating={editing.personalRating || 0} onRate={(personalRating) => setEditing({ ...editing, personalRating })} size={24} />
                <input aria-label="Watched date" type="date" value={editing.date} onChange={(event) => setEditing({ ...editing, date: event.target.value })} style={inputStyle} />
                <textarea aria-label="Review" value={editing.review} onChange={(event) => setEditing({ ...editing, review: event.target.value })} style={{ ...inputStyle, minHeight: 100 }} />
                <label><input type="checkbox" checked={editing.rewatch} onChange={(event) => setEditing({ ...editing, rewatch: event.target.checked })} /> Rewatch</label>
                <div style={{ display: 'flex', gap: 10 }}>
                  <button onClick={saveEdit} disabled={isPending} style={primaryButton}>Save changes</button>
                  <button onClick={() => setEditing(null)} disabled={isPending} style={secondaryButton}>Cancel</button>
                </div>
              </div>
            )}
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}

const iconButton = { background: 'transparent', border: 0, color: '#94a3b8', cursor: 'pointer', height: 30 };
const inputStyle = { background: '#ffffff0d', border: '1px solid #ffffff1a', borderRadius: 8, padding: 12, color: '#fff' };
const primaryButton = { padding: '11px 14px', borderRadius: 9, border: 0, background: '#f97316', fontWeight: 800, cursor: 'pointer' };
const secondaryButton = { ...primaryButton, background: '#ffffff0d', color: '#fff', border: '1px solid #ffffff1a' };
