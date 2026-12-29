import {
  ArrowLeft, ArrowRight, Briefcase, Check, CircleNotch, Code, GraduationCap, Heart, House, type Icon, PaintBrush, Rocket, Student,
} from '@phosphor-icons/react'
import { useMutation } from '@tanstack/react-query'
import { type ReactNode, useState } from 'react'
import { useNavigate } from 'react-router'
import { data, http } from '@/api/client'
import { refreshWorkspace } from '@/api/imports'
import { keys } from '@/api/keys'
import { usePropose } from '@/api/planner'
import type { Area } from '@/api/types'
import { queryClient, refresh } from '@/app/query'
import { savePrefs, useAreas, useMe, usePrefs } from '@/app/session'
import { Dropzone } from '@/features/import/Dropzone'
import { Review } from '@/features/import/Review'
import { createdText, useImportFlow } from '@/features/import/useImport'
import { Rhythm } from '@/features/settings/Rhythm'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { isDesktop } from '@/lib/desktop'
import { Button, Field, type Hue, Input, Logo, OrbitRing, Segmented, toast } from '@/ui'

type Key = 'university' | 'school' | 'bootcamp' | 'projects' | 'career' | 'health' | 'personal' | 'creative'
const LIFE: [Key, Icon, string, Hue][] = [
  ['university', GraduationCap, 'graduation', 'blue'], ['school', Student, 'book-open', 'cyan'], ['bootcamp', Code, 'code', 'violet'], ['projects', Rocket, 'rocket', 'orange'],
  ['career', Briefcase, 'briefcase', 'amber'], ['health', Heart, 'heart', 'green'], ['creative', PaintBrush, 'brush', 'pink'], ['personal', House, 'house', 'slate'],
]

