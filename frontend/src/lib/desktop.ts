/** The program for a computer, whether it works with its own database or with a server. */
export const isDesktop = typeof navigator !== 'undefined' && navigator.userAgent.includes('ORBIT-Desktop')

/** The program with its own database. It signs in by itself, so nothing about accounts and passwords belongs into its interface. */
export const isLocal = isDesktop && !navigator.userAgent.includes('ORBIT-Desktop-Connected')

export type Server = { address: string; first_run: boolean; signup: boolean }
export type Answer<T = object> = (T & { error?: undefined }) | { error: string }
export type Connect = { address: string; create: boolean; email: string; password: string; code?: string; bring: boolean }

/** What the program does for its interface (desktop/bridge.cjs). Missing in a browser and in programs before 1.1. */
export type Program = {
  /** `server`: the address it is connected to. `brought`: the server that has already received the data of this computer. */
  state(): Promise<{ server: string | null; brought: string | null }>
  look(address: string): Promise<Answer<Server>>
  /** After success the window goes on with the server, so nobody waits for the answer. */
  connect(request: Connect): Promise<Answer>
  disconnect(bring: boolean): Promise<Answer>
}
export const program = typeof window === 'undefined' ? undefined : (window as { orbitProgram?: Program }).orbitProgram
