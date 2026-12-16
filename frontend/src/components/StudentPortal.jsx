import React, { useEffect, useState } from 'react';
import { QRCodeCanvas } from 'qrcode.react';
import { Download, FilePlus2, QrCode, RefreshCw, XCircle } from 'lucide-react';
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

export default function StudentPortal({ activeTab, setActiveTab, user, profile: sharedProfile }) {
  const [profile, setProfile] = useState(sharedProfile || null);
  const [passes, setPasses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState({ type: '', text: '' });

  // Apply Gate Pass form
  const [reason, setReason] = useState('');
  const [destination, setDestination] = useState('');
  const [category, setCategory] = useState('PERSONAL');
  const [departureTime, setDepartureTime] = useState('');
  const [hasReturnTime, setHasReturnTime] = useState(true);
  const [expectedReturnTime, setExpectedReturnTime] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (sharedProfile) setProfile(sharedProfile);
  }, [sharedProfile]);

  const loadData = async () => {
    setLoading(true);
    try {
      const requests = [api.get('/gate-passes/?page_size=50')];
      if (!sharedProfile) {
        requests.push(api.get('/students/profile/'));
      }
      const [passRes, profRes] = await Promise.all(requests);
      setPasses(passRes.data?.data?.items || []);
      if (profRes?.data?.data?.student_profile) {
        setProfile(profRes.data.data.student_profile);
      }
    } catch {
      // handled silently
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleApply = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setMsg({ type: '', text: '' });
    try {
      const payload = {
        reason,
        destination,
        category,
        departure_time: new Date(departureTime).toISOString(),
        expected_return_time:
          hasReturnTime && expectedReturnTime ? new Date(expectedReturnTime).toISOString() : null,
      };
      await api.post('/gate-passes/', payload);
      setReason('');
      setDestination('');
      setDepartureTime('');
      setExpectedReturnTime('');
      setMsg({ type: 'success', text: 'Gate pass application submitted for HOD approval.' });
      await loadData();
      setActiveTab('My Applications');
    } catch (err) {
      const errData = err.response?.data?.error;
      setMsg({
        type: 'error',
        text: errData?.message || 'Failed to submit gate pass. Check dates and details.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const downloadQrPng = (canvasId, filename) => {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const url = canvas.toDataURL('image/png');
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
  };

  const total = passes.length;
  const pending = passes.filter((p) => p.status.startsWith('PENDING')).length;
  const approvedCount = passes.filter((p) => p.status === 'APPROVED').length;
  const wentOutPasses = passes.filter(
    (p) => p.exited_at || p.pass_state === 'EXITED' || p.pass_state === 'COMPLETED'
  );
  const uniqueDaysWentOut = new Set(
    wentOutPasses.map((p) =>
      new Date(p.exited_at || p.departure_time || p.created_at).toLocaleDateString()
    )
  ).size;

  return (
    <>
      {msg.text && (
        <div className={msg.type === 'error' ? 'error-box' : 'success-box'}>{msg.text}</div>
      )}

      {activeTab === 'Overview' && (
        <>
          <div className="stats-grid">
            <div className="stat-card">
              <span>Total Applications</span>
              <strong>{total}</strong>
            </div>
            <div className="stat-card">
              <span>Approved Passes</span>
              <strong>{approvedCount}</strong>
            </div>
            <div className="stat-card">
              <span>Days Went Out</span>
              <strong>{uniqueDaysWentOut}</strong>
              <small>{wentOutPasses.length} campus exit(s) total</small>
            </div>
            <div className="stat-card">
              <span>Pending Review</span>
              <strong>{pending}</strong>
            </div>
          </div>

          <ProfileCard user={user} profile={profile} />

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Full Gate Pass History</h3>
                <p>Complete record of all gate pass applications, exit/return times, and status.</p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button className="secondary-btn" onClick={loadData}>
                  <RefreshCw size={14} /> Refresh
                </button>
                <button className="primary-btn" onClick={() => setActiveTab('Apply Gate Pass')}>
                  <FilePlus2 size={14} /> Apply Gate Pass
                </button>
              </div>
            </div>

            {loading ? (
              <p className="muted">Loading history...</p>
            ) : passes.length === 0 ? (
              <p className="muted">No gate pass history found yet.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Pass Code</th>
                      <th>Reason &amp; Destination</th>
                      <th>Mode</th>
                      <th>Out Time</th>
                      <th>Return Time</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {passes.map((p) => {
                      const isTwoWay = p.pass_mode === 'TWO_WAY' || Boolean(p.expected_return_time);
                      return (
                        <tr key={p.id}>
                          <td style={{ fontSize: 12, whiteSpace: 'nowrap' }}>
                            {p.created_at ? new Date(p.created_at).toLocaleDateString() : '—'}
                          </td>
                          <td><b>{p.pass_code || 'Pending'}</b></td>
                          <td>
                            <b>{p.destination}</b>
                            <div className="muted" style={{ fontSize: 12 }}>{p.reason}</div>
                          </td>
                          <td>
                            <span className="badge">{isTwoWay ? '2-QR Return' : '1-QR One-Way'}</span>
                          </td>
                          <td style={{ fontSize: 12 }}>{formatDt(p.exited_at || p.departure_time)}</td>
                          <td style={{ fontSize: 12 }}>
                            {p.returned_at
                              ? formatDt(p.returned_at)
                              : isTwoWay
                              ? formatDt(p.expected_return_time)
                              : 'One-way'}
                          </td>
                          <td>
                            <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
                              <span
                                className={`badge ${
                                  p.pass_state === 'COMPLETED' || p.status === 'APPROVED'
                                    ? 'success'
                                    : p.status === 'REJECTED' || p.status === 'EXPIRED'
                                    ? 'danger'
                                    : 'warn'
                                }`}
                              >
                                {p.pass_state && p.pass_state !== 'NOT_ISSUED' ? p.pass_state : p.status}
                              </span>
                              {p.status === 'APPROVED' &&
                                (p.pass_state === 'ACTIVE' || p.pass_state === 'EXITED') && (
                                  <button
                                    type="button"
                                    className="link-btn"
                                    style={{ fontSize: 12 }}
                                    onClick={() => setActiveTab('My Applications')}
                                  >
                                    View QR
                                  </button>
                                )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {activeTab === 'Apply Gate Pass' && (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>Apply for Gate Pass</h3>
              <p>Include a Return Time for a 2-QR pass (Exit + Return), or leave it off for a 1-QR one-way pass.</p>
            </div>
          </div>
          <form onSubmit={handleApply}>
            <div className="form-grid">
              <div>
                <label>Category</label>
                <select value={category} onChange={(e) => setCategory(e.target.value)}>
                  <option value="PERSONAL">Personal</option>
                  <option value="MEDICAL">Medical</option>
                  <option value="FAMILY">Family</option>
                  <option value="ACADEMIC">Academic</option>
                  <option value="OTHER">Other</option>
                </select>
              </div>
              <div>
                <label>Destination</label>
                <input
                  required
                  placeholder="e.g., Trichy Central / Home"
                  value={destination}
                  onChange={(e) => setDestination(e.target.value)}
                />
              </div>
              <div>
                <label>Out Time</label>
                <input
                  type="datetime-local"
                  required
                  value={departureTime}
                  onChange={(e) => setDepartureTime(e.target.value)}
                />
              </div>
              <div>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input
                    type="checkbox"
                    checked={hasReturnTime}
                    onChange={(e) => setHasReturnTime(e.target.checked)}
                    style={{ width: 'auto' }}
                  />
                  I will return to campus (2 QRs: Exit + Return)
                </label>
                {hasReturnTime && (
                  <input
                    type="datetime-local"
                    required
                    value={expectedReturnTime}
                    onChange={(e) => setExpectedReturnTime(e.target.value)}
                  />
                )}
              </div>
            </div>
            <label>Reason</label>
            <textarea
              rows={3}
              required
              minLength={5}
              placeholder="Explain clearly why you need a gate pass..."
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
            <button className="primary-btn" style={{ marginTop: 14 }} disabled={submitting}>
              <FilePlus2 size={16} /> {submitting ? 'Submitting...' : 'Submit Application'}
            </button>
          </form>
        </div>
      )}

      {activeTab === 'My Applications' && (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>My Gate Pass Applications &amp; QR Passes</h3>
              <p>QR 1 is strictly for Exit. For 2-QR passes, QR 2 unlocks after you exit campus.</p>
            </div>
            <button className="secondary-btn" onClick={loadData}>
              <RefreshCw size={14} /> Refresh
            </button>
          </div>

          {loading ? (
            <p className="muted">Loading applications...</p>
          ) : passes.length === 0 ? (
            <p className="muted">No gate pass applications yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {passes.map((p) => {
                const isTwoWay = p.pass_mode === 'TWO_WAY' || Boolean(p.expected_return_time);
                const exitToken = p.exit_qr_token;
                const returnToken = p.return_qr_token;
                return (
                  <div key={p.id} className="panel" style={{ padding: 16 }}>
                    <div className="panel-head" style={{ marginBottom: 8 }}>
                      <div>
                        <b>{p.destination}</b> — <span className="muted">{p.reason}</span>
                      </div>
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                        <span className="badge">{isTwoWay ? '2-QR Return Pass' : '1-QR One-Way'}</span>
                        <span
                          className={`badge ${
                            p.pass_state === 'COMPLETED' || p.status === 'APPROVED'
                              ? 'success'
                              : p.status === 'REJECTED' || p.status === 'EXPIRED'
                              ? 'danger'
                              : 'warn'
                          }`}
                        >
                          {p.pass_state && p.pass_state !== 'NOT_ISSUED' ? p.pass_state : p.status}
                        </span>
                      </div>
                    </div>

                    <div className="muted" style={{ fontSize: 12 }}>
                      Out: <b>{formatDt(p.departure_time)}</b>
                      {isTwoWay && (
                        <>
                          {' '}· Return by: <b>{formatDt(p.expected_return_time)}</b>
                        </>
                      )}
                      {p.pass_code && (
                        <>
                          {' '}· Pass Code: <b>{p.pass_code}</b>
                        </>
                      )}
                    </div>

                    {p.status === 'REJECTED' && (
                      <div className="error-box" style={{ marginTop: 10 }}>
                        <XCircle size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} />
                        Not approved ({p.rejected_by_role || 'Staff'}): {p.rejection_reason || 'No reason provided.'}
                      </div>
                    )}

                    {p.status === 'APPROVED' && exitToken && (
                      <div className="qr-grid">
                        <div className="qr-card exit-card">
                          <h4><QrCode size={15} style={{ verticalAlign: 'middle' }} /> {isTwoWay ? 'QR 1 — EXIT PASS' : 'EXIT PASS QR'}</h4>
                          <div className="qr-box">
                            <QRCodeCanvas id={`qr-exit-${p.id}`} value={exitToken} size={170} includeMargin />
                          </div>
                          <p>
                            {p.pass_state === 'EXITED'
                              ? 'Exit already recorded'
                              : 'Scan this first at main gate when leaving campus'}
                          </p>
                          <p><b>{p.pass_code}</b></p>
                          <button
                            type="button"
                            className="secondary-btn"
                            style={{ marginTop: 10 }}
                            onClick={() => downloadQrPng(`qr-exit-${p.id}`, `${p.pass_code || 'gate-pass'}-exit.png`)}
                          >
                            <Download size={14} /> Download Exit QR
                          </button>
                        </div>
                        {isTwoWay && returnToken && (
                          <div className="qr-card return-card">
                            <h4><QrCode size={15} style={{ verticalAlign: 'middle' }} /> QR 2 — RETURN PASS</h4>
                            <div className="qr-box">
                              <QRCodeCanvas id={`qr-return-${p.id}`} value={returnToken} size={170} includeMargin />
                            </div>
                            <p>Scan ONLY when returning to campus before {formatDt(p.expected_return_time)}</p>
                            <p><b>{p.pass_code}</b></p>
                            <button
                              type="button"
                              className="secondary-btn"
                              style={{ marginTop: 10 }}
                              onClick={() => downloadQrPng(`qr-return-${p.id}`, `${p.pass_code || 'gate-pass'}-return.png`)}
                            >
                              <Download size={14} /> Download Return QR
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </>
  );
}
