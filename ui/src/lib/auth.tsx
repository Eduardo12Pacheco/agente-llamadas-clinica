import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, ApiError, setCsrfToken, unauthorizedEventName, type User } from "./api";

interface AuthContextValue {
  user: User | null;
  csrfToken: string | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [csrfToken, setCsrf] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const session = await api.me();
      setUser(session.user);
      setCsrf(session.csrf_token);
      setCsrfToken(session.csrf_token);
    } catch (error) {
      if (error instanceof ApiError && (error.status === 401 || error.status === 0)) {
        setUser(null);
        setCsrf(null);
        setCsrfToken(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- one-shot session bootstrap
    void refresh();
  }, [refresh]);

  useEffect(() => {
    const handler = () => {
      setUser(null);
      setCsrf(null);
      setCsrfToken(null);
    };
    window.addEventListener(unauthorizedEventName(), handler);
    return () => window.removeEventListener(unauthorizedEventName(), handler);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const session = await api.login(username, password);
    setUser(session.user);
    setCsrf(session.csrf_token);
    setCsrfToken(session.csrf_token);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setUser(null);
      setCsrf(null);
      setCsrfToken(null);
    }
  }, []);

  const value = useMemo(
    () => ({ user, csrfToken, loading, login, logout, refresh }),
    [user, csrfToken, loading, login, logout, refresh],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider");
  return value;
}
