'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';

interface Department {
  id: string;
  name: string;
}

export default function DepartmentSelectPage() {
  const router = useRouter();
  const [departments, setDepartments] = useState<Department[]>([]);
  const [selectedDept, setSelectedDept] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const fetchDepartments = async () => {
      try {
        const token = localStorage.getItem('authToken');
        if (!token) {
          router.push('/login');
          return;
        }

        const res = await fetch('/api/knowledge-graph/departments', {
          headers: { 'Authorization': `Bearer ${token}` }
        });

        if (!res.ok) throw new Error('Failed to fetch departments');

        const data = await res.json();
        setDepartments(data.departments || []);

        // Auto-select first department if available
        if (data.departments?.length > 0) {
          setSelectedDept(data.departments[0].id);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load departments');
      } finally {
        setLoading(false);
      }
    };

    fetchDepartments();
  }, [router]);

  const handleContinue = () => {
    if (!selectedDept) {
      setError('Please select a department');
      return;
    }

    // Store selected department
    localStorage.setItem('selectedDepartment', selectedDept);

    // Redirect to app
    router.push('/app');
  };

  return (
    <div style={{
      position: 'relative',
      width: '100%',
      height: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      background: 'linear-gradient(135deg, #12A3A0 0%, #0F7D82 100%)',
    }}>
      <div style={{
        background: 'white',
        borderRadius: '12px',
        boxShadow: '0 10px 40px rgba(0, 0, 0, 0.2)',
        padding: '40px',
        width: '100%',
        maxWidth: '400px',
      }}>
        <h1 style={{
          fontSize: '28px',
          fontWeight: 'bold',
          color: '#0B0E0F',
          marginBottom: '10px',
          textAlign: 'center',
        }}>
          Select Department
        </h1>

        <p style={{
          fontSize: '14px',
          color: '#6C7778',
          textAlign: 'center',
          marginBottom: '30px',
        }}>
          Choose which department's data you want to access
        </p>

        {loading ? (
          <div style={{ textAlign: 'center', color: '#6C7778' }}>
            Loading departments...
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            {departments.length > 0 ? (
              <>
                {departments.map((dept) => (
                  <label
                    key={dept.id}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      padding: '12px',
                      border: selectedDept === dept.id ? '2px solid #12A3A0' : '1px solid #B7C0C1',
                      borderRadius: '6px',
                      cursor: 'pointer',
                      background: selectedDept === dept.id ? '#F0F8F8' : 'white',
                      transition: 'all 0.2s',
                    }}
                  >
                    <input
                      type="radio"
                      name="department"
                      value={dept.id}
                      checked={selectedDept === dept.id}
                      onChange={(e) => setSelectedDept(e.target.value)}
                      style={{
                        width: '18px',
                        height: '18px',
                        cursor: 'pointer',
                        marginRight: '12px',
                      }}
                    />
                    <span style={{ fontSize: '14px', color: '#0B0E0F' }}>
                      {dept.name}
                    </span>
                  </label>
                ))}

                {error && (
                  <div style={{
                    color: '#E85D48',
                    fontSize: '13px',
                    padding: '10px',
                    background: '#FDECEA',
                    borderRadius: '6px',
                    textAlign: 'center',
                  }}>
                    {error}
                  </div>
                )}

                <button
                  onClick={handleContinue}
                  style={{
                    padding: '12px',
                    background: '#12A3A0',
                    color: 'white',
                    border: 'none',
                    borderRadius: '6px',
                    fontSize: '14px',
                    fontWeight: '600',
                    cursor: 'pointer',
                    transition: 'all 0.3s',
                    marginTop: '10px',
                  }}
                  onMouseEnter={(e) => (e.currentTarget.style.background = '#0F7D82')}
                  onMouseLeave={(e) => (e.currentTarget.style.background = '#12A3A0')}
                >
                  Continue
                </button>
              </>
            ) : (
              <div style={{ color: '#E85D48', textAlign: 'center' }}>
                No departments available
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
