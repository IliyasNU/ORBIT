# ORBIT design language

The feeling: a well-made instrument. Quiet when you look past it, precise when you look at it. References are Linear
(speed, density under control), Things 3 (tactile lists, generous air), Notion (content first), Apple (motion with
physical sense). Nothing decorative.

## Principles

1. **Content lies on a plane, not in boxes.** Structure comes from alignment, whitespace and hairlines. A filled or
   bordered container is reserved for objects you can pick up: a block on the calendar, a card on a board, a popover.
   No dashboard grids of cards, no gradients, no icon tiles, no decorative illustrations.
2. **One accent, the Sun (`sun`).** It marks *now*, focus and the moment of completion, and nothing else. Primary
   buttons are ink. Other colour comes only from the user's own courses and projects.
3. **Dashed = proposal, solid = commitment.** Everything ORBIT suggests is drawn with a dashed outline until accepted.
4. **Neutral about the past.** No red counters, no "overdue!", no broken streaks. `danger` is only for destructive actions.
5. **Nothing jumps.** Layout is stable while loading (skeletons match the final geometry), lists animate only the row
   that changed, scroll position is kept.
6. **Everything has an undo.** Prefer doing it at once with an undo toast over a confirmation dialog. Dialogs only for
   irreversible things.
7. **Keyboard and touch are equals.** Every action is reachable by keyboard; touch targets are at least 40 px on mobile.
   A word or a dot that is a button of its own gets the utility `tap`, which widens its area without moving anything.

## Signature elements

- **The orbit ring** — a thin ring with a satellite dot — is the logo, the progress indicator (`OrbitRing`) and the
  task checkbox (`TaskCheck`). Completing a task sends the dot once around the ring, then it fills with sun.
- **The day arc** on Today — the day as a shallow arc from waking to sleep with classes and focus blocks lying on it and
  a sun at the present moment. It answers "what shape is my day and how much of it is left".

## Type

Golos Text (variable, self-hosted), one family for everything; its Cyrillic is native rather than an afterthought.

| Role | Size / line | Weight | Class |
|---|---|---|---|
| Page title | 22 / 28 | 600, −0.02em | `text-title` |
| Section | 15 / 22 | 600, −0.01em | `text-section` |
| Body, lists | 14 / 20 | 400 | `text-base` |
| Secondary | 13 / 18 | 400 | `text-sm` |
| Meta, labels | 12 / 16 | 450 | `text-xs` |

Never uppercase labels, never larger than the page title except the focus timer. Numbers in columns and times use
`tabular-nums`. Use `·` between facts, `–` for ranges, and no exclamation marks.

## Space

4 px grid. Content columns: 720 px for reading and lists, full width for calendars, boards and tables. Page padding 40 px
desktop, 16 px mobile. 32 px between sections, 8–12 px inside groups. List rows are 36 px on desktop, 44 px on mobile.
Radii: 6 controls, 8 blocks and rows, 12 popovers and dialogs.

Under 820 px the page has tabs at the bottom and the sidebar is a sheet. From 820 to 959 px, a tablet held upright, the sidebar floats
above the page; the page keeps the full width. Shortcuts are shown only where there is a pointer that hovers.

## Colour tokens (`src/styles/theme.css`)

`canvas` content plane · `sunken` sidebar and wells · `raised` popovers, dialogs, cards · `hover`, `active` washes ·
`line`, `line-strong` hairlines · `ink`, `ink-2`, `ink-3`, `ink-4` text from primary to placeholder · `sun`, `sun-ink`
(text), `sun-soft` (wash) · `danger`, `danger-soft`. `ink-3` still passes 4.5:1; `ink-4` is only for icons and placeholders.

Hues for courses and projects, in this fixed order: `blue orange teal amber pink green violet red cyan slate`. The first eight are
validated for colour vision deficiencies as neighbours in both themes; charts always stack and list series in this order. Set `data-hue="blue"` on an
element and use `hue` (solid), `hue-ink` (text), `hue-soft` (fill), `hue-line` (border) in it. Never pick raw hex values in components.

## Motion (`src/lib/motion.ts`)

Motion explains where something came from or went. 100 ms for hover and press, 180 ms for entering, 120 ms for leaving,
a soft spring for things that move position. Ease `cubic-bezier(.2,.8,.2,1)`. Popovers grow from their trigger by 2 %,
the side panel slides 16 px and fades. No bounces, no staggered page loads, no animated numbers. `prefers-reduced-motion`
turns movement into fades.

## Voice

Russian first, written natively, addressed as «вы» implicitly by avoiding pronouns where possible. Short, factual, warm.
Say what happened and what can be done. «Прошёл срок», not «Просрочено». «Не случилось», not «Провалено». Buttons are
verbs: «Собрать план», «Перенести». Empty states say what will be here and offer the one next step.

## Components (`src/ui`)

Use these before writing anything new: `Button`, `IconButton`, `Input`, `TextArea`, `Select`, `Menu`, `ContextMenu`,
`Combo`, `Popover`, `Dialog`, `Confirm`, `Tooltip`, `Segmented`, `Switch`, `Slider`, `Field`, `TaskCheck`, `OrbitRing`,
`DatePicker`, `TimeField`, `DurationField`, `HueSwatches`, `IconPicker`, `InlineEdit`, `Markdown`, `Empty`, `Skeleton`, `Kbd`,
`toast`; `app/SidePanel` is the slot on the right that becomes a sheet on phones. Icons: Phosphor, `regular`
weight at 16–18 px, `bold` for small signs, `fill` for the active navigation item. Other weights are not built.

A task has its menu under the right mouse button everywhere. Rows of lists bring it along; where a task is only mentioned, `data-task={id}`
is enough (`tasks/TaskArea`), and in a schedule `data-item={key}` adds what can be done with the block or the event (`plan/ItemMenu`).

## Checklist for a finished screen

Russian and English, light and dark, 1440 / 1024 / 834 / 744 / 390 px wide, loading, empty, long titles, keyboard, touch, undo,
error from the server, no layout shift, no horizontal scroll on mobile.
