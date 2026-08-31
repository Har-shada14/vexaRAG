'use client';

export default function ErrorState({ message }: { message: string }) {
  return (
    <div className="flex items-center justify-center h-full">
      <div className="text-center bg-coral-50 dark:bg-coral-900/30 border border-coral-200 dark:border-coral-700 rounded-xl p-8 max-w-md">
        <div className="text-4xl mb-4">⚠️</div>
        <h2 className="font-semibold text-coral-700 dark:text-coral-300 mb-2">Unable to load dashboard</h2>
        <p className="text-sm text-coral-600 dark:text-coral-400 mb-4">{message}</p>
        <button
          onClick={() => window.location.reload()}
          className="px-4 py-2 bg-coral-500 text-white rounded-lg hover:bg-coral-600 transition-colors text-sm font-medium"
        >
          Try again
        </button>
      </div>
    </div>
  );
}
