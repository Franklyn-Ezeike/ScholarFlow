import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export interface SessionUser {
  id: string
  email: string
  display_name?: string | null
}

interface AuthState {
  token: string | null
  user: SessionUser | null
  setSession: (token: string, user: SessionUser | null) => void
  clear: () => void
}

/** Token is kept in localStorage (see docs/AUTH.md for the trade-off vs httpOnly cookies). */
export const useAuth = create<AuthState>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      setSession: (token, user) => set({ token, user }),
      clear: () => set({ token: null, user: null }),
    }),
    { name: 'sf-auth' },
  ),
)
