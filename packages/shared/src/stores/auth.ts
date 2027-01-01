import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

import { api } from "../api";
import { platformStorage } from "../platform";
import type { AuthResponse, LoginResponse, UserResponse } from "../generated/api";

type TokenPayload = { access: string; refresh?: string | null };

type AuthState = {
  user: UserResponse | null;
  access: string | null;
  refresh: string | null;
  login: (username: string, password: string) => Promise<void>;
  register: (
    username: string,
    password: string,
    passwordConfirm: string,
  ) => Promise<void>;
  /** Sign in with a token pair obtained elsewhere (a QR login). */
  signInWithTokens: (access: string, refresh: string) => Promise<void>;
  logout: () => void;
  applyTokens: {
    (access: string, refresh?: string | null): void;
    (tokens: TokenPayload): void;
  };
};

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      access: null,
      refresh: null,

      login: async (username, password) => {
        const response: LoginResponse = await api.authLogin({
          loginRequest: { username, password },
        });
        await useAuthStore
          .getState()
          .signInWithTokens(response.access, response.refresh);
      },

      register: async (username, password, passwordConfirm) => {
        const response: AuthResponse = await api.authRegister({
          registerRequest: {
            username,
            password,
            passwordConfirm,
          },
        });
        await useAuthStore
          .getState()
          .signInWithTokens(response.access, response.refresh);
      },

      signInWithTokens: async (access, refresh) => {
        // Apply tokens first so the auth middleware can attach them to /auth/me.
        useAuthStore.getState().applyTokens(access, refresh);
        const user = await api.authMe();
        set({ user, access, refresh });
      },

      logout: () => {
        set({ user: null, access: null, refresh: null });
        void useAuthStore.persist.clearStorage();
      },

      applyTokens: (...args: unknown[]) => {
        let access: string;
        let refresh: string | null | undefined;
        if (typeof args[0] === "string") {
          access = args[0];
          refresh = args[1] as string | null | undefined;
        } else {
          const tokens = args[0] as TokenPayload;
          access = tokens.access;
          refresh = tokens.refresh;
        }
        set((state) => ({
          access,
          refresh: refresh ?? state.refresh,
        }));
      },
    }),
    { name: "auth", storage: createJSONStorage(() => platformStorage) },
  ),
);