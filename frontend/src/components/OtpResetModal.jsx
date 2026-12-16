import React, { useState } from 'react';
import { X, KeyRound, Mail } from 'lucide-react';
import api from '../services/api';

export default function OtpResetModal({ initialEmail = '', onClose }) {
  const [step, setStep] = useState(1);
  const [email, setEmail] = useState(initialEmail);
  const [otp, setOtp] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const requestOtp = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api.post('/auth/otp/request/', { email });
      setStep(2);
    } catch (err) {
      setError(err.response?.data?.error?.message || 'Unable to send OTP.');
    } finally {
      setBusy(false);
    }
  };

  const resetPassword = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api.post('/auth/otp/verify-reset/', {
        email,
        otp,
        new_password: newPassword,
      });
      setSuccess('Password updated successfully! You can now sign in with your new password.');
      setTimeout(() => onClose(), 1800);
    } catch (err) {
      setError(err.response?.data?.error?.message || err.response?.data?.detail || 'Invalid or expired OTP.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-backdrop">
      <div className="modal-card">
        <div className="modal-head">
          <h3>Reset Password via Email OTP</h3>
          <button className="icon-btn" onClick={onClose} type="button">
            <X size={16} />
          </button>
        </div>

        {step === 1 ? (
          <form onSubmit={requestOtp}>
            <p className="muted">Enter your registered college email to receive a 6-digit OTP.</p>
            <label>Registered Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@igce.edu"
            />
            {error && <div className="error-box">{error}</div>}
            <button className="primary-btn full" disabled={busy}>
              <Mail size={16} /> {busy ? 'Sending OTP...' : 'Send OTP'}
            </button>
          </form>
        ) : (
          <form onSubmit={resetPassword}>
            <p className="muted">Enter the 6-digit OTP sent to <b>{email}</b> and your new password.</p>
            <label>6-Digit OTP</label>
            <input
              type="text"
              maxLength={6}
              required
              value={otp}
              onChange={(e) => setOtp(e.target.value)}
              placeholder="123456"
            />
            <label>New Password (min 8 chars, letter + number)</label>
            <input
              type="password"
              minLength={8}
              required
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="NewPass123"
            />
            {error && <div className="error-box">{error}</div>}
            {success && <div className="success-box">{success}</div>}
            <button className="primary-btn full" disabled={busy}>
              <KeyRound size={16} /> {busy ? 'Updating...' : 'Verify OTP & Change Password'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
