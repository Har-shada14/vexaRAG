'use client';

export default function Loading() {
  return (
    <div className="flex items-center justify-center h-full">
      <div className="text-center">
        <div className="w-12 h-12 border-4 border-teal-500/30 border-t-teal-500 rounded-full animate-spin mx-auto mb-4" />
        <p className="text-ink-600 dark:text-ink-400">Loading dashboard...</p>
      </div>
    </div>
  );
}
