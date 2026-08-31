'use client';

export default function QuickActions({ actions }: { actions: any[] }) {
  return (
    <div className="rounded-2xl bg-white dark:bg-ink-800 border border-ink-100 dark:border-ink-700 p-6">
      <h2 className="text-lg font-semibold text-ink-900 dark:text-white mb-4">Quick Actions</h2>
      <div className="space-y-2">
        {actions.map((a, i) => (
          <button
            key={i}
            className="w-full text-left p-3 rounded-lg bg-ink-50 dark:bg-ink-700/50 hover:bg-teal-50 dark:hover:bg-teal-900/30 text-ink-700 dark:text-ink-200 hover:text-teal-700 dark:hover:text-teal-300 transition-colors font-medium text-sm"
          >
            {a.label}
          </button>
        ))}
      </div>
    </div>
  );
}
