'use client';

import { useEffect, type ReactNode } from 'react';
import { setSessionLostHandler } from '@/lib/api/client';
import { useAppStore } from '@/store/useAppStore';

export default function AuthBootstrap({ children }: { children: ReactNode }) {
  const status = useAppStore((state) => state.authStatus);
  const bootstrap = useAppStore((state) => state.bootstrapAuth);
  const clearAuth = useAppStore((state) => state.clearAuth);

  useEffect(() => {
    setSessionLostHandler(clearAuth);
    bootstrap();
    return () => setSessionLostHandler(null);
  }, [bootstrap, clearAuth]);

  if (status === 'unknown' || status === 'bootstrapping') {
    return <div role="status" aria-label="Restoring session" style={{ minHeight: '100vh', background: '#000' }} />;
  }
  return children;
}
