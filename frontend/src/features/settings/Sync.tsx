import { Copy, DownloadSimple, Laptop } from '@phosphor-icons/react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { type FormEvent, useState } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { type Answer, isDesktop, isLocal, type Program, program, type Server } from '@/lib/desktop'
import { isApple, isInstalled, useInstall } from '@/lib/install'
import { useLive } from '@/lib/live'
import { Button, Dialog, Field, IconButton, Input, Segmented, toast } from '@/ui'

/** One workspace on every device. The program can also keep everything on its own computer and says so here. */
export function Sync() {
  const { data: state } = useQuery({ queryKey: ['program'], enabled: !!program, queryFn: () => program!.state(), staleTime: Number.POSITIVE_INFINITY })
  if (isLocal) return program && state ? <ThisComputer program={program} brought={state.brought} /> : null
  return <Connected disconnect={state?.server ? program : undefined} />
}

const lines = '[&>*]:border-b [&>*]:border-line [&>*]:py-2 [&>*:last-child]:border-0'

/** The browser, or the program that is connected to a server. */
function Connected({ disconnect }: { disconnect?: Program }) {
  const t = useT()
  const s = t.settings.sync
  const live = useLive((x) => x.live)
  const install = useInstall()
  const [leaving, setLeaving] = useState(false)
  const here = /^(localhost|127\.|\[::1\])/.test(location.hostname)
  const copy = () => void navigator.clipboard.writeText(location.origin).then(() => toast.show(t.common.copied), toast.error)
  return (
    <>
      <div className={lines}>
        <Field inline label={s.state} hint={live ? s.liveHint : s.pausedHint}><span role="status" className="flex items-center gap-2 text-ink-2"><span className={cx('size-2 rounded-full', live ? 'bg-ink' : 'shadow-[inset_0_0_0_1.5px_var(--ink-4)]')} />{live ? s.live : s.paused}</span></Field>
        <Field inline label={s.address} hint={here ? s.addressHere : s.addressHint} className="max-sm:flex-wrap max-sm:gap-y-1">
          <span className="flex items-center gap-1"><span className="max-w-60 truncate text-ink-2 max-sm:max-w-40">{location.host}</span>{!!navigator.clipboard && <IconButton icon={Copy} label={t.common.copy} onClick={copy} />}</span>
        </Field>
        {!isDesktop && !isInstalled() && (install || isApple()) && (
          <Field inline label={s.install} hint={install ? s.installHint : s.installApple}>{install && <Button size="sm" icon={DownloadSimple} onClick={install}>{s.installAction}</Button>}</Field>
        )}
        {disconnect && <Field inline label={s.disconnect} hint={s.disconnectHint}><Button size="sm" onClick={() => setLeaving(true)}>{s.disconnectAction}</Button></Field>}
      </div>
      {leaving && disconnect && <Disconnect program={disconnect} onClose={() => setLeaving(false)} />}
    </>
  )
}

/** The program with its own database: nothing leaves the computer until somebody connects it. */
function ThisComputer({ program, brought }: { program: Program; brought: string | null }) {
  const t = useT()
  const s = t.settings.sync
  const [open, setOpen] = useState(false)
  return (
    <>
      <Field inline label={<span className="flex items-center gap-2"><Laptop size={17} className="text-ink-3" />{s.local}</span>} hint={s.localHint}><Button size="sm" onClick={() => setOpen(true)}>{s.connect}</Button></Field>
      {open && <ConnectDialog program={program} brought={brought} onClose={() => setOpen(false)} />}
    </>
  )
}

/** Turns a refusal of the program into an error, so that it is shown like one of the server. */
async function done<T>(answer: Promise<Answer<T>>): Promise<T> {
  const out = await answer
  if (out.error !== undefined) throw new Error(out.error)
  return out as T
}

