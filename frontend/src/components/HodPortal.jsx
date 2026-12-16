import React, { useEffect, useState } from 'react';
import * as XLSX from 'xlsx';
import { Check, Download, FileSpreadsheet, RefreshCw, UserPlus, X } from 'lucide-react';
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

async function compressPassportPhoto(file) {
  const bitmap = await createImageBitmap(file);
  const maxW = 280;
  const maxH = 350;
  const scale = Math.min(maxW / bitmap.width, maxH / bitmap.height, 1);
  const w = Math.max(1, Math.round(bitmap.width * scale));
  const h = Math.max(1, Math.round(bitmap.height * scale));
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(bitmap, 0, 0, w, h);
  if (typeof bitmap.close === 'function') bitmap.close();
  return canvas.toDataURL('image/jpeg', 0.82);
}

export default function HodPortal({ activeTab, setPendingCount, user, profile }) {
  const [analytics, setAnalytics] = useState(null);
  const [pending, setPending] = useState([]);
  const [students, setStudents] = useState([]);
  const [msg, setMsg] = useState({ type: '', text: '' });
  const [loading, setLoading] = useState(true);

  const [form, setForm] = useState({
    full_name: '',
    email: '',
    password: 'Student@123',
    student_code: '',
    department: profile?.department || '',
    academic_year: '1st Year',
    gender: 'Male',
    hostel_or_residence: 'Day Scholar',
    photo_url: '',
  });
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    if (profile?.department && !form.department) {
      setForm((prev) => ({ ...prev, department: profile.department }));
    }
  }, [profile]);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [anRes, pendRes, stuRes] = await Promise.all([
        api.get('/gate-passes/analytics/'),
        api.get('/approvals/hod/pending/?page_size=50'),
        api.get('/students/?page_size=100'),
      ]);
      setAnalytics(anRes.data?.data || null);
      const pendItems = pendRes.data?.data?.items || [];
      setPending(pendItems);
      setPendingCount?.(pendItems.length);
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

  const handleDecision = async (passId, action) => {
    setMsg({ type: '', text: '' });
    const comment = action === 'reject' ? window.prompt('Enter rejection reason:') : 'Approved by HOD';
    if (action === 'reject' && comment === null) return;
    try {
      await api.post(`/approvals/hod/${passId}/${action}/`, {
        comment: comment || '',
        reason: comment || 'Rejected by HOD',
      });
      setMsg({ type: 'success', text: `Application ${action}ed successfully.` });
      await loadAll();
    } catch (err) {
      setMsg({ type: 'error', text: err.response?.data?.error?.message || `Failed to ${action} pass.` });
    }
  };

  const handlePhotoSelect = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const compressed = await compressPassportPhoto(file);
      setForm((prev) => ({ ...prev, photo_url: compressed }));
    } catch {
      const reader = new FileReader();
      reader.onload = () => setForm((prev) => ({ ...prev, photo_url: String(reader.result || '') }));
      reader.readAsDataURL(file);
    }
  };

  const handleAddStudent = async (e) => {
    e.preventDefault();
    setAdding(true);
    setMsg({ type: '', text: '' });
    try {
      await api.post('/students/', form);
      setMsg({ type: 'success', text: `Student ${form.full_name} added successfully.` });
      setForm({
        full_name: '',
        email: '',
        password: 'Student@123',
        student_code: '',
        department: form.department,
        academic_year: '1st Year',
        gender: 'Male',
        hostel_or_residence: 'Day Scholar',
        photo_url: '',
      });
      await loadAll();
    } catch (err) {
      setMsg({ type: 'error', text: err.response?.data?.error?.message || 'Could not add student.' });
    } finally {
      setAdding(false);
    }
  };

  const handleExcelUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setMsg({ type: '', text: '' });
    try {
      const buf = await file.arrayBuffer();
      const wb = XLSX.read(buf, { type: 'array' });
      const sheet = wb.Sheets[wb.SheetNames[0]];
      const rows = XLSX.utils.sheet_to_json(sheet, { defval: '' });
      const res = await api.post('/students/bulk-import/', { rows });
      const data = res.data?.data;
      setMsg({
        type: data?.error_count > 0 && data?.created_count === 0 ? 'error' : 'success',
        text: `Imported ${data?.created_count || 0} student(s). Errors: ${data?.error_count || 0}.`,
      });
      await loadAll();
    } catch (err) {
      setMsg({ type: 'error', text: err.response?.data?.error?.message || 'Excel import failed.' });
    } finally {
      e.target.value = '';
    }
  };

  const downloadSampleTemplate = () => {
    const csv =
      'register_number,full_name,email,department,year,gender,residence_type,phone,guardian_contact\n' +
      '811223243001,Arun Kumar,arun.aids@igce.edu,AIDS,2nd Year,Male,Day Scholar,9876543210,9876543211\n';
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'igce-students-template.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadReport = async (range) => {
    try {
      const res = await api.get(`/gate-passes/export/?range=${range}`, { responseType: 'blob' });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `igce-gate-pass-${range}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setMsg({ type: 'error', text: 'Unable to export CSV report.' });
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

      {activeTab === 'Overview' && (
        <>
          <div className="stats-grid">
            <div className="stat-card">
              <span>Total Passes</span>
              <strong>{counts.total ?? '—'}</strong>
              <small>{activeDaysCount} active exit day(s)</small>
            </div>
            <div className="stat-card">
              <span>Pending HOD</span>
              <strong>{counts.pending_hod ?? '—'}</strong>
            </div>
            <div className="stat-card">
              <span>Currently Outside</span>
              <strong>{counts.exited ?? '—'}</strong>
            </div>
            <div className="stat-card">
              <span>Overdue Returns</span>
              <strong style={{ color: counts.overdue > 0 ? '#dc2626' : 'inherit' }}>
                {counts.overdue ?? 0}
              </strong>
            </div>
          </div>

          <ProfileCard user={user} profile={profile} />

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Department Full Gate Pass History</h3>
                <p>Complete student movement history with passport IDs, exit/return times, and CSV reports.</p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button className="secondary-btn" onClick={loadAll}>
                  <RefreshCw size={14} /> Refresh
                </button>
                <button className="secondary-btn" onClick={() => downloadReport('weekly')}>
                  <Download size={14} /> Weekly CSV
                </button>
                <button className="primary-btn" onClick={() => downloadReport('all')}>
                  <Download size={14} /> All-Time CSV
                </button>
              </div>
            </div>

            {loading ? (
              <p className="muted">Loading department history...</p>
            ) : recentPasses.length === 0 ? (
              <p className="muted">No department gate pass records yet.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Student</th>
                      <th>Reg No</th>
                      <th>Reason &amp; Destination</th>
                      <th>Mode</th>
                      <th>Out / Return</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recentPasses.map((p) => (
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
                              <div className="muted" style={{ fontSize: 11 }}>{p.department} · {p.academic_year || ''}</div>
                            </div>
                          </div>
                        </td>
                        <td>{p.student_code || '—'}</td>
                        <td><b>{p.destination}</b><div className="muted" style={{ fontSize: 12 }}>{p.reason}</div></td>
                        <td><span className="badge">{p.pass_mode === 'ONE_WAY' ? '1-QR' : '2-QR'}</span></td>
                        <td style={{ fontSize: 12 }}>
                          Out: {formatDt(p.exited_at || p.departure_time)}
                          <br />
                          In: {formatDt(p.returned_at || p.expected_return_time)}
                        </td>
                        <td>
                          <span className={`badge ${p.status === 'APPROVED' ? 'success' : p.status === 'REJECTED' ? 'danger' : 'warn'}`}>
                            {p.pass_state && p.pass_state !== 'NOT_ISSUED' ? p.pass_state : p.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {activeTab === 'Pending Approvals' && (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>Pending HOD Approvals</h3>
              <p>Review student gate pass applications for your department.</p>
            </div>
            <button className="secondary-btn" onClick={loadAll}><RefreshCw size={14} /> Refresh</button>
          </div>
          {loading ? (
            <p className="muted">Loading pending requests...</p>
          ) : pending.length === 0 ? (
            <p className="muted">No pending applications right now.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Student</th>
                    <th>Destination &amp; Reason</th>
                    <th>Out Time</th>
                    <th>Return Time</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {pending.map((p) => (
                    <tr key={p.id}>
                      <td><b>{p.student_name}</b><div className="muted" style={{ fontSize: 12 }}>{p.student_code || ''} · {p.department || ''}</div></td>
                      <td><b>{p.destination}</b><div className="muted" style={{ fontSize: 12 }}>{p.reason}</div></td>
                      <td>{formatDt(p.departure_time)}</td>
                      <td>{p.expected_return_time ? formatDt(p.expected_return_time) : 'One-way (1 QR)'}</td>
                      <td>
                        <div style={{ display: 'flex', gap: 8 }}>
                          <button className="primary-btn" onClick={() => handleDecision(p.id, 'approve')}>
                            <Check size={14} /> Approve
                          </button>
                          <button className="danger-btn" onClick={() => handleDecision(p.id, 'reject')}>
                            <X size={14} /> Reject
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {activeTab === 'Students' && (
        <>
          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Add Student or Bulk Upload (Excel / CSV)</h3>
                <p>Upload official passport-size student photo and academic dataset details.</p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button className="secondary-btn" onClick={downloadSampleTemplate} type="button">
                  <Download size={14} /> Sample CSV Template
                </button>
                <label className="primary-btn" style={{ cursor: 'pointer', margin: 0 }}>
                  <FileSpreadsheet size={14} /> Upload Excel / CSV
                  <input type="file" accept=".xlsx,.xls,.csv" hidden onChange={handleExcelUpload} />
                </label>
              </div>
            </div>

            <form onSubmit={handleAddStudent}>
              <div className="form-grid">
                <div>
                  <label>Full Name</label>
                  <input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
                </div>
                <div>
                  <label>Register Number</label>
                  <input required value={form.student_code} onChange={(e) => setForm({ ...form, student_code: e.target.value })} placeholder="811223243001" />
                </div>
                <div>
                  <label>Email ID</label>
                  <input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
                </div>
                <div>
                  <label>Department</label>
                  <input required value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} placeholder="AIDS" />
                </div>
                <div>
                  <label>Year</label>
                  <select value={form.academic_year} onChange={(e) => setForm({ ...form, academic_year: e.target.value })}>
                    <option>1st Year</option>
                    <option>2nd Year</option>
                    <option>3rd Year</option>
                    <option>4th Year</option>
                  </select>
                </div>
                <div>
                  <label>Gender</label>
                  <select value={form.gender} onChange={(e) => setForm({ ...form, gender: e.target.value })}>
                    <option>Male</option>
                    <option>Female</option>
                    <option>Other</option>
                  </select>
                </div>
                <div>
                  <label>Hostel / Day Scholar</label>
                  <select value={form.hostel_or_residence} onChange={(e) => setForm({ ...form, hostel_or_residence: e.target.value })}>
                    <option>Day Scholar</option>
                    <option>Hostel</option>
                  </select>
                </div>
                <div>
                  <label>Initial Password</label>
                  <input required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
                </div>
                <div>
                  <label>Student Passport Photo (Dataset)</label>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <input type="file" accept="image/*" onChange={handlePhotoSelect} />
                    {form.photo_url && <img src={form.photo_url} alt="Preview" className="student-photo" />}
                  </div>
                </div>
              </div>
              <button className="primary-btn" style={{ marginTop: 14 }} disabled={adding}>
                <UserPlus size={15} /> {adding ? 'Adding...' : 'Add Student'}
              </button>
            </form>
          </div>

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Department Students ({students.length})</h3>
                <p>Official student dataset records in your department.</p>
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
                          {s.photo_url ? (
                            <img src={s.photo_url} alt="" className="student-photo" />
                          ) : (
                            <div className="student-photo">{(s.full_name || 'S')[0]}</div>
                          )}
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
        </>
      )}
    </>
  );
}
