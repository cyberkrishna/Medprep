import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { api, clearToken, getToken, setToken } from "../api/client";
import type { User } from "../types";

interface AuthState {
  user: User | null;
  loading: boolean;
  loginWithGoogleCredential: (credential: string) => Promise<void>;
  loginDev: (email: string, name: string) => Promise<void>;
  loginPassword: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthState>({
  user: null,
  loading: true,
  loginWithGoogleCredential: async () => {},
  loginDev: async () => {},
  loginPassword: async () => {},
  logout: () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  // Restore session on load
  useEffect(() => {
    if (!getToken()) {
      setLoading(false);
      return;
    }
    api
      .me()
      .then(setUser)
      .catch(() => clearToken())
      .finally(() => setLoading(false));
  }, []);

  const loginWithGoogleCredential = useCallback(async (credential: string) => {
    const data = await api.googleLogin(credential);
    setToken(data.access_token);
    setUser(data.user);
  }, []);

  const loginDev = useCallback(async (email: string, name: string) => {
    const data = await api.devLogin(email, name);
    setToken(data.access_token);
    setUser(data.user);
  }, []);

  const loginPassword = useCallback(async (email: string, password: string) => {
    const data = await api.passwordLogin(email, password);
    setToken(data.access_token);
    setUser(data.user);
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, loginWithGoogleCredential, loginDev, loginPassword, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
