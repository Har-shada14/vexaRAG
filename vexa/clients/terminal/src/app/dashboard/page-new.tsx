'use client';

import { useEffect, useState } from 'react';
import DashboardLayout from '@/components/dashboard/DashboardLayout';
import StatsGrid from '@/components/dashboard/StatsGrid';
import RecentMeetings from '@/components/dashboard/RecentMeetings';
import ActionItems from '@/components/dashboard/ActionItems';
import QuickActions from '@/components/dashboard/QuickActions';
import Loading from '@/components/dashboard/Loading';
import ErrorState from '@/components/dashboard/ErrorState';

export default function DashboardPageNew() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [dashboardData, setDashboardData] = useState<any>(null);

  useEffect(() => {
    const fetchDashboardData = async () => {
      try {
        setLoading(true);
        setError(null);

        // Fetch real dashboard data from backend
        const response = await fetch('/api/dashboard', {
          headers: {
            'Authorization': `Bearer ${localStorage.getItem('authToken') || ''}`,
            'Content-Type': 'application/json',
          },
        });

        if (!response.ok) {
          throw new Error(`Backend returned ${response.status}: ${response.statusText}`);
        }

        const data = await response.json();
        setDashboardData(data);
      } catch (err) {
        const errorMessage = err instanceof Error ? err.message : 'Failed to load dashboard data';
        setError(errorMessage);
        console.error('Dashboard data fetch error:', errorMessage);
      } finally {
        setLoading(false);
      }
    };

    fetchDashboardData();
  }, []);

  if (error) {
    return <ErrorState message={error} />;
  }

  if (loading || !dashboardData) {
    return <Loading />;
  }

  return (
    <DashboardLayout user={dashboardData.user}>
      <div className="space-y-8">
        <StatsGrid stats={dashboardData.stats} />

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          <div className="lg:col-span-2 space-y-8">
            <RecentMeetings meetings={dashboardData.meetings} />
            <ActionItems actions={dashboardData.actions} />
          </div>

          <div>
            <QuickActions actions={dashboardData.quickActions} />
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
