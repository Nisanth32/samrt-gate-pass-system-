import React from 'react';
import { BadgeCheck, ShieldCheck, User } from 'lucide-react';

const ROLE_LABELS = {
  STUDENT: 'Student Identity',
  HOD: 'Head of Department',
  SECURITY: 'Campus Security / Watchman',
  PRINCIPAL: 'Principal',
};

export default function ProfileCard({ user, profile }) {
  const role = user?.role || 'STUDENT';
  const photoUrl = profile?.photo_url || user?.photo_url || '';

  const fields =
    role === 'STUDENT'
      ? [
          { label: 'Full Name', value: user?.full_name },
          { label: 'Register Number', value: profile?.student_code },
          { label: 'Department', value: profile?.department },
          { label: 'Academic Year', value: profile?.academic_year },
          { label: 'Gender', value: profile?.gender },
          { label: 'Residence Type', value: profile?.hostel_or_residence },
          { label: 'Email Address', value: user?.email },
          { label: 'Phone Number', value: profile?.phone },
          { label: 'Guardian Contact', value: profile?.guardian_contact },
        ]
      : role === 'SECURITY'
      ? [
          { label: 'Full Name', value: user?.full_name },
          { label: 'Staff / Badge ID', value: profile?.staff_code },
          { label: 'Role', value: 'Campus Security / Watchman' },
          { label: 'Assigned Gate / Unit', value: profile?.department || 'Main Campus Gate' },
          { label: 'Designation', value: profile?.designation || 'Gate Watchman' },
          { label: 'Email Address', value: user?.email },
          { label: 'Phone Number', value: profile?.phone },
          { label: 'Account Status', value: user?.is_active !== false ? 'Active' : 'Inactive' },
        ]
      : role === 'HOD'
      ? [
          { label: 'Full Name', value: user?.full_name },
          { label: 'Staff ID', value: profile?.staff_code },
          { label: 'Role', value: 'Head of Department' },
          { label: 'Department', value: profile?.department },
          { label: 'Designation', value: profile?.designation || 'HOD' },
          { label: 'Email Address', value: user?.email },
          { label: 'Phone Number', value: profile?.phone },
          { label: 'Account Status', value: user?.is_active !== false ? 'Active' : 'Inactive' },
        ]
      : [
          { label: 'Full Name', value: user?.full_name },
          { label: 'Staff ID', value: profile?.staff_code },
          { label: 'Role', value: 'Principal' },
          { label: 'Institution', value: 'Indra Ganesan College of Engineering' },
          { label: 'Designation', value: profile?.designation || 'Principal' },
          { label: 'Email Address', value: user?.email },
          { label: 'Phone Number', value: profile?.phone },
          { label: 'Account Status', value: user?.is_active !== false ? 'Active' : 'Inactive' },
        ];

  return (
    <section className="id-profile-card">
      <div className="id-profile-header">
        <div>
          <h3>
            <BadgeCheck size={17} color="#1e3a8a" />
            {ROLE_LABELS[role] || 'Institutional Profile'}
          </h3>
          <p>Indra Ganesan College of Engineering · Verified Institutional Dataset Record</p>
        </div>
        <span className="badge solid">
          <ShieldCheck size={12} style={{ marginRight: 5 }} />
          {role === 'SECURITY' ? 'Watchman ID' : `${role} ID`}
        </span>
      </div>

      <div className="id-profile-body">
        <div className="passport-column">
          <div className="passport-frame">
            {photoUrl ? (
              <img
                src={photoUrl}
                alt={user?.full_name || 'Profile'}
                className="passport-photo"
              />
            ) : (
              <div className="passport-photo empty">
                <User size={30} strokeWidth={1.6} />
                <span>No Dataset Photo</span>
              </div>
            )}
          </div>
          <span className="badge success">Verified Record</span>
        </div>

        <div className="id-details-grid">
          {fields.map((f) => (
            <div key={f.label} className="id-field">
              <label>{f.label}</label>
              <div>{f.value || '—'}</div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
