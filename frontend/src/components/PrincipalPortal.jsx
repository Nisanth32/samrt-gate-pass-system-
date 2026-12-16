import React, { useEffect, useState } from 'react';
import { BarChart3, Calendar, Download, RefreshCw, User } from 'lucide-react';
import api from '../services/api';
import ProfileCard from './ProfileCard';

function formatDt(val) {
  if (!val) return '—';
  try {
    return new Date(val).toLocaleString();
  } catch {
    return val;
  }
}

export default function PrincipalPortal({ activeTab, user, profile }) {
  const [analytics, setAnalytics] = useState(null);
  const [students, setStudents] = useState([]);
  const [deptFilter, setDeptFilter] = useState('');
  const [dateFilter, setDateFilter] = useState('');
  const [msg, setMsg] = useState({ type: '', text: '' });
  const [loading, setLoading] = useState(true);

  const loadAll = async (dept = deptFilter, dateVal = dateFilter) => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (dept) params.set('department', dept);
      if (dateVal) params.set('date', dateVal);
      const q = params.toString() ? `?${params.toString()}` : '';

      const stuParams = new URLSearchParams({ page_size: '100' });
      if (dept) stuParams.set('department', dept);

      const [anRes, stuRes] = await Promise.all([
        api.get(`/gate-passes/analytics/${q}`),
        api.get(`/students/?${stuParams.toString()}`),
      ]);
      setAnalytics(anRes.data?.data || null);
      setStudents(stuRes.data?.data?.items || []);
    } catch {
      // handled silently
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const downloadCsv = async (range) => {
    try {
      const params = new URLSearchParams({ range });
      if (deptFilter) params.set('department', deptFilter);
      if (dateFilter) params.set('date', dateFilter);
      const res = await api.get(`/gate-passes/export/?${params.toString()}`, { responseType: 'blob' });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `igce-principal-analytics-${range}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setMsg({ type: 'error', text: 'Unable to export CSV.' });
    }
  };

  const counts = analytics?.counts || {};
  const byDept = analytics?.by_department || [];
  const byReason = analytics?.by_reason || [];
  const recentPasses = analytics?.recent_passes || [];
  const maxDeptTotal = Math.max(1, ...byDept.map((d) => d.total || 0));
  const maxReasonTotal = Math.max(1, ...byReason.map((r) => r.count || 0));
  const activeDaysCount = new Set(
    recentPasses
      .filter((p) => p.exited_at || p.pass_state === 'EXITED' || p.pass_state === 'COMPLETED')
      .map((p) => new Date(p.exited_at || p.departure_time || p.created_at).toLocaleDateString())
  ).size;

  return (
    <>
      {msg.text && <div className={msg.type === 'error' ? 'error-box' : 'success-box'}>{msg.text}</div>}

      {activeTab === 'Overview' && (
        <>
          <div className="stats-grid">
            <div className="stat-card">
              <span>{dateFilter ? `Passes on ${dateFilter}` : 'Total Gate Passes'}</span>
              <strong>{counts.total ?? 0}</strong>
              <small>{activeDaysCount} active exit day(s)</small>
            </div>
            <div className="stat-card">
              <span>Departments Active</span>
              <strong>{byDept.length}</strong>
            </div>
            <div className="stat-card">
              <span>Currently Outside</span>
              <strong>{counts.exited ?? 0}</strong>
            </div>
            <div className="stat-card">
              <span>Returned to Campus</span>
              <strong>{counts.returned ?? 0}</strong>
            </div>
          </div>

          <ProfileCard user={user} profile={profile} />

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Institution Data Analysis</h3>
                <p>Filter student movement by date or department and download analytics reports.</p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Calendar size={15} />
                  <input
                    type="date"
                    style={{ width: 155 }}
                    value={dateFilter}
                    onChange={(e) => {
                      const v = e.target.value;
                      setDateFilter(v);
                      loadAll(deptFilter, v);
                    }}
                  />
                </div>
                <input
                  style={{ width: 150 }}
                  placeholder="Department (e.g. AIDS)"
                  value={deptFilter}
                  onChange={(e) => setDeptFilter(e.target.value)}
                />
                <button className="secondary-btn" onClick={() => loadAll(deptFilter, dateFilter)}>
                  Apply
                </button>
                {(deptFilter || dateFilter) && (
                  <button
                    className="secondary-btn"
                    onClick={() => {
                      setDeptFilter('');
                      setDateFilter('');
                      loadAll('', '');
                    }}
                  >
                    Clear
                  </button>
                )}
                <button className="secondary-btn" onClick={() => downloadCsv('weekly')}>
                  <Download size={14} /> Weekly CSV
                </button>
                <button className="primary-btn" onClick={() => downloadCsv('all')}>
                  <Download size={14} /> Export CSV
                </button>
              </div>
            </div>
          </div>

          <div className="grid-2">
            <div className="panel">
              <div className="panel-head">
                <div>
                  <h3><BarChart3 size={16} style={{ verticalAlign: 'middle', marginRight: 6 }} />Students by Department</h3>
                  <p>How many students went out from each department</p>
                </div>
              </div>
              {byDept.length === 0 ? (
                <p className="muted">No department data for the selected filter.</p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {byDept.map((d) => {
                    const pct = Math.round(((d.total || 0) / maxDeptTotal) * 100);
                    return (
                      <div key={d.department}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, marginBottom: 5 }}>
                          <b>{d.department}</b>
                          <span><b>{d.total}</b> student(s) · Outside: {d.exited} · Returned: {d.returned}</span>
                        </div>
                        <div style={{ height: 10, background: '#e2e8f0', borderRadius: 999, overflow: 'hidden' }}>
                          <div style={{ width: `${pct}%`, height: '100%', background: 'linear-gradient(90deg, #0f172a, #1e3a8a)', borderRadius: 999 }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="panel">
              <div className="panel-head">
                <div>
                  <h3><BarChart3 size={16} style={{ verticalAlign: 'middle', marginRight: 6 }} />Reasons Breakdown</h3>
                  <p>Why students requested campus exit</p>
                </div>
              </div>
              {byReason.length === 0 ? (
                <p className="muted">No reason data for the selected filter.</p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {byReason.map((r) => {
                    const pct = Math.round(((r.count || 0) / maxReasonTotal) * 100);
                    return (
                      <div key={r.reason}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 13, marginBottom: 5 }}>
                          <b>{r.reason}</b>
                          <span><b>{r.count}</b></span>
                        </div>
                        <div style={{ height: 10, background: '#e2e8f0', borderRadius: 999, overflow: 'hidden' }}>
                          <div style={{ width: `${pct}%`, height: '100%', background: '#2563eb', borderRadius: 999 }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Full Campus Movement History</h3>
                <p>Complete student movement history with passport photo, department, destination, reason, and gate times.</p>
              </div>
              <button className="secondary-btn" onClick={() => loadAll(deptFilter, dateFilter)}>
                <RefreshCw size={14} /> Refresh
              </button>
            </div>
            {loading ? (
              <p className="muted">Loading movement data...</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Student</th>
                      <th>Department &amp; Year</th>
                      <th>Destination &amp; Reason</th>
                      <th>Out Time</th>
                      <th>Return Time</th>
                      <th>Gate Movement</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentPasses.length === 0 ? (
                      <tr><td colSpan={6} className="muted">No records found for this filter.</td></tr>
                    ) : (
                      recentPasses.map((p) => (
                        <tr key={p.id}>
                          <td>
                            <div className="student-cell">
                              {p.photo_url ? (
                                <img src={p.photo_url} alt="" className="student-photo" />
                              ) : (
                                <div className="student-photo"><User size={16} /></div>
                              )}
                              <div>
                                <b>{p.student_name}</b>
                                <div className="muted" style={{ fontSize: 11 }}>{p.student_code || '—'} · {p.hostel_or_residence || ''}</div>
                              </div>
                            </div>
                          </td>
                          <td><b>{p.department || '—'}</b><div className="muted" style={{ fontSize: 12 }}>{p.academic_year || ''}</div></td>
                          <td><b>{p.destination}</b><div className="muted" style={{ fontSize: 12 }}>{p.reason}</div></td>
                          <td style={{ fontSize: 12 }}>{formatDt(p.exited_at || p.departure_time)}</td>
                          <td style={{ fontSize: 12 }}>{p.returned_at ? formatDt(p.returned_at) : p.expected_return_time ? formatDt(p.expected_return_time) : 'One-way'}</td>
                          <td>
                            <span className="badge">
                              {p.pass_state === 'EXITED'
                                ? 'Exited Gate'
                                : p.pass_state === 'COMPLETED'
                                ? 'Returned'
                                : p.pass_state === 'ACTIVE'
                                ? 'Pass Issued'
                                : 'Pending'}
                            </span>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {activeTab === 'People' && (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>All Campus Students ({students.length})</h3>
              <p>Directory across all departments.</p>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Student</th>
                  <th>Register No</th>
                  <th>Department</th>
                  <th>Year</th>
                  <th>Gender</th>
                  <th>Hostel / Day Scholar</th>
                  <th>Email</th>
                </tr>
              </thead>
              <tbody>
                {students.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <div className="student-cell">
                        {s.photo_url ? <img src={s.photo_url} alt="" className="student-photo" /> : <div className="student-photo">{(s.full_name || 'S')[0]}</div>}
                        <b>{s.full_name || 'Student'}</b>
                      </div>
                    </td>
                    <td>{s.student_code || '—'}</td>
                    <td>{s.department || '—'}</td>
                    <td>{s.academic_year || '—'}</td>
                    <td>{s.gender || '—'}</td>
                    <td>{s.hostel_or_residence || '—'}</td>
                    <td>{s.email || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </>
  );
}