function ConnectDialog({ program, brought, onClose }: { program: Program; brought: string | null; onClose: () => void }) {
  const t = useT()
  const s = t.settings.sync
  const [address, setAddress] = useState(brought ?? '')
  const [server, setServer] = useState<Server | null>(null)
  const [create, setCreate] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [bring, setBring] = useState(true)
  const say = (error: Error | null) => error && ((t.errors as Record<string, string>)[error.message] ?? t.errors.unknown)
  const look = useMutation({
    meta: { quiet: true }, mutationFn: () => done(program.look(address)),
    onSuccess: (found) => { setServer(found); setCreate(found.first_run); setBring(found.address !== brought) },
  })
  const connect = useMutation({ meta: { quiet: true }, mutationFn: () => done(program.connect({ address: server!.address, create, email: email.trim(), password, ...(code && { code }), bring })), onError: (e) => { if (e.message === 'code_needed') setAsked(true) } })
  // The account has a second step: its code is asked for once the password was right.
  const [asked, setAsked] = useState(false)
  const coded = asked && !create
  const busy = look.isPending || connect.isPending || connect.isSuccess
  const ready = server ? /^\S+@\S+$/.test(email.trim()) && password.length >= (create ? 8 : 1) && (!coded || code.trim().length >= 6) : !!address.trim()
  const submit = (e: FormEvent) => { e.preventDefault(); if (ready && !busy) (server ? connect : look).mutate() }
  return (
    <Dialog
      open size="sm" title={server ? (create ? t.auth.signUp : t.auth.signIn) : s.connect} description={server ? server.address.replace(/^https:\/\//, '') : s.connectText} onOpenChange={(o) => !o && !busy && onClose()}
      footer={<><Button variant="ghost" disabled={busy} onClick={server ? () => { setServer(null); setAsked(false); setCode(''); connect.reset() } : onClose}>{server ? t.common.back : t.common.cancel}</Button><Button variant="primary" type="submit" form="connect" busy={busy} disabled={!ready}>{server ? s.connect : t.common.next}</Button></>}
    >
      <form id="connect" className="flex flex-col gap-4" onSubmit={submit}>
        {!server ? (
          <Field label={s.address} error={say(look.error)}><Input autoFocus inputMode="url" autoCapitalize="none" spellCheck={false} aria-label={s.address} placeholder="orbit.example.com" value={address} onChange={(e) => { setAddress(e.target.value); look.reset() }} /></Field>
        ) : (
          <>
            {create && server.first_run && <p className="text-ink-2">{t.auth.firstRunText}</p>}
            <Field label={t.auth.email}><Input autoFocus type="email" autoComplete="email" aria-label={t.auth.email} value={email} onChange={(e) => { setEmail(e.target.value); connect.reset() }} /></Field>
            <Field label={t.auth.password} hint={create ? t.auth.passwordHint : undefined} error={coded ? null : say(connect.error)}><Input type="password" autoComplete={create ? 'new-password' : 'current-password'} aria-label={t.auth.password} value={password} onChange={(e) => { setPassword(e.target.value); connect.reset() }} /></Field>
            {coded && <Field label={t.auth.anyCode} error={connect.error?.message === 'code_needed' ? null : say(connect.error)}><Input autoFocus autoComplete="one-time-code" autoCapitalize="none" spellCheck={false} aria-label={t.auth.anyCode} value={code} onChange={(e) => { setCode(e.target.value); connect.reset() }} /></Field>}
            <Field label={s.data} hint={bring ? (create ? s.bringNew : s.bringHint) : s.leaveHint}><Segmented label={s.data} value={bring ? 'bring' : 'leave'} onChange={(v) => setBring(v === 'bring')} options={[{ value: 'bring', label: s.bring }, { value: 'leave', label: s.leave }]} /></Field>
            {server.signup && !server.first_run && <button type="button" className="self-start text-sm text-ink-3 hover:text-ink" onClick={() => { setCreate(!create); connect.reset() }}>{create ? t.auth.toSignIn : t.auth.toSignUp}</button>}
          </>
        )}
        <button type="submit" hidden />
      </form>
    </Dialog>
  )
}

function Disconnect({ program, onClose }: { program: Program; onClose: () => void }) {
  const t = useT()
  const s = t.settings.sync
  const [bring, setBring] = useState(true)
  const leave = useMutation({ meta: { quiet: true }, mutationFn: () => done(program.disconnect(bring)) })
  const busy = leave.isPending || leave.isSuccess
  return (
    <Dialog
      open size="sm" title={s.disconnect} description={s.disconnectText} onOpenChange={(o) => !o && !busy && onClose()}
      footer={<><Button variant="ghost" disabled={busy} onClick={onClose}>{t.common.cancel}</Button><Button variant="primary" busy={busy} onClick={() => leave.mutate()}>{s.disconnectAction}</Button></>}
    >
      <Field label={s.after} hint={bring ? s.takeHint : s.oldHint} error={leave.error && ((t.errors as Record<string, string>)[leave.error.message] ?? t.errors.unknown)}>
        <Segmented label={s.after} value={bring ? 'take' : 'old'} onChange={(v) => { setBring(v === 'take'); leave.reset() }} options={[{ value: 'take', label: s.take }, { value: 'old', label: s.old }]} />
      </Field>
    </Dialog>
  )
}
