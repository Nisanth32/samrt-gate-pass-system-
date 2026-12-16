import React, { useEffect, useState } from 'react';
import {
  ArrowUpRight,
  Bell,
  ClipboardList,
  FilePlus2,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanLine,
  Users,
} from 'lucide-react';
import api from './services/api';
import OtpResetModal from './components/OtpResetModal';
import StudentPortal from './components/StudentPortal';
import HodPortal from './components/HodPortal';
import SecurityPortal from './components/SecurityPortal';
import PrincipalPortal from './components/PrincipalPortal';

const roleNames = {
  STUDENT: 'Student',
  HOD: 'Head of Department',
  PRINCIPAL: 'Principal',
  SECURITY: 'Security / Watchman',
};

function Login({ onLogin }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [showOtp, setShowOtp] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const { data } = await api.post('/auth/login/', { email, password });
      const payload = data.data;
      localStorage.setItem('access_token', payload.tokens.access_token);
      localStorage.setItem('refresh_token', payload.tokens.refresh_token);
      onLogin(payload.user);
    } catch (err) {
      setError(
        err.response?.data?.error?.message ||
          err.response?.data?.message ||
          err.response?.data?.detail ||
          'Unable to sign in. Check your details and backend connection.'
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="login-center-page">
      <section className="login-card">
        <div className="login-logo-wrap">
          <img
            src="/igce-logo.jpg"
            alt="Indra Ganesan College of Engineering"
            className="login-logo-img"
          />
          <h1>Welcome to Indra Ganesan College of Engineering</h1>
          <p>Smart Gate Pass Portal</p>
        </div>

        <form onSubmit={submit}>
          <label>User ID / Email</label>
          <input
            type="email"
            placeholder="you@igce.edu"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
          <label>Password</label>
          <input
            type="password"
            placeholder="Enter your password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          {error && <div className="error-box">{error}</div>}
          <button className="primary-btn full" disabled={busy}>
            {busy ? 'Signing in...' : 'Sign in'} <ArrowUpRight size={17} />
          </button>
        </form>

        <div style={{ marginTop: 16, textAlign: 'center' }}>
          <button type="button" className="link-btn" onClick={() => setShowOtp(true)}>
            Forgot password?
          </button>
        </div>
        <div className="login-footer-note">
          Indra Ganesan College of Engineering · Campus Access Control
        </div>
      </section>

      {showOtp && <OtpResetModal initialEmail={email} onClose={() => setShowOtp(false)} />}
    </main>
  );
}

