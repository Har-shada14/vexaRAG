'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState('test@example.com');
  const [password, setPassword] = useState('TestPass123!');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleLogin = async () => {
    setError('');
    setLoading(true);

    try {
      // Login via proxy endpoint (avoids CORS issues)
      const res = await fetch('/api/auth-proxy', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });

      if (!res.ok) {
        const errData = await res.json();
        setError(errData.error || 'Invalid email or password');
        setLoading(false);
        return;
      }

      const data = await res.json();

      // Store JWT token and department
      localStorage.setItem('authToken', data.access_token);
      localStorage.setItem('selectedDepartment', 'hr-department');
      localStorage.setItem('userEmail', email);

      // Redirect directly to /app (which has the enterprise-brain UI)
      setTimeout(() => {
        window.location.href = '/app';
      }, 100);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
      setLoading(false);
    }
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
          marginBottom: '30px',
          textAlign: 'center',
        }}>
          Enterprise Brain
        </h1>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          <input
            type="email"
            placeholder="Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            style={{
              padding: '12px',
              border: '1px solid #B7C0C1',
              borderRadius: '6px',
              fontSize: '14px',
              fontFamily: 'inherit',
            }}
            disabled={loading}
          />

          <input
            type="password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            style={{
              padding: '12px',
              border: '1px solid #B7C0C1',
              borderRadius: '6px',
              fontSize: '14px',
              fontFamily: 'inherit',
            }}
            disabled={loading}
            onKeyPress={(e) => e.key === 'Enter' && handleLogin()}
          />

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
            onClick={handleLogin}
            disabled={loading}
            style={{
              padding: '12px',
              background: '#12A3A0',
              color: 'white',
              border: 'none',
              borderRadius: '6px',
              fontSize: '14px',
              fontWeight: '600',
              cursor: loading ? 'not-allowed' : 'pointer',
              opacity: loading ? 0.7 : 1,
              transition: 'all 0.3s',
              fontFamily: 'inherit',
            }}
            onMouseEnter={(e) => !loading && (e.currentTarget.style.background = '#0F7D82')}
            onMouseLeave={(e) => (e.currentTarget.style.background = '#12A3A0')}
          >
            {loading ? 'Logging in...' : 'Login'}
          </button>

          <div style={{
            textAlign: 'center',
            fontSize: '12px',
            color: '#6C7778',
            marginTop: '10px',
          }}>
            Demo: test@example.com / TestPass123!
          </div>
        </div>
      </div>
    </div>
  );
}
