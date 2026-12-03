import type { Metadata } from 'next';
import './globals.css';
import '../styles/globals.css';
import { Providers } from './providers';

export const metadata: Metadata = {
  title: 'Nexus Trader — محطة التداول الذكية',
  description: 'محطة تداول ذكية متعددة الوكلاء',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="ar" dir="rtl" className="dark arabic-ui" suppressHydrationWarning>
      <body
        className="font-sans antialiased"
        style={{ background: 'var(--bg-primary)' }}
      >
        <Providers>
          <div className="relative min-h-screen bg-matrix">
            {children}
          </div>
        </Providers>
      </body>
    </html>
  );
}