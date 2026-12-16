import React, { useEffect, useRef, useState } from 'react';
import jsQR from 'jsqr';
import { Camera, CheckCircle2, Download, ImageUp, LogIn, LogOut, RefreshCw, ScanLine, ShieldAlert, User } from 'lucide-react';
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

export default function SecurityPortal({ activeTab, user, profile }) {
  const [tokenInput, setTokenInput] = useState('');
  const [verifiedPass, setVerifiedPass] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [msg, setMsg] = useState({ type: '', text: '' });
  const [scanningCam, setScanningCam] = useState(false);
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const timerRef = useRef(null);

  const loadActivity = async () => {
    try {
      const res = await api.get('/gate-passes/analytics/');
      setAnalytics(res.data?.data || null);
    } catch {
      // handled silently
    }
  };

  useEffect(() => {
    loadActivity();
    return () => stopCamera();
  }, []);

  const stopCamera = () => {
    if (timerRef.current) clearInterval(timerRef.current);
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setScanningCam(false);
  };

  const verifyCodeOrToken = async (rawValue) => {
    const val = (rawValue || tokenInput).trim();
    if (!val) return;
    setMsg({ type: '', text: '' });
    setVerifiedPass(null);
    const payload = val.toUpperCase().startsWith('GP-') ? { pass_code: val.toUpperCase() } : { qr_token: val };
    try {
      const res = await api.post('/security/verify/', payload);
      setVerifiedPass({ ...res.data?.data?.pass, _raw: val });
      setMsg({ type: 'success', text: 'Valid gate pass verified.' });
    } catch (err) {
      setMsg({ type: 'error', text: err.response?.data?.error?.message || 'Invalid or unauthorized QR pass.' });
    }
  };

  const startCamera = async () => {
    setMsg({ type: '', text: '' });
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      streamRef.current = stream;
      setScanningCam(true);
      setTimeout(() => {
        if (videoRef.current) videoRef.current.srcObject = stream;
      }, 50);

      const canvas = document.createElement('canvas');
      const ctx = canvas.getContext('2d', { willReadFrequently: true });

      timerRef.current = setInterval(async () => {
        const video = videoRef.current;
        if (!video || video.readyState < 2 || !video.videoWidth || !video.videoHeight || !ctx) return;
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const decoded = jsQR(imageData.data, imageData.width, imageData.height, {
          inversionAttempts: 'attemptBoth',
        });
        if (decoded?.data) {
          const raw = decoded.data;
          setTokenInput(raw);
          stopCamera();
          await verifyCodeOrToken(raw);
        }
      }, 250);
    } catch {
      setMsg({ type: 'error', text: 'Unable to access camera. Check browser camera permissions.' });
    }
  };

  const handleQrImageUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setMsg({ type: '', text: '' });
    try {
      const bitmap = await createImageBitmap(file);
      const canvas = document.createElement('canvas');
      canvas.width = bitmap.width;
      canvas.height = bitmap.height;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(bitmap, 0, 0);
      const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const decoded = jsQR(imageData.data, imageData.width, imageData.height, {
        inversionAttempts: 'attemptBoth',
      });
      if (!decoded?.data) {
        setMsg({ type: 'error', text: 'No valid QR code found in the uploaded image.' });
      } else {
        const raw = decoded.data;
        setTokenInput(raw);
        await verifyCodeOrToken(raw);
      }
    } catch {
      setMsg({ type: 'error', text: 'Unable to read QR image.' });
    } finally {
      e.target.value = '';
    }
  };

  const recordGateAction = async (action) => {
    if (!verifiedPass) return;
    setMsg({ type: '', text: '' });
    const raw = verifiedPass._raw || tokenInput;
    const payload = raw.toUpperCase().startsWith('GP-')
      ? { pass_code: raw.toUpperCase(), gate_name: 'Main Gate' }
      : { qr_token: raw, gate_name: 'Main Gate' };
    try {
      const res = await api.post(`/security/${action}/`, payload);
      setVerifiedPass({ ...res.data?.data?.pass, _raw: raw });
      setMsg({ type: 'success', text: `Gate ${action.toUpperCase()} recorded successfully.` });
      await loadActivity();
    } catch (err) {
      setMsg({ type: 'error', text: err.response?.data?.error?.message || `Unable to record ${action}.` });
    }
  };

  const downloadCsv = async () => {
    try {
      const res = await api.get('/gate-passes/export/?range=all', { responseType: 'blob' });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'igce-security-gate-log.csv';
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setMsg({ type: 'error', text: 'Unable to download CSV.' });
    }
  };

  const counts = analytics?.counts || {};
  const recentPasses = analytics?.recent_passes || [];
  const activeDaysCount = new Set(
    recentPasses
      .filter((p) => p.exited_at || p.pass_state === 'EXITED' || p.pass_state === 'COMPLETED')
      .map((p) => new Date(p.exited_at || p.departure_time || p.created_at).toLocaleDateString())
  ).size;

  return (
    <>
      {msg.text && <div className={msg.type === 'error' ? 'error-box' : 'success-box'}>{msg.text}</div>}

      {counts.overdue > 0 && (
        <div className="error-box" style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <ShieldAlert size={18} />
          <b>{counts.overdue} student(s) are overdue for campus return! HOD and Security have been alerted.</b>
        </div>
      )}

      {activeTab === 'Overview' && (
        <>
          <div className="stats-grid">
            <div className="stat-card">
              <span>Total Passes Logged</span>
              <strong>{counts.total ?? 0}</strong>
              <small>{activeDaysCount} active gate day(s)</small>
            </div>
            <div className="stat-card">
              <span>Currently Outside</span>
              <strong>{counts.exited ?? 0}</strong>
            </div>
            <div className="stat-card">
              <span>Returned to Campus</span>
              <strong>{counts.returned ?? 0}</strong>
            </div>
            <div className="stat-card">
              <span>Overdue Returns</span>
              <strong style={{ color: counts.overdue > 0 ? '#dc2626' : 'inherit' }}>
                {counts.overdue ?? 0}
              </strong>
            </div>
          </div>

          <ProfileCard user={user} profile={profile} />
        </>
      )}

      {(activeTab === 'Overview' || activeTab === 'Verify QR Pass') && (
        <div className="grid-2">
          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Scan / Verify Student QR Pass</h3>
                <p>Scan QR 1 for EXIT. Scan QR 2 ONLY when returning to campus.</p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <label className="secondary-btn" style={{ cursor: 'pointer', margin: 0 }}>
                  <ImageUp size={15} /> Upload QR Image
                  <input type="file" accept="image/*" hidden onChange={handleQrImageUpload} />
                </label>
                {!scanningCam ? (
                  <button className="secondary-btn" onClick={startCamera} type="button">
                    <Camera size={15} /> Open Camera
                  </button>
                ) : (
                  <button className="danger-btn" onClick={stopCamera} type="button">Stop Camera</button>
                )}
              </div>
            </div>

            {scanningCam && (
              <video
                ref={videoRef}
                autoPlay
                playsInline
                style={{ width: '100%', borderRadius: 10, border: '1px solid var(--border)', marginBottom: 12 }}
              />
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                verifyCodeOrToken();
              }}
            >
              <label>QR Token or Pass Code</label>
              <input
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                placeholder="Scan QR or enter GP-XXXXXXXX"
                required
              />
              <button className="primary-btn full">
                <ScanLine size={16} /> Verify Pass
              </button>
            </form>
          </div>

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Verified Student &amp; Gate Action</h3>
                <p>Passport photo, department, reason, and 1-QR / 2-QR gate status.</p>
              </div>
            </div>

            {!verifiedPass ? (
              <p className="muted">Scan a QR code or enter a Pass Code to inspect student details.</p>
            ) : (
              <div>
                <div className="student-cell" style={{ gap: 16, marginBottom: 14, flexWrap: 'wrap' }}>
                  {verifiedPass.photo_url ? (
                    <img src={verifiedPass.photo_url} alt="" className="student-photo lg" />
                  ) : (
                    <div className="student-photo lg"><User size={28} /></div>
                  )}
                  <div>
                    <h3 style={{ margin: 0 }}>{verifiedPass.student_name}</h3>
                    <div className="muted" style={{ fontSize: 13 }}>
                      Reg: <b>{verifiedPass.student_code || '—'}</b> · {verifiedPass.department || '—'} · {verifiedPass.academic_year || '—'}
                    </div>
                    <div style={{ marginTop: 6, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      <span className="badge">{verifiedPass.hostel_or_residence || 'Student'}</span>
                      <span className="badge solid">{verifiedPass.pass_mode === 'ONE_WAY' ? '1-QR One-Way' : '2-QR Return'}</span>
                      <span className="badge success">{verifiedPass.pass_state}</span>
                      {verifiedPass.is_overdue && (
                        <span className="badge danger">OVERDUE RETURN</span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="muted" style={{ fontSize: 13, lineHeight: 1.7 }}>
                  <div><b>Destination:</b> {verifiedPass.destination}</div>
                  <div><b>Reason:</b> {verifiedPass.reason}</div>
                  <div><b>Exited At:</b> {formatDt(verifiedPass.exited_at)}</div>
                  {verifiedPass.pass_mode === 'TWO_WAY' && (
                    <div><b>Expected Return:</b> {formatDt(verifiedPass.expected_return_time)}</div>
                  )}
                  <div><b>Returned At:</b> {formatDt(verifiedPass.returned_at)}</div>
                </div>

                <div style={{ display: 'flex', gap: 10, marginTop: 16, flexWrap: 'wrap' }}>
                  {verifiedPass.allowed_next_action === 'EXIT' && (
                    <button className="primary-btn" onClick={() => recordGateAction('exit')}>
                      <LogOut size={15} /> Record EXIT
                    </button>
                  )}
                  {verifiedPass.allowed_next_action === 'RETURN' && (
                    <button className="primary-btn" onClick={() => recordGateAction('return')}>
                      <LogIn size={15} /> Record RETURN
                    </button>
                  )}
                  {!verifiedPass.allowed_next_action && (
                    <span className="badge solid">
                      <CheckCircle2 size={13} style={{ marginRight: 5 }} /> Pass Completed
                    </span>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {(activeTab === 'Overview' || activeTab === 'Gate Activity') && (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>Full Gate Activity History (Exited: {counts.exited ?? 0} · Returned: {counts.returned ?? 0})</h3>
              <p>Complete campus exit and return logs with student passport photos and timestamps.</p>
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="secondary-btn" onClick={loadActivity}><RefreshCw size={14} /> Refresh</button>
              <button className="primary-btn" onClick={downloadCsv}><Download size={14} /> Export CSV</button>
            </div>
          </div>

          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Student</th>
                  <th>Dept / Year</th>
                  <th>Reason &amp; Destination</th>
                  <th>Mode</th>
                  <th>Exited At</th>
                  <th>Returned At</th>
                  <th>State</th>
                </tr>
              </thead>
              <tbody>
                {recentPasses.length === 0 ? (
                  <tr><td colSpan={7} className="muted">No gate activity logged yet.</td></tr>
                ) : (
                  recentPasses.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <div className="student-cell">
                          {p.photo_url ? (
                            <img src={p.photo_url} alt="" className="student-photo" />
                          ) : (
                            <div className="student-photo">{(p.student_name || 'S')[0]}</div>
                          )}
                          <div>
                            <b>{p.student_name}</b>
                            <div className="muted" style={{ fontSize: 11 }}>{p.student_code || '—'}</div>
                          </div>
                        </div>
                      </td>
                      <td>{p.department || '—'} · {p.academic_year || ''}</td>
                      <td><b>{p.destination}</b><div className="muted" style={{ fontSize: 12 }}>{p.reason}</div></td>
                      <td><span className="badge">{p.pass_mode === 'ONE_WAY' ? '1-QR' : '2-QR'}</span></td>
                      <td style={{ fontSize: 12 }}>{formatDt(p.exited_at)}</td>
                      <td style={{ fontSize: 12 }}>{formatDt(p.returned_at)}</td>
                      <td>
                        <span className={`badge ${p.pass_state === 'COMPLETED' ? 'success' : p.pass_state === 'EXITED' ? 'warn' : ''}`}>
                          {p.pass_state}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </>
  );
}