export default function Onboarding() {
  const t = useT()
  const o = t.onboarding
  const me = useMe()
  const prefs = usePrefs()
  const areas = useAreas()
  const nav = useNavigate()
  const flow = useImportFlow()
  const propose = usePropose()
  const [step, setStep] = useState(0)
  const [life, setLife] = useState<Set<Key>>(new Set(['university', 'projects', 'health', 'personal']))
  const [finishing, setFinishing] = useState(false)

  const rename = (name: string) => { if (name !== me?.name) void data(http.PATCH('/api/me', { body: { name } })).then((u) => queryClient.setQueryData(keys.me, u), toast.error) }
  const finish = async (to: string) => { await savePrefs({ onboarded: true }); nav(to, { replace: true }) }
  const sample = useMutation({ mutationFn: () => data(http.POST('/api/imports/sample')), onSuccess: async () => { await refreshWorkspace(); await finish('/') } })

  const saveLife = async () => {
    // Coming back to this step must not create the same areas twice.
    const names = new Set(areas.map((a: Area) => a.name))
    for (const [key, , icon, color] of LIFE) if (life.has(key) && !names.has(o.areas[key])) await data(http.POST('/api/areas', { body: { name: o.areas[key], icon, color } })).catch(toast.error)
    await refresh('areas')
    setStep(1)
  }
  const next = async () => {
    if (flow.ready.length) { try { await flow.confirm() } catch { return } }
    setStep(2)
  }
  const build = async () => {
    setFinishing(true)
    try {
      const plan = await propose.mutateAsync({ trigger: 'onboarding' })
      await finish(plan.blocks.length ? '/plan' : '/')
    } catch { setFinishing(false) }
  }

  return (
    <div className="flex h-dvh flex-col bg-canvas">
      <header className="flex h-14 shrink-0 items-center justify-between px-5 [--logo-gap:var(--canvas)]">
        <Logo size={22} />
        <Button size="sm" variant="ghost" onClick={() => void finish('/')}>{o.skipAll}</Button>
      </header>
      <main className="scroll-area min-h-0 flex-1">
        <div key={step} className={cx('page-in mx-auto w-full px-5 pb-12 pt-[5vh]', step === 0 ? 'max-w-140' : 'max-w-190')}>
          {step === 0 && (
            <Step title={o.hello(me?.name ?? '')} text={o.helloText}>
              <div className="flex flex-wrap gap-3">
                <Segmented label={t.settings.profile.language} value={prefs.locale} onChange={(locale) => void savePrefs({ locale })} options={[{ value: 'ru', label: 'Русский' }, { value: 'en', label: 'English' }]} />
                <Segmented label={t.settings.profile.theme} value={prefs.theme} onChange={(theme) => void savePrefs({ theme })} options={(['system', 'light', 'dark'] as const).map((v) => ({ value: v, label: t.nav[v] }))} />
              </div>
              {isDesktop && <Field label={t.auth.name} className="mt-7 max-w-70"><Input autoFocus maxLength={120} defaultValue={me?.name} aria-label={t.auth.name} autoComplete="given-name" onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} onBlur={(e) => rename(e.target.value.trim())} /></Field>}
              <h2 className="mt-9 text-section">{o.life}</h2>
              <p className="mt-0.5 text-ink-3">{o.lifeHint}</p>
              <div className="mt-3 grid grid-cols-2 gap-x-6 max-sm:grid-cols-1">
                {LIFE.map(([key, I, , hue]) => {
                  const on = life.has(key)
                  return (
                    <button
                      key={key} type="button" role="checkbox" aria-checked={on} data-hue={hue} onClick={() => { const n = new Set(life); if (on) n.delete(key); else n.add(key); setLife(n) }}
                      className="-mx-2.5 flex h-11 items-center gap-3 rounded-lg px-2.5 text-left transition-colors hover:bg-hover"
                    >
                      <I size={19} weight={on ? 'fill' : 'regular'} className={cx('transition-colors', on ? 'text-hue' : 'text-ink-4')} /><span className={cx('flex-1', !on && 'text-ink-2')}>{o.areas[key]}</span>{on && <Check size={15} weight="bold" className="text-ink-3" />}
                    </button>
                  )
                })}
              </div>
            </Step>
          )}
          {step === 1 && (
            <Step title={o.docs} text={o.docsText}>
              <Dropzone small={flow.items.length > 0} busy={flow.reading > 0} onFiles={(f) => void flow.read(f)} onText={(x) => void flow.read([], x)} />
              {flow.reading > 0 && <p className="mt-4 flex items-center gap-2 text-ink-2" aria-live="polite"><CircleNotch size={15} className="animate-spin" />{t.imports.reading(flow.reading)}</p>}
              {flow.applied.length > 0 && <p className="mt-5 flex items-center gap-2 text-ink-2"><Check size={16} weight="bold" className="text-sun-ink" />{createdText(flow.applied)}</p>}
              {flow.items.length > 0 && <div className="mt-6"><Review items={flow.items} onChange={flow.setItems} flush={flow.flush} /></div>}
              {!flow.items.length && !flow.reading && !flow.applied.length && <button type="button" onClick={() => sample.mutate()} disabled={sample.isPending} className="mt-6 flex items-center gap-2 text-ink-2 hover:text-ink">{sample.isPending && <CircleNotch size={15} className="animate-spin" />}{o.sample}<ArrowRight size={14} /></button>}
            </Step>
          )}
          {step === 2 && <Step title={o.rhythm} text={o.rhythmText}><Rhythm short /></Step>}
        </div>
      </main>
      <footer className="flex shrink-0 items-center justify-between border-t border-line px-5 py-3 pb-safe">
        <span className="flex items-center gap-2 text-sm text-ink-3"><OrbitRing size={18} value={(step + 1) / 3} title={o.step(step + 1, 3)} /><span className="max-sm:hidden">{o.step(step + 1, 3)}</span></span>
        <span className="flex gap-2">
          {step > 0 && <Button size="lg" variant="ghost" icon={ArrowLeft} aria-label={t.common.back} onClick={() => setStep(step - 1)}><span className="max-sm:hidden">{t.common.back}</span></Button>}
          {step === 0 && <Button size="lg" variant="primary" onClick={() => void saveLife()}>{t.common.next}</Button>}
          {step === 1 && <Button size="lg" variant="primary" busy={flow.applying} disabled={flow.reading > 0} onClick={() => void next()}>{flow.ready.length ? o.addAndNext : flow.applied.length ? t.common.next : t.common.skip}</Button>}
          {step === 2 && <Button size="lg" variant="primary" busy={finishing} onClick={() => void build()}>{o.finish}</Button>}
        </span>
      </footer>
    </div>
  )
}

const Step = ({ title, text, children }: { title: string; text: string; children: ReactNode }) => (
  <>
    <h1 className="text-title">{title}</h1>
    <p className="mt-1 text-ink-2">{text}</p>
    <div className="mt-7">{children}</div>
  </>
)
