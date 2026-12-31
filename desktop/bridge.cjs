// The few things the interface may ask of the program. Everything else is refused; see `offer` in main.mjs.
const { contextBridge, ipcRenderer } = require('electron')

contextBridge.exposeInMainWorld('orbitProgram', {
  state: () => ipcRenderer.invoke('orbit:state'),
  look: (address) => ipcRenderer.invoke('orbit:look', address),
  connect: (request) => ipcRenderer.invoke('orbit:connect', request),
  disconnect: (bring) => ipcRenderer.invoke('orbit:disconnect', bring),
})
