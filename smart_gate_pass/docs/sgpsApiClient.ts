// Reusable TypeScript API client for SMART GATE PASS React Frontend
// Drop into your React project (e.g. src/services/sgpsApiClient.ts)

const API_BASE_URL =
  (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL ??
  'http://localhost:8000/api';

let inMemoryAccessToken: string | null = null;
let refreshPromise: Promise<string | null> | null = null;

export type UserRole = 'STUDENT' | 'HOD' | 'SECURITY';

export interface AuthUser {
  id: number;
  email: string;
  role: UserRole;
  is_active: boolean;
  student_profile?: Record<string, unknown> | null;
}

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

async function refreshAccessToken(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const res = await fetch(`${API_BASE_URL}/auth/token/refresh/`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      });
      if (!res.ok) {
        inMemoryAccessToken = null;
        return null;
      }
      const data = await res.json();
      inMemoryAccessToken = data.access ?? null;
      return inMemoryAccessToken;
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export async function apiRequest<T = unknown>(
  endpoint: string,
  options: RequestInit = {},
  retryOn401 = true,
): Promise<T> {
  const isFormData = options.body instanceof FormData;
  const headers: Record<string, string> = {
    ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers as Record<string, string> | undefined),
  };

  if (inMemoryAccessToken) {
    headers['Authorization'] = `Bearer ${inMemoryAccessToken}`;
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers,
    credentials: 'include',
  });

  if (response.status === 401 && retryOn401 && !endpoint.startsWith('/auth/login/')) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      return apiRequest<T>(endpoint, options, false);
    }
  }

  if (!response.ok) {
    const errBody = await response.json().catch(() => ({ detail: response.statusText }));
    throw { status: response.status, ...errBody };
  }

  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('text/csv')) {
    return (await response.blob()) as unknown as T;
  }
  return (await response.json()) as T;
}

export const authApi = {
  async login(email: string, password: string): Promise<{ access: string; user: AuthUser }> {
    const data = await apiRequest<{ access: string; user: AuthUser }>(
      '/auth/login/',
      { method: 'POST', body: JSON.stringify({ email, password }) },
      false,
    );
    setAccessToken(data.access);
    return data;
  },
  async logout(): Promise<void> {
    try {
      await apiRequest('/auth/logout/', { method: 'POST', body: JSON.stringify({}) });
    } finally {
      setAccessToken(null);
    }
  },
  profile: () => apiRequest<AuthUser>('/auth/profile/'),
  changePassword: (payload: { old_password: string; new_password: string; confirm_password?: string }) =>
    apiRequest('/auth/change-password/', { method: 'POST', body: JSON.stringify(payload) }),
  forgotPassword: (email: string) =>
    apiRequest('/auth/forgot-password/', { method: 'POST', body: JSON.stringify({ email }) }, false),
  resetPassword: (payload: { uid: string; token: string; new_password: string; confirm_password?: string }) =>
    apiRequest('/auth/reset-password/', { method: 'POST', body: JSON.stringify(payload) }, false),
};

export const studentApi = {
  dashboard: () => apiRequest('/student/dashboard/'),
  profile: () => apiRequest('/student/profile/'),
  listApplications: (query = '') => apiRequest(`/student/applications/${query}`),
  createApplication: (payload: {
    reason: string;
    additional_description?: string;
    departure_date: string;
    departure_time: string;
    expected_return_time?: string | null;
  }) => apiRequest('/student/applications/', { method: 'POST', body: JSON.stringify(payload) }),
  getApplication: (id: number) => apiRequest(`/student/applications/${id}/`),
  qrPasses: () => apiRequest('/student/qr-passes/'),
  notifications: () => apiRequest('/student/notifications/'),
};

export const hodApi = {
  dashboard: () => apiRequest('/hod/dashboard/'),
  listStudents: (query = '') => apiRequest(`/hod/students/${query}`),
  createStudent: (formData: FormData) =>
    apiRequest('/hod/students/', { method: 'POST', body: formData }),
  getStudent: (id: number) => apiRequest(`/hod/students/${id}/`),
  updateStudent: (id: number, payload: FormData | Record<string, unknown>) =>
    apiRequest(`/hod/students/${id}/`, {
      method: 'PATCH',
      body: payload instanceof FormData ? payload : JSON.stringify(payload),
    }),
  pendingApplications: (query = '') => apiRequest(`/hod/applications/pending/${query}`),
  approveApplication: (id: number) =>
    apiRequest(`/hod/applications/${id}/approve/`, { method: 'POST' }),
  rejectApplication: (id: number, rejection_reason: string) =>
    apiRequest(`/hod/applications/${id}/reject/`, {
      method: 'POST',
      body: JSON.stringify({ rejection_reason }),
    }),
  approvedApplications: (query = '') => apiRequest(`/hod/applications/approved/${query}`),
  rejectedApplications: (query = '') => apiRequest(`/hod/applications/rejected/${query}`),
  exitRecords: (query = '') => apiRequest(`/hod/exit-records/${query}`),
  returnRecords: (query = '') => apiRequest(`/hod/return-records/${query}`),
  studentsOutside: (query = '') => apiRequest(`/hod/students-outside/${query}`),
  analytics: (query = '') => apiRequest(`/hod/analytics/${query}`),
  downloadCsv: async (
    type: 'exit-csv' | 'return-csv' | 'student-history-csv' | 'daily-csv' | 'monthly-csv',
    query = '',
    filename = `${type}.csv`,
  ) => {
    const blob = await apiRequest<Blob>(`/hod/export/${type}/${query}`);
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};

export const securityApi = {
  dashboard: () => apiRequest('/security/dashboard/'),
  scanOut: (token: string) =>
    apiRequest('/security/scan-out/', { method: 'POST', body: JSON.stringify({ token }) }),
  scanIn: (token: string) =>
    apiRequest('/security/scan-in/', { method: 'POST', body: JSON.stringify({ token }) }),
  studentsOutside: (query = '') => apiRequest(`/security/students-outside/${query}`),
  manualReturn: (payload: { application_id?: number; application_number?: string; register_number?: string }) =>
    apiRequest('/security/manual-return/', { method: 'POST', body: JSON.stringify(payload) }),
  scanHistory: () => apiRequest('/security/scan-history/'),
};

export const notificationsApi = {
  list: (query = '') => apiRequest(`/notifications/${query}`),
  markRead: (id: number) => apiRequest(`/notifications/${id}/read/`, { method: 'PATCH' }),
  readAll: () => apiRequest('/notifications/read-all/', { method: 'POST' }),
};
