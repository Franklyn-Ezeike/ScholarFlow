import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { toast } from 'sonner'
import { api, ApiError, type S } from '@/api/client'
import { errMessage, useConfig } from '@/api/hooks'
import { Button } from '@/components/ui/button'
import { Field, Input } from '@/components/ui/form'
import { Skeleton } from '@/components/ui/misc'
import { getSupabase } from '@/lib/supabase'
import { useAuth } from '@/stores/auth'

export function LoginPage() {
  const { data: cfg, isLoading, error } = useConfig()
  const token = useAuth((s) => s.token)
  const setSession = useAuth((s) => s.setSession)
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)

  if (token) return <Navigate to="/" replace />

  const finish = (t: S['TokenOut']) => setSession(t.access_token, t.user)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    try {
      if (cfg?.auth_mode === 'supabase') {
        if (!cfg.supabase_url || !cfg.supabase_anon_key) throw new Error('Supabase is not configured on the server (SUPABASE_URL / SUPABASE_ANON_KEY).')
        const sb = getSupabase(cfg.supabase_url, cfg.supabase_anon_key)
        if (mode === 'register') {
          const { data, error } = await sb.auth.signUp({ email, password, options: { data: { full_name: name } } })
          if (error) throw error
          if (!data.session) toast.success('Check your email to confirm your account, then sign in.')
        } else {
          const { error } = await sb.auth.signInWithPassword({ email, password })
          if (error) throw error
        }
      } else {
        finish(await api<S['TokenOut']>(`/auth/${mode}`, { body: mode === 'register' ? { email, password, display_name: name || null } : { email, password } }))
      }
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : errMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function demo() {
    setBusy(true)
    try {
      // A throw-away account so the demo never touches real data. Clearly labelled sample content is seeded after login.
      const id = crypto.randomUUID().slice(0, 8)
      const t = await api<S['TokenOut']>('/auth/register', { body: { email: `demo-${id}@example.com`, password: crypto.randomUUID(), display_name: 'Demo user' } })
      finish(t)
      await api('/demo/seed', { method: 'POST' })
    } catch (err) {
      toast.error(errMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-background p-5">
      <div className="w-full max-w-[390px]">
        <div className="mb-5 flex flex-col items-center text-center">
          <img src="/book.svg" alt="" className="mb-4 h-28" />
          <h1 className="display text-[31px]">{mode === 'login' ? 'Sign in to ScholarFlow' : 'Create your account'}</h1>
          <p className="mt-1 text-[13px] text-muted-foreground">Review your notes, practise questions and plan your week.</p>
        </div>
        {isLoading ? <Skeleton className="h-48" /> : error ? (
          <p role="alert" className="rounded-lg border border-danger/30 bg-danger/5 p-3 text-[13px] text-danger">Cannot reach the API. Start the backend (see README) and reload.</p>
        ) : (
          <form onSubmit={submit} className="space-y-4 rounded-xl border border-border bg-surface p-6 [&_input]:h-10 [&_button]:h-10">
            {mode === 'register' && <Field label="Name" htmlFor="name"><Input id="name" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" /></Field>}
            <Field label="Email" htmlFor="email"><Input id="email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></Field>
            <Field label="Password" htmlFor="password" hint={mode === 'register' ? 'At least 8 characters.' : undefined}>
              <Input id="password" type="password" required minLength={mode === 'register' ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} />
            </Field>
            <Button type="submit" variant="primary" className="w-full" loading={busy}>{mode === 'login' ? 'Sign in' : 'Create account'}</Button>
            {cfg?.demo_mode && cfg.auth_mode === 'local' && (
              <>
                <div className="relative py-1 text-center text-xs text-muted-foreground before:absolute before:inset-x-0 before:top-1/2 before:h-px before:bg-border"><span className="relative bg-surface px-2">or</span></div>
                <Button type="button" className="w-full" onClick={demo} disabled={busy}>Try the demo with sample data</Button>
              </>
            )}
          </form>
        )}
        {(cfg?.allow_registration ?? true) && (
          <p className="mt-4 text-center text-[13px] text-muted-foreground">
            {mode === 'login' ? 'New here?' : 'Already have an account?'}{' '}
            <button className="font-medium text-primary hover:underline" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>{mode === 'login' ? 'Create an account' : 'Sign in'}</button>
          </p>
        )}
        {cfg && !cfg.generative && (
          <p className="mt-5 text-center text-xs leading-relaxed text-muted-foreground">
            In offline mode, the tutor shows cited excerpts from your notes without generating explanations.
          </p>
        )}
      </div>
    </div>
  )
}
