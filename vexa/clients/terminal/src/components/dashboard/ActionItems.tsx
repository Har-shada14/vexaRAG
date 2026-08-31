'use client';

export default function ActionItems({ actions }: { actions: any[] }) {
  return (
    <div className="rounded-2xl bg-white dark:bg-ink-800 border border-ink-100 dark:border-ink-700 p-6">
      <h2 className="text-lg font-semibold text-ink-900 dark:text-white mb-4">Action Items</h2>
      <div className="space-y-3">
        {actions.length === 0 ? (
          <p className="text-ink-500 dark:text-ink-400">No action items</p>
        ) : (
          actions.map((a, i) => (
            <div key={i} className="flex items-start gap-3 p-3 rounded-lg hover:bg-ink-50 dark:hover:bg-ink-700/50 transition-colors">
              <input
                type="checkbox"
                checked={a.done}
                className="mt-1 w-4 h-4 rounded border border-ink-300 dark:border-ink-600"
              />
              <div className="flex-1">
                <div className={`font-medium ${a.done ? 'text-ink-500 dark:text-ink-400 line-through' : 'text-ink-900 dark:text-white'}`}>
                  {a.text}
                </div>
                <div className="text-xs text-ink-500 dark:text-ink-400 mt-1">{a.owner}</div>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
