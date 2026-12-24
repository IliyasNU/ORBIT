import { useMutation, useQuery } from '@tanstack/react-query'
import { queryClient, refresh } from '@/app/query'
import { data, http, type Schemas } from './client'

export type SyllabusDraft = Schemas['SyllabusDraft']
export type TimetableDraft = Schemas['TimetableDraft']
export type OutlineDraft = Schemas['OutlineDraft']
export type NotesDraft = Schemas['NotesDraft']
export type Draft = SyllabusDraft | TimetableDraft | OutlineDraft | NotesDraft
export type ImportItem = Omit<Schemas['ImportOut'], 'draft'> & { draft?: Draft | null }
export type ImportKind = ImportItem['kind']

/** Everything an import can touch. */
export const refreshWorkspace = () => refresh(
  'courses', 'course', 'projects', 'project', 'terms', 'areas', 'tasks', 'task', 'events', 'blocks', 'today', 'plan-status', 'forecast', 'pages', 'materials', 'goals', 'habits', 'insights', 'wishlist', 'imports',
)

export async function parseDocuments(files: File[], text = '', kind?: ImportKind): Promise<ImportItem[]> {
  const body = new FormData()
  for (const f of files) body.append('files', f)
  if (text) body.append('text', text)
  if (kind) body.append('kind', kind)
  return (await data(http.POST('/api/imports/parse', { body: body as never, bodySerializer: (b: unknown) => b as FormData }))) as ImportItem[]
}

export const useImports = () => useQuery({ queryKey: ['imports'], queryFn: () => data(http.GET('/api/imports')) as Promise<ImportItem[]> })

export const saveDraft = (id: string, draft: Draft) => data(http.PATCH('/api/imports/{import_id}', { params: { path: { import_id: id } }, body: { draft: draft as never } })) as Promise<ImportItem>
export const changeKind = (id: string, kind: ImportKind) => data(http.PATCH('/api/imports/{import_id}', { params: { path: { import_id: id } }, body: { kind } })) as Promise<ImportItem>
export const improveImport = (id: string) => data(http.POST('/api/imports/{import_id}/improve', { params: { path: { import_id: id } } })) as Promise<ImportItem>
export const discardImport = (id: string) => data(http.DELETE('/api/imports/{import_id}', { params: { path: { import_id: id } } }))

export const useApplyImports = () =>
  useMutation({
    mutationFn: (ids: string[]) => data(http.POST('/api/imports/apply-all', { body: { ids } })) as Promise<ImportItem[]>,
    onSuccess: async (rows) => {
      if (rows.some((r) => r.kind === 'syllabus' || r.kind === 'timetable')) queryClient.removeQueries({ queryKey: ['draft'] })
      await refreshWorkspace()
    },
  })

export const useUndoImport = () =>
  useMutation({ mutationFn: (id: string) => data(http.POST('/api/imports/{import_id}/undo', { params: { path: { import_id: id } } })) as Promise<ImportItem>, onSuccess: refreshWorkspace })
