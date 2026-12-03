'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { Eye, EyeOff, Zap, Shield } from 'lucide-react';
import { t } from '@/lib/i18n';

export default function LoginPage() {
  const router = useRouter();
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [credentials, setCredentials] = useState({ username: '', password: '' });
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');

    try {
      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:9000'}/api/v2/auth/login`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(credentials),
        }
      );

      if (!res.ok) {
        throw new Error(t('invalidCredentials'));
      }

      const data = await res.json();
      localStorage.setItem('nexus-token', data.token);
      router.push('/dashboard');
    } catch {
      setError(t('authFailed'));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-md space-y-8">
        {/* Logo */}
        <div className="text-center">
          <div className="inline-flex items-center gap-3 mb-4">
            <div className="relative">
              <Zap className="h-10 w-10 text-neon-green" />
              <div className="absolute inset-0 blur-md bg-neon-green/20 rounded-full" />
            </div>
            <h1 className="text-4xl font-bold tracking-tight">
              <span className="gradient-text">NEXUS</span>
              <span className="text-text-primary ml-2">TRADER</span>
            </h1>
          </div>
          <p className="text-text-muted text-sm">
            {t('appDescription')}
          </p>
        </div>

        {/* Login Card */}
        <div className="neon-card p-8">
          <div className="flex items-center gap-2 mb-6">
            <Shield className="h-5 w-5 text-neon-purple" />
            <h2 className="text-lg font-semibold text-text-primary">
              {t('secureAccess')}
            </h2>
          </div>

          <form onSubmit={handleSubmit} className="space-y-5">
            {/* Username */}
            <div className="space-y-2">
              <label
                htmlFor="username"
                className="text-sm font-medium text-text-secondary"
              >
                {t('username')}
              </label>
              <input
                id="username"
                type="text"
                value={credentials.username}
                onChange={(e) =>
                  setCredentials((prev) => ({
                    ...prev,
                    username: e.target.value,
                  }))
                }
                className="neon-input w-full"
                placeholder={t('enterUsername')}
                autoComplete="username"
                required
              />
            </div>

            {/* Password */}
            <div className="space-y-2">
              <label
                htmlFor="password"
                className="text-sm font-medium text-text-secondary"
              >
                {t('password')}
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  value={credentials.password}
                  onChange={(e) =>
                    setCredentials((prev) => ({
                      ...prev,
                      password: e.target.value,
                    }))
                  }
                  className="neon-input w-full pr-10"
                  placeholder={t('enterPassword')}
                  autoComplete="current-password"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-secondary transition-colors"
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>

            {/* Error */}
            {error && (
              <div className="text-sm text-neon-red bg-neon-red/10 border border-neon-red/20 rounded-lg p-3">
                {error}
              </div>
            )}

            {/* Submit */}
            <button
              type="submit"
              disabled={isLoading}
              className="neon-button w-full py-3 text-sm uppercase tracking-wider disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoading ? (
                <span className="flex items-center justify-center gap-2">
                  <svg
                    className="animate-spin h-4 w-4"
                    viewBox="0 0 24 24"
                  >
                    <circle
                      className="opacity-25"
                      cx="12"
                      cy="12"
                      r="10"
                      stroke="currentColor"
                      strokeWidth="4"
                      fill="none"
                    />
                    <path
                      className="opacity-75"
                      fill="currentColor"
                      d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
                    />
                  </svg>
                  {t('authenticating')}
                </span>
              ) : (
                t('accessTerminal')
              )}
            </button>
          </form>

          {/* Footer */}
          <div className="mt-6 pt-4 border-t border-border-primary">
            <p className="text-xs text-text-muted text-center">
              {t('encryptionFooter')}
            </p>
          </div>
        </div>

        {/* Version */}
        <p className="text-center text-xs text-text-muted">
          {t('versionLine')}
        </p>
      </div>
    </div>
  );
}
