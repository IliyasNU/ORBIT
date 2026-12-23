import {
  AirplaneTilt, Atom, Barbell, Basketball, Bicycle, Book, BookOpen, Books, Brain, Briefcase, Bug, CalendarBlank, CalendarCheck, Camera, ChartLine,
  ChatCircle, Check, Circle, Code, Coffee, Compass, Cpu, Database, DeviceMobile, FileText, Flag, Flask, FlowerLotus, Folder, ForkKnife, Function as Fn,
  GameController, Globe, GraduationCap, Guitar, Hammer, Heart, House, type Icon, Kanban, Leaf, Lightbulb, ListChecks, MapTrifold, MathOperations, Microphone,
  Moon, Mountains, MusicNotes, Notebook, PaintBrush, PenNib, PersonSimpleRun, Plant, PresentationChart, PuzzlePiece, Rocket, Scales, ShoppingBag, Sparkle,
  Star, Sun, Table, Target, Terminal, Translate, Trophy, Users, Wallet, Wrench,
} from '@phosphor-icons/react'
import { useState } from 'react'
import { useT } from '@/i18n'
import { cx } from '@/lib/cx'
import { Popover } from './Popover'

/** Fixed order: neighbouring hues stay distinguishable with colour vision deficiencies. Charts stack in this order. */
export const HUES = ['blue', 'orange', 'teal', 'amber', 'pink', 'green', 'violet', 'red', 'cyan', 'slate'] as const
export type Hue = (typeof HUES)[number]

export const ICONS: Record<string, Icon> = {
  circle: Circle, graduation: GraduationCap, book: Book, 'book-open': BookOpen, books: Books, notebook: Notebook, file: FileText, folder: Folder,
  code: Code, terminal: Terminal, cpu: Cpu, database: Database, bug: Bug, rocket: Rocket, puzzle: PuzzlePiece, kanban: Kanban, table: Table, list: ListChecks,
  map: MapTrifold, compass: Compass, flag: Flag, target: Target, trophy: Trophy, star: Star, briefcase: Briefcase, users: Users, chat: ChatCircle,
  presentation: PresentationChart, chart: ChartLine, scales: Scales, wallet: Wallet, bag: ShoppingBag, calendar: CalendarBlank, 'calendar-check': CalendarCheck,
  heart: Heart, barbell: Barbell, run: PersonSimpleRun, bicycle: Bicycle, basketball: Basketball, lotus: FlowerLotus, leaf: Leaf, plant: Plant, sun: Sun, moon: Moon,
  house: House, food: ForkKnife, coffee: Coffee, airplane: AirplaneTilt, mountains: Mountains, globe: Globe, translate: Translate, music: MusicNotes, guitar: Guitar,
  mic: Microphone, camera: Camera, brush: PaintBrush, pen: PenNib, game: GameController, bulb: Lightbulb, brain: Brain, atom: Atom, flask: Flask, function: Fn,
  math: MathOperations, hammer: Hammer, wrench: Wrench, mobile: DeviceMobile, sparkle: Sparkle,
}

/** An icon by its stored key; unknown short strings (emoji from imports) are shown as text. */
export function Glyph({ name, fallback: F = FileText, size = 16, className }: { name?: string | null; fallback?: Icon; size?: number; className?: string }) {
  const I = name ? ICONS[name] : undefined
  if (!I && name && name.length <= 4) return <span className={cx('grid place-items-center leading-none', className)} style={{ width: size, height: size, fontSize: size * 0.86 }} aria-hidden>{name}</span>
  const Shown = I ?? F
  return <Shown size={size} className={cx('shrink-0', className)} />
}

export function HueSwatches({ value, onChange }: { value?: string | null; onChange: (h: Hue) => void }) {
  const t = useT()
  return (
    <div role="radiogroup" aria-label={t.common.color} className="flex flex-wrap gap-1.5">
      {HUES.map((h) => (
        <button
          key={h} type="button" role="radio" aria-checked={value === h} aria-label={t.hues[h]} data-hue={h} onClick={() => onChange(h)}
          className="grid size-6 place-items-center rounded-full bg-hue text-white transition-transform hover:scale-110 touch:size-9"
        >
          {value === h && <Check size={12} weight="bold" />}
        </button>
      ))}
    </div>
  )
}

export function IconPicker({ value, onChange, hue, onHue, size = 20, fallback }: {
  value?: string | null; onChange: (i: string) => void; hue?: string | null; onHue?: (h: Hue) => void; size?: number; fallback?: Icon
}) {
  const t = useT()
  const [open, setOpen] = useState(false)
  return (
    <Popover
      open={open} onOpenChange={setOpen} className="w-71 p-3"
      trigger={
        <button type="button" aria-label={t.common.icon} data-hue={hue ?? undefined} className="grid size-8 place-items-center rounded-md hover:bg-hover">
          <Glyph name={value} size={size} className={hue ? 'text-hue' : 'text-ink-3'} fallback={fallback} />
        </button>
      }
    >
      {onHue && <div className="mb-3"><HueSwatches value={hue} onChange={onHue} /></div>}
      <div data-hue={hue ?? undefined} className="grid max-h-56 grid-cols-8 gap-0.5 overflow-y-auto">
        {Object.entries(ICONS).map(([key, I]) => (
          <button
            key={key} type="button" aria-label={key} onClick={() => { onChange(key); setOpen(false) }}
            className={cx('grid size-8 place-items-center rounded-md text-ink-2 hover:bg-hover hover:text-ink', value === key && 'bg-active text-ink')}
          >
            <I size={18} />
          </button>
        ))}
      </div>
    </Popover>
  )
}
