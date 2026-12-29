/** The program for one computer. It signs in by itself, so nothing about accounts and passwords belongs into its interface. */
export const isDesktop = typeof navigator !== 'undefined' && navigator.userAgent.includes('ORBIT-Desktop')