function Dashboard({ user, onLogout }) {
  const [active, setActive] = useState('Overview');
  const [mobileOpen, setMobileOpen] = useState(false);
  const [pendingCount, setPendingCount] = useState(0);
  const [notifications, setNotifications] = useState([]);
  const [profile, setProfile] = useState(null);
  const [showOtp, setShowOtp] = useState(false);
  const [confirmLogout, setConfirmLogout] = useState(false);

  const role = user?.role || 'STUDENT';

  const nav =
    role === 'STUDENT'
      ? [
          { name: 'Overview', icon: LayoutDashboard },
          { name: 'Apply Gate Pass', icon: FilePlus2 },
          { name: 'My Applications', icon: ClipboardList },
          { name: 'Notifications', icon: Bell },
        ]
      : role === 'SECURITY'
      ? [
          { name: 'Overview', icon: LayoutDashboard },
          { name: 'Verify QR Pass', icon: ScanLine },
          { name: 'Gate Activity', icon: ClipboardList },
          { name: 'Notifications', icon: Bell },
        ]
      : role === 'HOD'
      ? [
          { name: 'Overview', icon: LayoutDashboard },
          { name: 'Pending Approvals', icon: ClipboardList },
          { name: 'Students', icon: Users },
          { name: 'Notifications', icon: Bell },
        ]
      : [
          { name: 'Overview', icon: LayoutDashboard },
          { name: 'People', icon: Users },
          { name: 'Notifications', icon: Bell },
        ];

  const loadNotifications = async () => {
    try {
      const res = await api.get('/notifications/?page_size=30');
      setNotifications(res.data?.data?.items || []);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    api
      .get('/auth/me/')
      .then((res) => {
        if (res.data?.data?.profile) {
          setProfile(res.data.data.profile);
        }
      })
      .catch(() => {});

    loadNotifications();
    const timer = setInterval(loadNotifications, 30000);
    return () => clearInterval(timer);
  }, []);

  const markRead = async (id) => {
    try {
      await api.post(`/notifications/${id}/read/`);
      await loadNotifications();
    } catch {
      // ignore
    }
  };

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const logout = async () => {
    try {
      await api.post('/auth/logout/', { refresh_token: localStorage.getItem('refresh_token') });
    } catch {
      // ignore
    }
    localStorage.clear();
    onLogout();
  };

  return (
    <div className="app-shell">
      {mobileOpen && <div className="mobile-backdrop" onClick={() => setMobileOpen(false)} />}

      <aside className={`sidebar ${mobileOpen ? 'open' : ''}`}>
        <div className="sidebar-top">
          <div className="brand">
            <img src="/igce-logo.jpg" alt="IGCE" className="brand-logo" />
            <div>
              <b>IGCE SmartGate</b>
              <small>Indra Ganesan College</small>
            </div>
          </div>

          <div className="workspace-label">{roleNames[role]}</div>
          <nav>
            {nav.map((item) => (
              <button
                key={item.name}
                className={`nav-item ${active === item.name ? 'selected' : ''}`}
                onClick={() => {
                  setActive(item.name);
                  setMobileOpen(false);
                }}
              >
                <item.icon size={17} />
                <span>{item.name}</span>
                {item.name === 'Pending Approvals' && pendingCount > 0 && (
                  <i className="nav-count">{pendingCount}</i>
                )}
                {item.name === 'Notifications' && unreadCount > 0 && (
                  <i className="nav-count">{unreadCount}</i>
                )}
              </button>
            ))}
          </nav>
        </div>

        <div className="sidebar-bottom">
          <button className="nav-item" onClick={() => setShowOtp(true)}>
            <KeyRound size={17} />
            <span>Change Password (OTP)</span>
          </button>
          <button className="nav-item" onClick={() => setConfirmLogout(true)}>
            <LogOut size={17} />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <button className="mobile-menu" onClick={() => setMobileOpen(!mobileOpen)} aria-label="Toggle Menu">
              <Menu size={18} />
            </button>
            <div className="topbar-title">
              <span>Indra Ganesan College of Engineering</span> <span>/</span> <b>{active}</b>
            </div>
          </div>

          <div className="top-actions">
            <button className="icon-btn" onClick={() => setActive('Notifications')} title="Notifications">
              <Bell size={18} />
              {unreadCount > 0 && <span className="notif-dot" />}
            </button>
            <div className="profile-chip">
              <div className="avatar">
                {profile?.photo_url ? (
                  <img src={profile.photo_url} alt="" />
                ) : (
                  (user?.full_name || 'U').slice(0, 1).toUpperCase()
                )}
              </div>
              <div>
                <b>{user?.full_name || 'Campus User'}</b>
                <small>{roleNames[role]}</small>
              </div>
            </div>
          </div>
        </header>

        <div className="page-content">
          {active === 'Overview' && (
            <section className="hero-banner">
              <div>
                <span className="eyebrow" style={{ color: '#bfdbfe' }}>
                  {roleNames[role]} Portal ·{' '}
                  {new Date().toLocaleDateString(undefined, {
                    weekday: 'long',
                    month: 'short',
                    day: 'numeric',
                    year: 'numeric',
                  })}
                </span>
                <h2>Welcome back, {user?.full_name || 'Campus User'}</h2>
                <p>Indra Ganesan College of Engineering — Smart Gate Pass System</p>
              </div>
              <div className="hero-meta">
                <div className="live-pill">
                  <span /> System Operational
                </div>
              </div>
            </section>
          )}
          {active === 'Notifications' ? (
            <div className="panel">
              <div className="panel-head">
                <div>
                  <h3>Notifications &amp; Alerts</h3>
                  <p>5-minute approval reminders, gate scans, and overdue campus return alerts.</p>
                </div>
                <button className="secondary-btn" onClick={loadNotifications}>Refresh</button>
              </div>
              {notifications.length === 0 ? (
                <p className="muted">No notifications yet.</p>
              ) : (
                <div className="notif-list">
                  {notifications.map((n) => (
                    <div key={n.id} className={`notif-item ${n.is_read ? '' : 'unread'}`}>
                      <div>
                        <b>{n.title}</b>
                        <div className="muted" style={{ fontSize: 13, marginTop: 2 }}>{n.message}</div>
                        <div className="muted" style={{ fontSize: 11, marginTop: 4 }}>
                          {n.created_at ? new Date(n.created_at).toLocaleString() : ''}
                        </div>
                      </div>
                      {!n.is_read && (
                        <button className="secondary-btn" onClick={() => markRead(n.id)}>
                          Mark read
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : role === 'STUDENT' ? (
            <StudentPortal activeTab={active} setActiveTab={setActive} user={user} profile={profile} />
          ) : role === 'HOD' ? (
            <HodPortal activeTab={active} setPendingCount={setPendingCount} user={user} profile={profile} />
          ) : role === 'SECURITY' ? (
            <SecurityPortal activeTab={active} user={user} profile={profile} />
          ) : (
            <PrincipalPortal activeTab={active} user={user} profile={profile} />
          )}
        </div>
      </main>

      {showOtp && <OtpResetModal initialEmail={user?.email || ''} onClose={() => setShowOtp(false)} />}

      {confirmLogout && (
        <div className="modal-backdrop">
          <div className="modal-card" style={{ maxWidth: 380 }}>
            <div className="modal-head">
              <h3>Confirm Sign Out</h3>
            </div>
            <p className="muted" style={{ marginBottom: 20 }}>
              Are you sure you want to sign out of <b>{user?.email || 'your account'}</b>?
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button type="button" className="secondary-btn" onClick={() => setConfirmLogout(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="primary-btn"
                onClick={() => {
                  setConfirmLogout(false);
                  logout();
                }}
              >
                <LogOut size={15} /> Yes, Sign Out
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem('smartgate_user'));
    } catch {
      return null;
    }
  });

  useEffect(() => {
    const expire = () => setUser(null);
    window.addEventListener('smartgate:session-expired', expire);
    return () => window.removeEventListener('smartgate:session-expired', expire);
  }, []);

  const login = (u) => {
    localStorage.setItem('smartgate_user', JSON.stringify(u));
    setUser(u);
  };

  return user ? (
    <Dashboard
      user={user}
      onLogout={() => {
        localStorage.removeItem('smartgate_user');
        setUser(null);
      }}
    />
  ) : (
    <Login onLogin={login} />
  );
}
