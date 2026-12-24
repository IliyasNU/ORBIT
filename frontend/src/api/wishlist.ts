import { useMutation, useQuery } from '@tanstack/react-query'
import { queryClient, refresh } from '@/app/query'
import { t } from '@/i18n'
import { toast } from '@/ui/Feedback'
import { data, http, type Schemas } from './client'
import { keys } from './keys'
import type { Wishlist } from './types'

export type Wish = Schemas['WishOut']
export type Need = Schemas['NeedOut']
export type WishPatch = Partial<Schemas['WishPatch']>
export type WishFields = Partial<Schemas['WishIn']> & { title: string }

export const useWishlist = () => useQuery({ queryKey: keys.wishlist, queryFn: () => data(http.GET('/api/wishlist')) })
export const refreshWishlist = () => refresh('wishlist')

const at = (id: string) => ({ params: { path: { item_id: id } } })
const patchWish = (id: string, body: WishPatch) => data(http.PATCH('/api/wishlist/{item_id}', { ...at(id), body: body as never }))
const buyWish = (id: string, paid: number | null, day: string | null = null) => data(http.POST('/api/wishlist/{item_id}/buy', { ...at(id), body: { paid, day } }))
const dropWish = (id: string) => data(http.POST('/api/wishlist/{item_id}/drop', at(id)))
const markMaterial = (id: string, done: boolean) => data(http.PATCH('/api/materials/{material_id}', { params: { path: { material_id: id } }, body: { done } as never }))

/** Buying a textbook also marks it in the course, so returning it to the list has to take that back as well. */
async function reconsider(x: Wish) {
  if (x.material_id && x.status === 'bought') { await markMaterial(x.material_id, false); void refresh('course', 'materials') }
  return data(http.POST('/api/wishlist/{item_id}/reconsider', at(x.id)))
}

/** Every answer is the whole list. While quick changes are still on their way, only the last of them may replace it. */
const settle = (out: Wishlist) => { if (queryClient.isMutating({ mutationKey: ['wish'] }) <= 1) queryClient.setQueryData(keys.wishlist, out) }

function useChange<V>(run: (v: V) => Promise<Wishlist>, guess: (w: Wishlist, v: V) => Wishlist, done?: (v: V) => void) {
  return useMutation({
    mutationKey: ['wish'],
    mutationFn: run,
    onMutate: (v: V) => {
      void queryClient.cancelQueries({ queryKey: keys.wishlist })
      const before = queryClient.getQueryData<Wishlist>(keys.wishlist)
      if (before) queryClient.setQueryData<Wishlist>(keys.wishlist, guess(before, v))
      return () => queryClient.setQueryData(keys.wishlist, before)
    },
    onError: (_e, _v, rollback) => rollback?.(),
    onSuccess: (out, v) => { settle(out); done?.(v) },
  })
}

const change = (w: Wishlist, id: string, patch: Partial<Wish>): Wishlist => ({ ...w, items: w.items.map((x) => (x.id === id ? { ...x, ...patch } : x)) })
const without = (w: Wishlist, id: string): Wishlist => ({ ...w, items: w.items.filter((x) => x.id !== id) })
const again = (run: () => Promise<Wishlist>) => void run().then((out) => { queryClient.setQueryData(keys.wishlist, out) }, toast.error)

export const useAddWish = () => useMutation({ mutationKey: ['wish'], mutationFn: (body: WishFields) => data(http.POST('/api/wishlist', { body: body as never })), onSuccess: settle })

export const useUpdateWish = () => useChange(({ id, ...body }: WishPatch & { id: string }) => patchWish(id, body), (w, { id, ...body }) => change(w, id, body as Partial<Wish>))

export const useBuyWish = () =>
  useChange(
    ({ wish, paid, day }: { wish: Wish; paid: number | null; day: string }) => buyWish(wish.id, paid, day),
    (w, { wish, paid, day }) => {
      const cost = (paid ?? wish.price ?? 0) - (wish.status === 'bought' ? (wish.paid ?? 0) : 0)
      const next = change(w, wish.id, { status: 'bought', paid: paid ?? wish.price, bought_on: day })
      return wish.currency === w.budget.currency ? { ...next, budget: { ...w.budget, spent: w.budget.spent + cost, left: w.budget.left === null ? null : w.budget.left - cost } } : next
    },
    ({ wish }) => { if (wish.material_id) void refresh('course', 'materials') },
  )

export const useDropWish = () => useChange((wish: Wish) => dropWish(wish.id), (w, wish) => change(w, wish.id, { status: 'dropped' }))
export const useReconsiderWish = () => useChange(reconsider, (w, wish) => change(w, wish.id, { status: 'considering', bought_on: null, paid: null }))
export const undoWish = (wish: Wish) => again(() => reconsider(wish))

/** Deleted wishes have no way back on the server, so taking it back writes the same wish anew. */
async function recreate(x: Wish) {
  const { title, note, url, price, currency, need, needed_by, course_id, project_id, goal_id, material_id } = x
  const known = new Set(queryClient.getQueryData<Wishlist>(keys.wishlist)?.items.map((i) => i.id))
  const out = await data(http.POST('/api/wishlist', { body: { title, note, url, price, currency, need, needed_by, course_id, project_id, goal_id, material_id } }))
  const made = out.items.find((i) => i.title === title && !known.has(i.id))
  if (!made) return out
  if (x.status === 'bought') return buyWish(made.id, x.paid, x.bought_on)
  if (x.status === 'dropped') return dropWish(made.id)
  return patchWish(made.id, { cool_off_until: x.cool_off_until })
}

export const useDeleteWish = () =>
  useChange((wish: Wish) => data(http.DELETE('/api/wishlist/{item_id}', at(wish.id))), (w, wish) => without(w, wish.id), (wish) => {
    toast.undo(t().wishlist.deleted(wish.title), () => again(() => recreate(wish)))
  })

/** The book is already on the shelf: the course knows it and the list stops suggesting it. */
export const useHaveNeed = () =>
  useMutation({
    mutationKey: ['wish'],
    mutationFn: ({ need, have }: { need: Need; have: boolean }) => markMaterial(need.material_id, have),
    onMutate: ({ need, have }) => { if (have) queryClient.setQueryData<Wishlist>(keys.wishlist, (w) => w && { ...w, needs: w.needs.filter((x) => x.material_id !== need.material_id) }) },
    onSettled: () => refresh('wishlist', 'course', 'materials'),
  })
