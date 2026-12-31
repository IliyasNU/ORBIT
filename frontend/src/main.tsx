import '@fontsource-variable/golos-text/index.css'
import '@/styles/theme.css'
import { IconContext } from '@phosphor-icons/react'
import { QueryClientProvider } from '@tanstack/react-query'
import { LazyMotion, MotionConfig } from 'motion/react'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'
import { queryClient } from '@/app/query'
import { preloadScreens, router } from '@/app/router'
import { network } from '@/lib/network'
import { FullText, Toaster, TooltipProvider } from '@/ui'

window.addEventListener('orbit:signed-out', () => {
  network.forget()
  if (location.pathname !== '/login') {
    queryClient.clear()
    void router.navigate('/login', { replace: true })
  }
})

if (import.meta.env.PROD) preloadScreens()
if ('serviceWorker' in navigator && import.meta.env.PROD) {
  void navigator.serviceWorker.register('/sw.js')
  navigator.serviceWorker.addEventListener('message', (e: MessageEvent<{ type?: string; link?: string }>) => {
    if (e.data?.type === 'open' && e.data.link?.startsWith('/')) void router.navigate(e.data.link)
  })
}

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <LazyMotion strict features={() => import('@/lib/motion-features').then((m) => m.default)}>
        <MotionConfig reducedMotion="user">
          <IconContext.Provider value={{ size: 16, weight: 'regular' }}>
            <TooltipProvider>
              <RouterProvider router={router} />
              <Toaster />
              <FullText />
            </TooltipProvider>
          </IconContext.Provider>
        </MotionConfig>
      </LazyMotion>
    </QueryClientProvider>
  </StrictMode>,
)
