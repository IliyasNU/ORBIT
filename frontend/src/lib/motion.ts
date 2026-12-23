import type { Transition } from 'motion/react'

export const spring: Transition = { type: 'spring', stiffness: 520, damping: 42, mass: 0.9 }
export const enter: Transition = { duration: 0.18, ease: [0.2, 0.8, 0.2, 1] }
export const leave: Transition = { duration: 0.12, ease: 'easeIn' }
/** A row that appears in or disappears from a list: height and opacity, nothing else moves. */
export const row = {
  initial: { opacity: 0, height: 0 },
  animate: { opacity: 1, height: 'auto', transition: enter },
  exit: { opacity: 0, height: 0, transition: { duration: 0.16, ease: [0.4, 0, 0.6, 1] as [number, number, number, number] } },
}
