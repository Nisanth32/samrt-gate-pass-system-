import axios from 'axios';

const api = axios.create({
  baseURL: (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1').replace(/\/$/, ''),
  headers: { 'Content-Type': 'application/json' },
});

let refreshInFlight;

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use((response) => response, async (error) => {
  const request = error.config;
  const refreshToken = localStorage.getItem('refresh_token');
  if (error.response?.status !== 401 || !request || request._retried || !refreshToken || request.url?.includes('/auth/refresh/')) {
    return Promise.reject(error);
  }

  request._retried = true;
  try {
    refreshInFlight ||= axios.post(`${api.defaults.baseURL}/auth/refresh/`, { refresh_token: refreshToken });
    const { data } = await refreshInFlight;
    const tokens = data?.data?.tokens;
    if (!tokens?.access_token || !tokens?.refresh_token) throw new Error('Invalid token refresh response');
    localStorage.setItem('access_token', tokens.access_token);
    localStorage.setItem('refresh_token', tokens.refresh_token);
    request.headers.Authorization = `Bearer ${tokens.access_token}`;
    return api(request);
  } catch (refreshError) {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('smartgate_user');
    window.dispatchEvent(new Event('smartgate:session-expired'));
    return Promise.reject(refreshError);
  } finally {
    refreshInFlight = undefined;
  }
});

export default api;
