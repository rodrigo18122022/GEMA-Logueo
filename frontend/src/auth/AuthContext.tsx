import { createContext, useContext, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import type { AuthResponse, LoginCredentials, User } from '../types/auth';

const API = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');
const TOKEN_KEY = 'gema_logueo_auth_token';

interface Session {
  user: User | null;
  checking: boolean;
  login: (credentials: LoginCredentials) => Promise<void>;
  logout: () => void;
  authFetch: (path: string, options?: RequestInit) => Promise<Response>;
}

const AuthContext = createContext<Session | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY));
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(() => !!localStorage.getItem(TOKEN_KEY));

  const logout = () => {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setUser(null);
  };

  useEffect(() => {
    const savedToken = localStorage.getItem(TOKEN_KEY);
    if (!savedToken) return;
    const controller = new AbortController();
    void (async () => {
      try {
        const response = await fetch(API + '/api/auth/me', {
          headers: { Authorization: 'Bearer ' + savedToken },
          signal: controller.signal,
        });
        if (!response.ok) {
          if (response.status === 401 && !controller.signal.aborted) logout();
          return;
        }
        const profile: User = await response.json();
        if (!controller.signal.aborted) setUser(profile);
      } catch {
        // A cached token alone never unlocks the application.
      } finally {
        if (!controller.signal.aborted) setChecking(false);
      }
    })();
    return () => controller.abort();
  }, []);

  const login = async (credentials: LoginCredentials) => {
    const response = await fetch(API + '/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(credentials),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(typeof body.detail === 'string' ? body.detail : 'No se pudo iniciar sesión.');
    }
    const session: AuthResponse = body;
    localStorage.setItem(TOKEN_KEY, session.access_token);
    setToken(session.access_token);
    setUser(session.user);
  };

  const authFetch = async (path: string, options: RequestInit = {}) => {
    const headers = new Headers(options.headers);
    if (token) headers.set('Authorization', 'Bearer ' + token);
    const response = await fetch(API + path, { ...options, headers });
    if (response.status === 401) logout();
    return response;
  };

  return <AuthContext.Provider value={{ user, checking, login, logout, authFetch }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const session = useContext(AuthContext);
  if (!session) throw new Error('AuthProvider requerido');
  return session;
}

export function canManageUsers(user: User | null) {
  return user?.rol_nombre === 'admin' || user?.rol_nombre === 'logueador';
}
