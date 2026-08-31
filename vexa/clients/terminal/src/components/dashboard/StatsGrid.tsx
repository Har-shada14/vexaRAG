'use client';

const accentClasses: Record<string, { bar: string; text: string; ring: string }> = {
  teal: { bar: 'bg-teal-500', text: 'text-teal-600 dark:text-teal-300', ring: 'ring-teal-500/30' },
  coral: { bar: 'bg-coral-500', text: 'text-coral-600 dark:text-coral-300', ring: 'ring-coral-500/30' },
  violet: { bar: 'bg-violet-500', text: 'text-violet-600 dark:text-violet-300', ring: 'ring-violet-500/30' },
};

export default function StatsGrid({ stats }: { stats: any[] }) {
  const max = Math.max(...stats.map(s => s.value || 0), 1);

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
      {stats.map((s, i) => {
        const a = accentClasses[s.accent as keyof typeof accentClasses] || accentClasses.teal;
        const pct = Math.round(((s.value || 0) / max) * 100);

        return (
          <div
            key={s.key}
            className="rounded-2xl p-5 bg-white dark:bg-ink-800 border border-ink-100 dark:border-ink-700 hover:ring-1 hover:ring-teal-500/30 transition-all"
          >
            <div className={`w-9 h-9 rounded-xl flex items-center justify-center mb-3 ${a.text} bg-opacity-10 ${a.text.split(' ')[0]}`}>
              📊
            </div>
            <div className="text-3xl font-extrabold text-ink-900 dark:text-white">{s.value}</div>
            <div className="text-xs text-ink-500 dark:text-ink-300 mt-1">{s.label}</div>
            <div className="mt-3.5 h-1.5 rounded-full bg-ink-100 dark:bg-ink-700 overflow-hidden">
              <div className={`h-full ${a.bar} rounded-full`} style={{ width: `${pct}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}
