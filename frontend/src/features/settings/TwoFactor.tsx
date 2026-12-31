import { Copy, DownloadSimple } from '@phosphor-icons/react'
import { useMutation } from '@tanstack/react-query'
import { type FormEvent, type ReactNode, useMemo, useState } from 'react'
import { encode } from 'uqr'
import { data, http } from '@/api/client'
import { refresh } from '@/app/query'
import { useT } from '@/i18n'
import { Button, Dialog, errorText, Field, Input, toast } from '@/ui'

/** Switches the second step of signing in on: the password, then the app, then the codes for the day the phone is gone. */
export function TwoFactorOn({ email, onClose }: { email: string; onClose: () => void }) {
  const t = useT()
  const s = t.settings.twoFactor
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const begin = useMutation({ meta: { quiet: true }, mutationFn: () => data(http.POST('/api/me/two-factor', { body: { password } })) })
  const confirm = useMutation({ meta: { quiet: true }, mutationFn: () => data(http.POST('/api/me/two-factor/confirm', { body: { code } })), onSuccess: () => refresh('me') })
  const codes = confirm.data?.codes
  const app = begin.data

  if (codes) {
    const text = codes.join('\n')
    const save = () => {
      const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([`ORBIT · ${email}\n${location.origin}\n\n${text}\n`], { type: 'text/plain' })), download: 'orbit-codes.txt' })
      link.click()
      URL.revokeObjectURL(link.href)
    }
    return (
      <Step title={s.codes} text={s.codesText} onClose={onClose} footer={<Button variant="primary" onClick={onClose}>{s.codesSaved}</Button>}>
        <ul aria-label={s.codes} className="grid grid-cols-2 gap-x-6 gap-y-1.5 rounded-lg bg-sunken px-4 py-3 font-mono text-sm max-sm:grid-cols-1">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
        <div className="mt-3 flex gap-2">
          <Button size="sm" icon={DownloadSimple} onClick={save}>{s.download}</Button>
          {!!navigator.clipboard && <Button size="sm" variant="ghost" icon={Copy} onClick={() => void navigator.clipboard.writeText(text).then(() => toast.show(t.common.copied), toast.error)}>{t.common.copy}</Button>}
        </div>
      </Step>
    )
  }
  if (app) {
    return (
      <Step title={s.scan} text={s.scanText} onClose={onClose} submit={s.turnOn} ready={code.trim().length >= 6} busy={confirm.isPending} onSubmit={() => confirm.mutate()}>
        <QrCode text={app.uri} label={s.scan} />
        <Field label={s.manual}><code className="select-all break-all text-sm text-ink-2">{app.secret.match(/.{4}/g)!.join(' ')}</code></Field>
        <CodeField value={code} error={confirm.error} onChange={(v) => { setCode(v); confirm.reset() }} />
      </Step>
    )
  }
  return (
    <Step title={s.title} text={s.about} onClose={onClose} submit={t.common.next} ready={!!password} busy={begin.isPending} onSubmit={() => begin.mutate()}>
      <PasswordField value={password} error={begin.error} onChange={(v) => { setPassword(v); begin.reset() }} />
    </Step>
  )
}

export function TwoFactorOff({ onClose }: { onClose: () => void }) {
  const t = useT()
  const s = t.settings.twoFactor
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const end = useMutation({
    meta: { quiet: true }, mutationFn: () => data(http.POST('/api/me/two-factor/off', { body: { password, code } })),
    onSuccess: () => { toast.show(s.isOff); void refresh('me'); onClose() },
  })
  const wrongCode = (end.error as { code?: string } | null)?.code === 'bad_code'
  return (
    <Step title={s.turnOffTitle} text={s.turnOffText} onClose={onClose} submit={s.turnOff} ready={!!password && code.trim().length >= 6} busy={end.isPending} onSubmit={() => end.mutate()}>
      <PasswordField value={password} error={wrongCode ? null : end.error} onChange={(v) => { setPassword(v); end.reset() }} />
      <CodeField any value={code} error={wrongCode ? end.error : null} onChange={(v) => { setCode(v); end.reset() }} />
    </Step>
  )
}

function Step({ title, text, submit, ready, busy, onSubmit, onClose, footer, children }: { title: string; text: string; submit?: string; ready?: boolean; busy?: boolean; onSubmit?: () => void; onClose: () => void; footer?: ReactNode; children: ReactNode }) {
  const t = useT()
  return (
    <Dialog
      open size="sm" title={title} description={text} onOpenChange={(o) => !o && onClose()}
      footer={footer ?? <><Button variant="ghost" onClick={onClose}>{t.common.cancel}</Button><Button variant="primary" type="submit" form="two-factor" busy={busy} disabled={!ready}>{submit}</Button></>}
    >
      <form id="two-factor" className="flex flex-col gap-4" onSubmit={(e: FormEvent) => { e.preventDefault(); if (ready && !busy) onSubmit?.() }}>{children}</form>
    </Dialog>
  )
}

function PasswordField({ value, error, onChange }: { value: string; error: Error | null; onChange: (v: string) => void }) {
  const t = useT()
  const wrong = (error as { code?: string } | null)?.code === 'bad_credentials'
  return <Field label={t.auth.password} error={error && (wrong ? t.settings.twoFactor.wrongPassword : errorText(error))}><Input autoFocus type="password" autoComplete="current-password" aria-label={t.auth.password} aria-invalid={!!error} value={value} onChange={(e) => onChange(e.target.value)} /></Field>
}

/** `any`: a recovery code is as good as one of the app, and it has letters. */
export function CodeField({ value, error, any, className, onChange }: { value: string; error?: Error | null; any?: boolean; className?: string; onChange: (v: string) => void }) {
  const t = useT()
  const label = any ? t.auth.anyCode : t.auth.code
  return <Field label={label} error={error && errorText(error)}><Input autoComplete="one-time-code" inputMode={any ? 'text' : 'numeric'} autoCapitalize="none" spellCheck={false} aria-label={label} aria-invalid={!!error} className={className} value={value} onChange={(e) => onChange(e.target.value)} /></Field>
}

/** Always dark on light: many cameras do not read it the other way round. */
function QrCode({ text, label }: { text: string; label: string }) {
  const { size, path } = useMemo(() => {
    const code = encode(text, { border: 2 })
    return { size: code.size, path: code.data.flatMap((row, y) => row.map((on, x) => (on ? `M${x} ${y}h1v1h-1z` : ''))).join('') }
  }, [text])
  return <svg role="img" aria-label={label} viewBox={`0 0 ${size} ${size}`} shapeRendering="crispEdges" className="mx-auto w-46 rounded-lg bg-white"><path d={path} fill="#000" /></svg>
}
