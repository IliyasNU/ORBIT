import { useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'
import { ApiError, data, http } from '@/api/client'
import { queryClient } from '@/app/query'
import { openApp } from '@/app/session'
import { keys } from '@/api/keys'
import { useLocaleStore, useT } from '@/i18n'
import { Button, errorText, Field, Input, Logo } from '@/ui'

export default function Auth() {
  const t = useT()
  const nav = useNavigate()
  const { locale, set } = useLocaleStore()
  const { data: setup } = useQuery({ queryKey: ['setup'], queryFn: () => data(http.GET('/api/setup')) })
  const [mode, setMode] = useState<'in' | 'up' | null>(null)
  const [form, setForm] = useState({ email: '', password: '', name: '' })
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const up = (mode ?? (setup?.first_run ? 'up' : 'in')) === 'up'
  const field = (k: keyof typeof form) => ({ value: form[k], onChange: (e: { target: { value: string } }) => { setForm({ ...form, [k]: e.target.value }); setError(null) } })
  if (queryClient.getQueryData(keys.me)) return <Navigate to="/" replace />

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (up && form.password.length < 8) { setError(t.auth.passwordHint); return }
    setBusy(true)
    try {
      const { email, password, name } = form
      if (up) await data(http.POST('/api/auth/register', { body: { email, password, name, locale, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone } }))
      else await data(http.POST('/api/auth/login', { body: { email, password } }))
      queryClient.setQueryData(keys.open, await openApp())
      nav(up ? '/welcome' : '/', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? errorText(err) : t.errors.unknown)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-dvh place-items-center bg-canvas px-6 [--logo-gap:var(--canvas)]">
      <form onSubmit={submit} className="page-in w-full max-w-80">
        <Logo size={34} />
        <h1 className="mt-6 text-title">{up ? (setup?.first_run ? t.auth.firstRun : t.auth.signUp) : t.auth.welcome}</h1>
        <p className="mt-1 text-ink-2">{up && setup?.first_run ? t.auth.firstRunText : t.auth.tagline}</p>
        <div className="mt-7 flex flex-col gap-4">
          {up && <Field label={t.auth.name}><Input autoFocus autoComplete="given-name" aria-label={t.auth.name} className="h-10" {...field('name')} /></Field>}
          <Field label={t.auth.email}><Input autoFocus={!up} type="email" required autoComplete="email" aria-label={t.auth.email} className="h-10" {...field('email')} /></Field>
          <Field label={t.auth.password} hint={up ? t.auth.passwordHint : undefined} error={error}>
            <Input type="password" required autoComplete={up ? 'new-password' : 'current-password'} aria-label={t.auth.password} aria-invalid={!!error} className="h-10" {...field('password')} />
          </Field>
          <Button type="submit" variant="primary" size="lg" busy={busy}>{up ? t.auth.signUp : t.auth.signIn}</Button>
        </div>
        <div className="mt-5 flex items-center justify-between text-sm text-ink-3">
          {setup?.signup && !setup.first_run ? <button type="button" className="hover:text-ink" onClick={() => { setMode(up ? 'in' : 'up'); setError(null) }}>{up ? t.auth.toSignIn : t.auth.toSignUp}</button> : <span />}
          <button type="button" className="hover:text-ink" onClick={() => set(locale === 'ru' ? 'en' : 'ru')}>{locale === 'ru' ? 'English' : 'Русский'}</button>
        </div>
      </form>
    </div>
  )
}
