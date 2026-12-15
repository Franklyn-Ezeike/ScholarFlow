import { createClient, type SupabaseClient } from '@supabase/supabase-js'
import { useAuth } from '@/stores/auth'

let client: SupabaseClient | null = null

/** Lazily create the Supabase client from the *public* URL + anon key served by GET /api/config. */
export function getSupabase(url: string, anonKey: string): SupabaseClient {
  if (!client) {
    client = createClient(url, anonKey, { auth: { persistSession: true, autoRefreshToken: true } })
    client.auth.onAuthStateChange((_event, session) => {
      if (session) {
        useAuth.getState().setSession(session.access_token, {
          id: session.user.id,
          email: session.user.email ?? '',
          display_name: (session.user.user_metadata?.full_name as string | undefined) ?? null,
        })
      } else {
        useAuth.getState().clear()
      }
    })
  }
  return client
}
