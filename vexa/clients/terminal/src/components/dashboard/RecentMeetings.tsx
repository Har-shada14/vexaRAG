'use client';

export default function RecentMeetings({ meetings }: { meetings: any[] }) {
  return (
    <div className="rounded-2xl bg-white dark:bg-ink-800 border border-ink-100 dark:border-ink-700 p-6">
      <h2 className="text-lg font-semibold text-ink-900 dark:text-white mb-4">Recent Meetings</h2>
      <div className="space-y-3">
        {meetings.length === 0 ? (
          <p className="text-ink-500 dark:text-ink-400">No meetings yet</p>
        ) : (
          meetings.map((m, i) => (
            <button
              key={i}
              className="w-full text-left p-3 rounded-lg hover:bg-ink-50 dark:hover:bg-ink-700/50 transition-colors group"
            >
              <div className="flex items-start justify-between">
                <div>
                  <div className="font-medium text-ink-900 dark:text-white group-hover:text-teal-600 dark:group-hover:text-teal-300">
                    {m.title}
                  </div>
                  <div className="text-xs text-ink-500 dark:text-ink-400 mt-1">{m.meta}</div>
                </div>
                <div className={`px-2 py-1 rounded text-xs font-medium ${m.status === 'completed' ? 'bg-teal-50 dark:bg-teal-900/30 text-teal-700 dark:text-teal-300' : 'bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300'}`}>
                  {m.status === 'completed' ? '✓' : '●'}
                </div>
              </div>
            </button>
          ))
        )}
      </div>
    </div>
  );
}
