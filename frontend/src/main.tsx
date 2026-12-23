import '@fontsource-variable/golos-text/index.css'
import '@/styles/theme.css'
import { IconContext } from '@phosphor-icons/react'
import { QueryClientProvider } from '@tanstack/react-query'
import { LazyMotion, MotionConfig, domMax } from 'motion/react'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'
import { queryClient } from '@/app/query'
import { router } from '@/app/router'
import { Toaster, TooltipProvider } from '@/ui'

window.addEventListener('orbit:signed-out', () => {
  if (location.pathname !== '/login') {
    queryClient.clear()
    void router.navigate('/login', { replace: true })
  }
})

createRoot(document.getElementById('root') as HTMLElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <LazyMotion features={domMax}>
        <MotionConfig reducedMotion="user">
          <IconContext.Provider value={{ size: 16, weight: 'regular' }}>
            <TooltipProvider>
              <RouterProvider router={router} />
              <Toaster />
            </TooltipProvider>
          </IconContext.Provider>
        </MotionConfig>
      </LazyMotion>
    </QueryClientProvider>
  </StrictMode>,
)
