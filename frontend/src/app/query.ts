import { MutationCache, QueryClient } from '@tanstack/react-query'
import { ApiError } from '@/api/client'
import { toast } from '@/ui/Feedback'

export const queryClient = new QueryClient({
  mutationCache: new MutationCache({
    onError: (error, _vars, _ctx, mutation) => {
      if (mutation.meta?.quiet) return
      toast.error(error)
    },
  }),
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: 30 * 60_000,
      refetchOnWindowFocus: true,
      retry: (count, error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
    },
    mutations: { retry: false },
  },
})

/** Refresh every query whose resource name is listed; only mounted ones hit the network now. */
export function refresh(...resources: string[]) {
  const set = new Set(resources)
  return queryClient.invalidateQueries({ predicate: (q) => set.has(String(q.queryKey[0])) })
}
