'use client';

import React from 'react';

export default function DashboardLayout({ user, children }: { user: any; children: React.ReactNode }) {
  const handleLogout = async () => {
    try {
      await fetch('/api/auth/logout', { method: 'POST' });
      // Redirect to Vexa sign-in (OAuth) after logout
      // This clears the vexa-token cookie and lets user sign in with a different Vexa account
      // Use window.location.href for API endpoint redirect with callback URL
      window.location.href = '/api/auth/signin?callbackUrl=/dashboard';
    } catch (err) {
      console.error('Logout failed:', err);
    }
  };

  return (
    <div className="flex h-screen bg-ink-50 dark:bg-ink-950">
      {/* Sidebar */}
      <div className="w-60 border-r border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-800 p-4">
        <div className="text-xl font-bold text-teal-600 mb-8">Enterprise Brain</div>
        <nav className="space-y-2 text-sm">
          <a href="#" className="block px-3 py-2 rounded bg-teal-50 dark:bg-teal-900/30 text-teal-700 dark:text-teal-300 font-medium">
            Home
          </a>
          <a href="#" className="block px-3 py-2 rounded text-ink-600 dark:text-ink-300 hover:bg-ink-100 dark:hover:bg-ink-700">
            Meetings
          </a>
          <a href="#" className="block px-3 py-2 rounded text-ink-600 dark:text-ink-300 hover:bg-ink-100 dark:hover:bg-ink-700">
            Chat
          </a>
          <a href="#" className="block px-3 py-2 rounded text-ink-600 dark:text-ink-300 hover:bg-ink-100 dark:hover:bg-ink-700">
            Knowledge
          </a>
        </nav>
      </div>

      {/* Main content */}
      <div className="flex-1 flex flex-col">
        {/* Header */}
        <div className="h-14 border-b border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-800 px-6 flex items-center justify-between">
          <h1 className="text-lg font-semibold text-ink-900 dark:text-white">Dashboard</h1>
          {user && (
            <div className="flex items-center gap-4">
              <span className="text-sm text-ink-600 dark:text-ink-300">
                {user.email}
              </span>
              <button
                onClick={handleLogout}
                className="text-sm px-3 py-1 rounded bg-ink-100 dark:bg-ink-700 text-ink-700 dark:text-ink-300 hover:bg-ink-200 dark:hover:bg-ink-600 transition-colors"
              >
                Sign Out
              </button>
            </div>
          )}
        </div>

        {/* Scrollable content */}
        <div className="flex-1 overflow-auto p-6">
          {children}
        </div>
      </div>
    </div>
  );
}
