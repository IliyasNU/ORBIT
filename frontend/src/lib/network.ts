import { create } from 'zustand'

/** Whether the server can be reached. `saved` tells how old the data on the screen is while it cannot. */
export const useNetwork = create<{ offline: boolean; saved: Date | null }>(() => ({ offline: false, saved: null }))

export const network = {
  reached() { if (useNetwork.getState().offline) useNetwork.setState({ offline: false, saved: null }) },
  lost(saved?: string | null) {
    const date = saved ? new Date(saved) : null
    const old = useNetwork.getState().saved
    useNetwork.setState({ offline: true, saved: date && !Number.isNaN(+date) && (!old || date > old) ? date : old })
  },
  /** Nothing of a workspace stays on a device after somebody signs out. */
  forget() { if ('caches' in window) void caches.delete('orbit-data-v1') },
}
