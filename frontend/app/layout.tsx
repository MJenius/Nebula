import './globals.css';
import QueryProvider from '@/components/QueryProvider';
import AuthBootstrap from '@/components/AuthBootstrap';
import GlobalHeader from '@/components/GlobalHeader';
import type { ReactNode } from 'react';

export const metadata = {
  title: 'Nebula - Semantic Movie Search',
  description: 'Discover movies through AI-powered semantic search',
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body suppressHydrationWarning>
        <QueryProvider>
          <AuthBootstrap>
            <GlobalHeader />
            {children}
          </AuthBootstrap>
        </QueryProvider>
      </body>
    </html>
  );
}
