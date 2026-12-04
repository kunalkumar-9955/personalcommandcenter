import { create } from "zustand";
import { User, AuthTokens } from "@/types";
import { setTokens, clearTokens, loadTokensFromStorage } from "@/lib/api";

interface AuthState {
  user: User | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (tokens: AuthTokens) => void;
  logout: () => void;
  setUser: (user: User) => void;
  initialize: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isAuthenticated: false,
  isLoading: true,

  login: (tokens: AuthTokens) => {
    setTokens(tokens.access, tokens.refresh);
    set({ user: tokens.user, isAuthenticated: true });
  },

  logout: () => {
    clearTokens();
    set({ user: null, isAuthenticated: false });
  },

  setUser: (user: User) => {
    set({ user });
  },

  initialize: () => {
    loadTokensFromStorage();
    const access =
      typeof window !== "undefined"
        ? localStorage.getItem("pcc_access_token")
        : null;
    set({ isLoading: false, isAuthenticated: !!access });
  },
}));
