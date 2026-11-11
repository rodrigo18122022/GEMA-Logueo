import type { ReactNode } from 'react';
import { useAuth } from './AuthContext';
import { LoginPage } from './LoginPage';

export function SessionGate({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return user ? <>{children}</> : <LoginPage />;
}
